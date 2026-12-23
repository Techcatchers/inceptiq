"""One ticket project's sync (ADR 0011 §3, §4), run by ``sync.sync_resource`` beside the
code index's and the planning models': on the ``tickets`` queue, every 30 s from the
worker's cron (incremental) and on a saved scope or Sync now (full).

**Full** (also the first read, and after a new ``MAPPER``): every issue, newest first,
and the components; the project's rows are replaced. **Incremental:** the issues
updated from ``cursor - 60 s``, upserted, nothing deleted (a deleted issue stays until
the next full read). ``sha`` in the status is the cursor, the newest ``updated`` held.

Then the intake (``ticket_intake``), when the scope holds a rule and the worker wired
``receive``; then the load, in a transaction that holds the connection's row lock and
re-checks the scope. A project whose keys another site's project already holds here is
refused (``key_clash``): two sites with the same project key in one
project's scope aren't supported.

No status, log line or error holds a summary, a text, a name or a token: the held list
is ``{key, reason, held_since}``, and the connection page joins the rest from the
stored rows (``tickets.held``). ``ticket.ingested`` and ``ticket.held`` are the CR
loop's to log.
"""

from datetime import UTC, datetime

from pydantic import AwareDatetime, BaseModel, ConfigDict, JsonValue, ValidationError

from core.db import session_scope
from core.db.repos import connections
from core.db.repos import tickets as repo
from core.db.rows import ConnectionRow
from core.integrations import plan_sync, service, ticket_intake
from core.integrations.registry import Registry
from core.integrations.tickets import OnTickets
from core.integrations.tokens import ReconnectNeeded
from inceptiq_sdk import (
    Batch,
    Connection,
    InvalidFilter,
    Node,
    PluginContractError,
    RateLimited,
    UpstreamError,
    tickets,
)
from inceptiq_sdk.tickets import IssueAttrs, TicketQuery

TIMEOUT_S = 120
"""A ticket project's job: a tick reads seconds' worth; a full read of 5,000 issues
fits too. A repo's is ``sync.TIMEOUT_S``."""
MAPPER = "tickets@1"
"""What the project's rows were mapped with; a new one makes the next tick a full
read."""
REASONS = {
    "key_clash": "another site's project already holds these issue keys here: keep"
    " one of the two in the scope",
    "invalid_filter": "the system no longer accepts the intake filter: edit it",
    "site_gone": "the project's site is no longer in the grant",
    "intake_failed": "the matching issues couldn't be handed to the CR loop: they"
    " are tried again on the next tick",
    "intake_not_wired": "the intake rule waits for the CR loop's receiver: the issues"
    " are read, no CRs are made",
    "rate_limited": "rate limited: the next tick tries again",
    "out_of_scope": "the project isn't in the scope",
    "needs_reconnect": "the connection needs a reconnect",
    "upstream": "the system answered with an error",
    "timed_out": "timed out",
    "worker_stopped": "the worker stopped",
}
"""Every reason code a ticket project's status may carry, each with its fixed text."""
_state: dict[str, OnTickets | None] = {}


def configure(*, on_tickets: OnTickets | None) -> None:
    """The worker's boot: ``core/cr/external.receive``, or ``None`` until it exists,
    in which case a project with an intake rule is read but makes no CRs, and its
    status says so (``intake_not_wired``)."""
    _state["on_tickets"] = on_tickets


_CODES: tuple[tuple[type[Exception], str], ...] = (
    (ticket_intake.KeyClashError, "key_clash"),
    (InvalidFilter, "invalid_filter"),
    (ticket_intake.IntakeFailedError, "intake_failed"),
    (RateLimited, "rate_limited"),
    (plan_sync.OutOfScopeError, "out_of_scope"),
    (ReconnectNeeded, "needs_reconnect"),
)


def reason(exc: Exception) -> str:
    """The status's reason code for a failed sync: the plugin's own
    (``UpstreamError.reason``), core's by kind, else ``upstream``."""
    if isinstance(exc, UpstreamError) and exc.reason in REASONS:
        return exc.reason
    return next((code for kind, code in _CODES if isinstance(exc, kind)), "upstream")


class Held(BaseModel):
    """The previous status, read leniently: anything unreadable starts afresh."""

    model_config = ConfigDict(extra="ignore")

    sha: AwareDatetime | None = None
    indexer: str | None = None
    intake_through: AwareDatetime | None = None
    held: list[dict[str, JsonValue]] = []
    stored: list[dict[str, JsonValue]] = []
    released: list[dict[str, JsonValue]] = []


def held_status(prev: JsonValue) -> Held:
    try:
        return Held.model_validate(prev if isinstance(prev, dict) else {})
    except ValidationError:
        return Held()


