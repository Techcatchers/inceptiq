"""The intake step of a ticket project's sync (ADR 0011 §4): which issues become CRs,
handed to the CR loop's ``receive`` (``tickets.OnTickets``), never imported here.

After the read and before the load, one search finds the issues matching the
project's rule, updated from ``max(intake_through - 60 s, since)``, oldest first. Each
becomes ``TicketItem``s against the row held **before the load**: ``opened`` always
(submitting is idempotent, so "seen before" needs no state); ``edited`` when its
``text_hash`` moved, the author from one changelog read; ``comment`` per comment id
the row didn't hold. Issues the CR loop held last time (``held``) are retried first,
from their stored rows, with no network call.

``intake_through`` advances only past what ``receive`` answered; at most ``MAX_NEW``
CRs are made per tick, the rest the next. An issue the step didn't reach isn't loaded
this tick either, so its edit is still spotted when it is reached.
"""

from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta

from pydantic import JsonValue

from core.db import session_scope
from core.db.repos import tickets as repo
from core.db.rows import ConnectionRow, IntakeRule
from core.integrations.tickets import (
    ItemKind,
    OnTickets,
    Received,
    TicketItem,
    opened,
    request_text,
)
from inceptiq_sdk import Batch, Connection, Node, PluginError
from inceptiq_sdk.tickets import (
    LAST_TEXT_EDITOR,
    WITHHELD,
    IssueAttrs,
    TicketQuery,
    Who,
)

MAX_NEW = 10
"""Note: new CRs per tick, so one saved rule can't start a flood of LOGIQ runs;
the rest come 30 s later."""
OVERLAP = timedelta(seconds=120)
"""Every window starts two minutes early: JQL dates have minute precision, and the
cursor is the system's clock while the window's end is the worker's. Note:
assumes the two clocks agree within a minute; widen it if they drift further."""
MAX_STORED = 50
RELEASED_FOR = timedelta(minutes=10)
"""How long a released issue stays listed (``released``), for the connection page's
"Released" line after an admin maps its reporter."""


class KeyClashError(PluginError):
    """Another site's project already holds these keys in this project."""


class IntakeFailedError(Exception):
    """``receive`` raised or broke its contract: the tick fails, nothing is loaded,
    and the same items are handed over next time."""


@dataclass
class Intake:
    """What the step did, for the status and the load."""

    through: datetime | None
    held: list[dict[str, JsonValue]]
    stored: list[dict[str, JsonValue]]
    reached: dict[str, Node] = field(default_factory=dict[str, Node])
    """The matching issues ``receive`` answered for: loaded with the tick's read."""
    pending: set[str] = field(default_factory=set[str])
    """The matching issues past the cap: not loaded this tick, and their stored rows
    kept by a full read."""
    withheld: set[str] = field(default_factory=set[str])
    """Issues the filtered read saw but withheld: their rows are deleted."""
    changed: int = 0
    """Items answered ``created`` or ``updated``."""
    released: list[dict[str, JsonValue]] = field(
        default_factory=list[dict[str, JsonValue]]
    )
    """``{key, cr_id, at}`` per held issue that became a CR in the last
    ``RELEASED_FOR``."""


def withheld(batch: Batch) -> set[str]:
    """The issues a read saw but withheld (a security level, say)."""
    return {f.node.ref for f in batch.facts if f.predicate == WITHHELD}


def issues(batch: Batch) -> list[tuple[Node, IssueAttrs]]:
    return [
        (n, IssueAttrs.model_validate(n.attrs))
        for n in batch.nodes
        if n.kind == "issue"
    ]


def items_for(
    row: ConnectionRow,
    key: str,
    attrs: IssueAttrs,
    before: IssueAttrs | None,
    editor: Who | None,
) -> list[TicketItem]:
    """The items one issue makes, against its row held before the load."""
    first = opened(row.id, row.plugin_id, key, attrs)

    def item(kind: ItemKind, text: str, author: Who | None, dedupe: str) -> TicketItem:
        return first.model_copy(
            update={
                "kind": kind,
                "text": text,
                "author": author,
                "dedupe": f"{first.dedupe}{dedupe}",
            }
        )

    found = [first]
    if before is None:
        return found
    if before.text_hash != attrs.text_hash:
        found.append(item("edited", request_text(attrs), editor, f"@{attrs.text_hash}"))
    seen = {c.id for c in before.comments}
    found += [
        item("comment", c.text, c.author, f"#c{c.id}")
        for c in attrs.comments
        if c.id not in seen
    ]
    return found


async def _editors(
    connection: Connection, ref: str, keys: Sequence[str]
) -> dict[str, Who | None]:
    """The last editor of each edited issue's summary or text: one read for all."""
    if not keys:
        return {}
    query = TicketQuery(resource=ref, keys=list(keys), editors=True)
    batch = await connection.export_transactions(query)
    return {
        f.node.ref: Who.model_validate(f.value) if isinstance(f.value, dict) else None
        for f in batch.facts
        if f.predicate == LAST_TEXT_EDITOR
    }


