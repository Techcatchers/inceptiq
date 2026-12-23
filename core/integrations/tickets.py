"""Tickets, as the CR loop sees them (ADR 0011 §4, §5): vendor-neutral types that
``core.cr`` may import (the Layers put ``core.integrations`` below it), the composer's
paste (``resolve``) and the intake rule's check on save (``check_intake``).

**The seam:** the ticket sync builds ``TicketItem``s and hands them to an
``OnTickets`` callable the worker injects (``ticket_sync.configure``):
``core/cr/external.receive``, which owns owners, ``intake.submit(external=)`` and the
reply path, and answers one ``Received`` per item. Nothing here imports ``core.cr``.
"""

import uuid
from collections.abc import Awaitable, Callable, Sequence
from datetime import datetime
from typing import Literal
from urllib.parse import urlsplit

from pydantic import BaseModel, ConfigDict, JsonValue

from core.db import Session, session_scope
from core.db.repos import connections
from core.db.repos import tickets as repo
from core.db.rows import ConnectionRow, IntakeRule, IntegrationScope, Project
from core.integrations import service
from core.integrations.registry import Registry
from inceptiq_sdk.tickets import MAX_TEXT, IssueAttrs, TicketQuery, Who

__all__ = [
    "ExternalRef",
    "HeldIssue",
    "OnTickets",
    "OutOfScopeError",
    "Received",
    "TicketItem",
    "Who",
    "check_intake",
    "held",
    "opened",
    "request_text",
    "resolve",
]
CATEGORY = "tickets"