def checked(batch: Batch) -> list[Node]:
    """The batch's nodes once each is a ticket kind, once, with valid attrs.

    Raises:
        PluginContractError: Another kind, a ref twice, or attrs that don't fit.
    """
    seen: set[str] = set()
    for node in batch.nodes:
        if node.kind not in tickets.KINDS:
            msg = f"{node.ref}: kind isn't a ticket kind"
            raise PluginContractError(msg)
        if node.ref in seen:
            msg = f"{node.ref}: the export holds it twice"
            raise PluginContractError(msg)
        tickets.check(node)
        seen.add(node.ref)
    return list(batch.nodes)


def _cursor(nodes: list[Node], held: datetime | None, started: datetime) -> datetime:
    """The newest ``updated`` held; the read's start when a project has no issue."""
    found = [
        IssueAttrs.model_validate(n.attrs).updated for n in nodes if n.kind == "issue"
    ]
    if held is not None:
        found.append(held)
    return max(found) if found else started


async def _intake(
    connection: Connection, row: ConnectionRow, ref: str, held: Held, gone: set[str]
) -> ticket_intake.Intake | None:
    rule, on_tickets = row.scope.intake, _state.get("on_tickets")
    if rule is None or on_tickets is None:
        return None
    return await ticket_intake.run(
        on_tickets,
        connection,
        row,
        ref,
        rule,
        through=held.intake_through,
        held=held.held,
        stored=held.stored,
        released=held.released,
        gone=gone,
    )


async def sync_tickets(
    registry: Registry,
    row: ConnectionRow,
    ref: str,
    prev: JsonValue,
    *,
    incremental: bool,
) -> dict[str, JsonValue]:
    """Sync one project of ``row`` (loaded through its project). Returns the status:
    ``unchanged`` (an incremental tick that read nothing new and made no CR), ``ok``,
    or ``skipped`` when the project left the scope (or the connection went, or was
    switched off) before the load.

    Raises:
        OutOfScopeError: ``ref`` isn't in the saved scope; the plugin isn't called.
        ReconnectNeeded: The connection needs a reconnect.
        KeyClashError: Another site's project holds these keys here.
        IntakeFailedError: ``receive`` failed; nothing is stored.
        PluginError: The plugin failed or broke its contract; nothing is stored.
    """
    plan_sync.require_in_scope(row, [ref])
    if row.health == "needs_reconnect":
        raise ReconnectNeeded("the connection needs a reconnect")
    held = held_status(prev)
    full = not incremental or held.sha is None or held.indexer != MAPPER
    connection = await service.open_connection(registry, row)
    started = datetime.now(UTC)
    since = None if full or held.sha is None else held.sha - ticket_intake.OVERLAP
    query = TicketQuery(resource=ref, updated_since=since)
    read = await connection.export_transactions(query)
    nodes, gone = checked(read), ticket_intake.withheld(read)
    async with session_scope() as session:
        refs = [n.ref for n in nodes]
        if await repo.clashes(session, row.project_id, row.plugin_id, ref, refs):
            raise ticket_intake.KeyClashError("another project holds these keys here")
    intake = await _intake(connection, row, ref, held, gone)
    pending = intake.pending if intake else set[str]()
    gone |= intake.withheld if intake else set()
    load = {n.ref: n for n in nodes if n.ref not in pending}
    load |= intake.reached if intake else {}
    counts: dict[str, int] = {}
    async with session_scope() as session:
        # A scope change or a disconnect since the job began wins: it waits on this
        # lock, and the load is skipped if it already ran.
        current = await connections.lock_connection(session, row.project_id, row.id)
        if (
            current is None
            or not current.enabled
            or ref not in service.in_scope(current)
        ):
            return {"status": "skipped"}
        if load or full or gone:
            await repo.load(
                session,
                org_id=row.org_id,
                project_id=row.project_id,
                connection_id=row.id,
                system=row.plugin_id,
                object_=ref,
                nodes=list(load.values()),
                observed_at=started,
                full=full,
                keep=sorted(pending),
                withdrawn=sorted(gone),
            )
            counts = await repo.counts(session, row.project_id, row.plugin_id, ref)
    loaded = [n for n in nodes if n.ref in load]
    quiet = not full and not loaded and not gone and not (intake and intake.changed)
    unwired = row.scope.intake is not None and intake is None
    status: dict[str, JsonValue] = {
        "status": "unchanged" if quiet else "ok",
        "sha": _cursor(loaded, held.sha, started).isoformat(),
        "indexer": MAPPER,
        "error": None,
        "reason": "intake_not_wired" if unwired else None,
        "read": len(loaded),
        **counts,
    }
    if intake is not None:
        through = intake.through.isoformat() if intake.through else None
        status |= {
            "intake_through": through,
            "held": list(intake.held),
            "stored": list(intake.stored),
            "released": list(intake.released),
        }
    elif row.scope.intake is None:  # a rule removed: a later one starts afresh
        status |= {"intake_through": None, "held": [], "stored": [], "released": []}
    return status