async def _receive(
    on_tickets: OnTickets, items: list[TicketItem], key: str
) -> list[Received]:
    """``receive``, checked: one answer per item, for this issue. It logs
    ``ticket.ingested`` and ``ticket.held`` itself (the CR loop's events)."""
    try:
        answered = await on_tickets(items)
    except Exception as exc:
        raise IntakeFailedError(type(exc).__name__) from exc
    if len(answered) != len(items) or any(r.key != key for r in answered):
        msg = "receive answered a different number of items, or other keys"
        raise IntakeFailedError(msg)
    return answered


def _note(
    intake: Intake,
    held: dict[str, dict[str, JsonValue]],
    stored: dict[str, dict[str, JsonValue]],
    got: list[Received],
) -> None:
    """Record one issue's answers. A held entry is ``{key, reason, held_since}``
    only: the connection page joins the summary, link and reporter from the stored
    row (``tickets.held``). A held issue answered ``created`` is released."""
    key = got[0].key
    was = held.pop(key, {})
    for r in got:
        if was and r.outcome == "created":
            at = datetime.now(UTC).isoformat()
            intake.released.append({"key": key, "cr_id": r.cr_id, "at": at})
        if r.outcome == "held":
            since = was.get("held_since") or datetime.now(UTC).isoformat()
            held[key] = {"key": key, "reason": r.reason, "held_since": since}
        if r.reason == "stored_not_read":
            at = datetime.now(UTC).isoformat()
            stored.pop(key, None)
            stored[key] = {"key": key, "cr_id": r.cr_id, "at": at}
        if r.outcome in ("created", "updated"):
            intake.changed += 1


async def run(  # noqa: PLR0913 - the step's inputs, by name
    on_tickets: OnTickets,
    connection: Connection,
    row: ConnectionRow,
    ref: str,
    rule: IntakeRule,
    *,
    through: datetime | None,
    held: Sequence[dict[str, JsonValue]],
    stored: Sequence[dict[str, JsonValue]],
    gone: set[str],
    released: Sequence[dict[str, JsonValue]] = (),
) -> Intake:
    """One tick's intake for project ``ref`` of ``row``. ``gone``: the issues this
    tick's read withheld, never retried. A match updated before the window (a filter
    that escaped its brackets) is dropped, and ``through`` never moves back.

    Raises:
        KeyClashError: A matching issue's key is another project's here.
        IntakeFailedError: ``receive`` failed; nothing should be loaded.
        PluginError, ReconnectNeeded: The reads failed.
    """
    since = rule.since or datetime.now(UTC)
    start = since if through is None else max(through - OVERLAP, since)
    searched_at = datetime.now(UTC)
    query = TicketQuery(resource=ref, filter=rule.filter, updated_since=start)
    found = await connection.export_transactions(query)
    gone = gone | withheld(found)
    matched = [(n, a) for n, a in issues(found) if a.updated >= start]
    keys = {n.ref for n, _ in matched}
    skip = keys | gone
    retry = [str(h["key"]) for h in held if h.get("key") not in skip]
    async with session_scope() as session:
        refs = [*keys, *retry]
        if await repo.clashes(session, row.project_id, row.plugin_id, ref, list(keys)):
            raise KeyClashError("a matching issue's key is another project's here")
        before = await repo.issues(session, row.project_id, row.plugin_id, ref, refs)
    queue = [(k, before[k], None) for k in retry if k in before]
    queue += [(n.ref, a, n) for n, a in matched]
    edited = [
        k for k, a, _ in queue if k in before and before[k].text_hash != a.text_hash
    ]
    editors = await _editors(connection, ref, edited)
    intake = Intake(through=through, held=[], stored=[], withheld=gone)
    held_now = {str(h["key"]): dict(h) for h in held if h.get("key") not in skip}
    stored_now = {str(s["key"]): dict(s) for s in stored}
    cutoff = (datetime.now(UTC) - RELEASED_FOR).isoformat()
    intake.released = [dict(r) for r in released if str(r.get("at", "")) >= cutoff]
    created = 0
    for index, (key, attrs, node) in enumerate(queue):
        if created >= MAX_NEW:
            intake.pending = {n.ref for _, _, n in queue[index:] if n is not None}
            break
        items = items_for(row, key, attrs, before.get(key), editors.get(key))
        got = await _receive(on_tickets, items, key)
        _note(intake, held_now, stored_now, got)
        created += sum(r.outcome == "created" for r in got)
        if node is not None:
            intake.reached[key] = node
            intake.through = max(intake.through or attrs.updated, attrs.updated)
    else:
        intake.through = max(intake.through or searched_at, searched_at)
    intake.held = list(held_now.values())
    intake.stored = list(stored_now.values())[-MAX_STORED:]
    return intake