class _Frozen(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class ExternalRef(_Frozen):
    """The ticket a CR came from: ``system`` is the plugin's ID (a data value, as
    ``connection.plugin_id``), ``key`` its key there, ``url`` where a person opens
    it."""

    system: str
    key: str
    url: str


type ItemKind = Literal["opened", "edited", "comment"]
type Outcome = Literal["created", "updated", "unchanged", "held"]
type Reason = Literal["unmapped_reporter", "not_owner", "stored_not_read", "no_cr"]


class TicketItem(_Frozen):
    """One thing that happened to a matching issue, for ``receive``.

    - ``opened``: the issue matches; ``text`` is the whole request. Submitting it
      again returns the same CR (dedupe by ``(project_id, system, key)``).
    - ``edited``: its summary or text changed; ``text`` is the whole new request and
      ``author`` the last editor of either (``None``: not recorded).
    - ``comment``: a comment the stored row didn't hold; ``author`` wrote it.

    Only the CR owner's ``edited`` or ``comment`` text is posted (``not_owner``
    otherwise; ``no_cr`` when the issue has no CR). ``dedupe`` makes a re-sent item a
    no-op: ``<system>:<key>`` for ``opened``, ``<system>:<key>@<text_hash>`` for
    ``edited``, ``<system>:<key>#c<comment id>`` for ``comment``. The project is the
    connection's (``connection_id``).
    """

    connection_id: uuid.UUID
    ref: ExternalRef
    kind: ItemKind
    text: str
    author: Who | None
    reporter: Who | None
    """The issue's reporter: the CR's owner is the org person whose
    ``identities[ref.system]`` is ``reporter.account``; ``None`` (an anonymous
    issue) maps to nobody."""
    dedupe: str


class Received(_Frozen):
    """``receive``'s answer for one item."""

    key: str
    outcome: Outcome
    reason: Reason | None = None
    cr_id: str | None = None


type OnTickets = Callable[[Sequence[TicketItem]], Awaitable[list[Received]]]
"""``core/cr/external.receive(items) -> list[Received]``: one ``Received`` per item, in
order; one session per item, ``understand`` queued after each commit; it logs
``ticket.ingested`` and ``ticket.held``. Raising fails the sync's tick, which hands
the same items over again next time."""


class HeldIssue(_Frozen):
    """An issue the CR loop holds (ADR 0011 §4, §6: "Waiting for an owner"), joined
    from the stored row: its reporter's account is what an admin maps to a person
    ("This is…")."""

    resource: str
    key: str
    summary: str
    url: str
    reporter_name: str | None
    reporter_account: str | None
    reason: str
    held_since: datetime | None


class OutOfScopeError(Exception):
    """The paste names a ticket an enabled plugin recognises, but no project in the
    scope holds it: the composer answers 422 with this message. ``key`` is the
    ticket's key."""

    def __init__(self, key: str, message: str) -> None:
        super().__init__(message)
        self.key = key


def request_text(attrs: IssueAttrs) -> str:
    """An issue as a request: its summary, then its text, within a CR's limit."""
    return f"{attrs.summary}\n\n{attrs.text}".strip()[:MAX_TEXT]


def _entries(status: JsonValue) -> list[dict[str, JsonValue]]:
    held = status.get("held") if isinstance(status, dict) else None
    return [h for h in held if isinstance(h, dict)] if isinstance(held, list) else []


async def held(session: Session, row: ConnectionRow) -> list[HeldIssue]:
    """The connection's held issues, per in-scope project, joined from the stored
    rows (an issue whose row has gone is left out). No query when none is held."""
    resources = row.sync.get("resources")
    found: list[HeldIssue] = []
    for ref in service.in_scope(row):
        status = resources.get(ref) if isinstance(resources, dict) else None
        entries = {str(h.get("key")): h for h in _entries(status)}
        if not entries:
            continue
        rows = await repo.issues(
            session, row.project_id, row.plugin_id, ref, list(entries)
        )
        for key, entry in entries.items():
            if (attrs := rows.get(key)) is None:
                continue
            since = entry.get("held_since")
            found.append(
                HeldIssue(
                    resource=ref,
                    key=key,
                    summary=attrs.summary,
                    url=attrs.url,
                    reporter_name=attrs.reporter.name if attrs.reporter else None,
                    reporter_account=attrs.reporter.account if attrs.reporter else None,
                    reason=str(entry.get("reason") or "unmapped_reporter"),
                    held_since=datetime.fromisoformat(since)
                    if isinstance(since, str)
                    else None,
                )
            )
    return found


def _tickets(registry: Registry, row: ConnectionRow) -> bool:
    return (
        service.category(registry, row.plugin_id) == CATEGORY
        and row.plugin_id in registry.modes()
    )


def opened(
    connection_id: uuid.UUID, system: str, key: str, attrs: IssueAttrs
) -> TicketItem:
    """The ``opened`` item for an issue: the whole request, deduped by its key."""
    return TicketItem(
        connection_id=connection_id,
        ref=ExternalRef(system=system, key=key, url=attrs.url),
        kind="opened",
        text=request_text(attrs),
        author=attrs.reporter,
        reporter=attrs.reporter,
        dedupe=f"{system}:{key}",
    )


def _host(text: str) -> str | None:
    """A pasted URL's host, lower-cased; ``None`` for a bare key."""
    parts = urlsplit(text.strip())
    if not parts.scheme or not parts.hostname:
        return None
    return parts.hostname.lower()


async def resolve(registry: Registry, project: Project, text: str) -> TicketItem | None:
    """The ticket the whole of ``text`` names (a key or an issue URL, as an enabled
    tickets plugin's ``ticket_key`` recognises it), fetched as the connecting user,
    as an ``opened`` item; ``None`` when ``text`` names no ticket: a plain request. A
    pasted URL must be on the issue's own host: the same key on another site isn't
    this one.
    Reads the connections in a session of its own, closed before the network calls.

    Note: tries each in-scope project of each tickets connection in turn, since a
    key alone doesn't say which; a scope of a few projects makes it one or two reads.

    Raises:
        OutOfScopeError: Recognised, but no switched-on connection's scope holds it.
        ReconnectNeeded: The connection needs a reconnect.
        PluginError: The plugin failed.
    """
    async with session_scope() as session:
        rows = await connections.list_connections(session, project.id)
    named = [
        (row, key)
        for row in rows
        if _tickets(registry, row)
        and (key := registry.ticket_key(row.plugin_id, text)) is not None
    ]
    if not named:
        return None
    pasted = _host(text)
    for row, key in named:
        if not row.enabled:
            continue
        connection = await service.open_connection(registry, row)
        for ref in service.in_scope(row):
            query = TicketQuery(resource=ref, keys=[key])
            batch = await connection.export_transactions(query)
            for node in batch.nodes:
                if node.kind != "issue" or node.ref != key:
                    continue
                attrs = IssueAttrs.model_validate(node.attrs)
                if pasted is None or pasted == _host(attrs.url):  # the same site
                    return opened(row.id, row.plugin_id, key, attrs)
    row, key = named[0]
    name = {m.id: m.name for m in registry.manifests()}[row.plugin_id]
    raise OutOfScopeError(key, f"{key} isn't in the project's {name} scope")


async def check_intake(
    registry: Registry,
    row: ConnectionRow,
    scope: IntegrationScope,
    *,
    now: datetime,
    by: str | None,
) -> IntegrationScope:
    """``scope`` with its intake rule checked by the plugin, ``since`` and
    ``saved_by`` set (both kept when the filter is unchanged, so re-saving never moves
    them) and ``matches`` counted over the scope's projects. Call it with no
    transaction open: it reads the system.

    Raises:
        ValueError: An intake rule on a connection that isn't a tickets plugin's.
        InvalidFilter: The system refused the filter; its words are the message.
        ReconnectNeeded, PluginError: As any read.
    """
    rule = scope.intake
    if rule is None:
        return scope
    if service.category(registry, row.plugin_id) != CATEGORY:
        msg = "only a tickets connection takes an intake rule"
        raise ValueError(msg)
    held_rule = row.scope.intake
    same = held_rule is not None and held_rule.filter == rule.filter
    since = held_rule.since if same and held_rule and held_rule.since else now
    saved_by = held_rule.saved_by if same and held_rule else by
    connection = await service.open_connection(registry, row)
    matches = 0
    for ref in scope.resources:
        matches += await connection.matches(ref, rule.filter)
    checked = IntakeRule(
        filter=rule.filter, since=since, matches=matches, saved_by=saved_by
    )
    return scope.model_copy(update={"intake": checked})
