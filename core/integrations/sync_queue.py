"""Queueing the graph's sync jobs (ADR 0005 §5, ADR 0006 §5, ADR 0011 §3): Sync now, a
saved scope, a disconnect, the worker's reconcile and the tickets cron, for repos,
planning models and ticket projects alike (the job picks the kind). Every index job
goes on the ``index`` queue (``QUEUE``), so a sync never takes one of the CR loop's
slots, and a ticket project's on ``tickets`` (``queue_for``), so a long repo index
never holds its 30-second tick; the jobs themselves are in ``sync``.

The database work comes first, in the caller's transaction, which it commits once;
only then is anything queued. A job queued for a row the commit didn't keep finds
nothing to do.
"""

import uuid
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, datetime

from pydantic import JsonValue

from core import queue
from core.db import Session, session_scope
from core.db.repos import connections, graph
from core.db.rows import ConnectionRow
from core.integrations import service, sync, ticket_sync
from core.integrations.registry import Registry

QUEUE: queue.QueueName = "index"
TICKETS: queue.QueueName = "tickets"
INDEX_JOBS: list[queue.Job] = [sync.sync_resource, sync.purge]
TICKET_JOBS: list[queue.Job] = [sync.sync_resource]
TICK_CRON = "* * * * * */30"
"""Every 30 s (saq's croniter takes a sixth field, seconds)."""
BUSY = ("queued", "running")


def key(connection_id: str, ref: str) -> str:
    return f"sync:{connection_id}:{ref}"


SYNCED = ("code", "planning", "tickets", "database")
"""The categories whose resources core syncs into the graph."""


def is_code(registry: Registry, plugin_id: str) -> bool:
    """Whether the plugin's resources are repos core checks out (and purges)."""
    return service.category(registry, plugin_id) == "code"


def is_synced(registry: Registry, plugin_id: str) -> bool:
    """Whether core syncs the plugin's resources: repos, planning models or ticket
    projects."""
    return service.category(registry, plugin_id) in SYNCED


SHORT = ("tickets", "database")
"""The categories whose syncs are short jobs, on ``tickets`` (ADR 0013 §6): a
30-minute repo index on ``index`` never holds them."""


def queue_for(registry: Registry, plugin_id: str) -> queue.QueueName:
    """``tickets`` for a ticket project's or a database table's syncs, ``index``
    for any other."""
    return TICKETS if service.category(registry, plugin_id) in SHORT else QUEUE


async def _enqueue(  # noqa: PLR0913 - the job's arguments, by name
    project_id: str,
    connection_id: str,
    ref: str,
    *,
    on: queue.QueueName = QUEUE,
    request_id: str | None = None,
    traceparent: str | None = None,
    incremental: bool = False,
) -> bool:
    return await queue.enqueue(
        sync.sync_resource,
        key=key(connection_id, ref),
        queue=on,
        timeout_s=ticket_sync.TIMEOUT_S if on == TICKETS else sync.TIMEOUT_S,
        heartbeat_s=sync.HEARTBEAT_S,
        project_id=project_id,
        connection_id=connection_id,
        ref=ref,
        request_id=request_id,
        traceparent=traceparent,
        incremental=incremental,
    )


async def mark_queued(
    session: Session, row: ConnectionRow, refs: Sequence[str], *, reindex: bool = False
) -> list[str]:
    """Mark ``refs`` queued, in the caller's transaction (not one already queued or
    running). ``reindex`` clears ``sha`` and ``indexer`` too, as a failure does, so
    the job reads and loads each one again (ADR 0017 §4): one already queued is
    cleared as well, since its job reads the status when it starts; a running one is
    left to finish. Returns the refs marked."""
    patch: dict[str, JsonValue] = {
        "status": "queued",
        "queued_at": datetime.now(UTC).isoformat(),
    }
    if reindex:
        patch |= {"sha": None, "indexer": None}
    unless = ("running",) if reindex else BUSY
    return [
        ref
        for ref in refs
        if await connections.set_sync(
            session, row.project_id, row.id, ref, patch, unless=unless
        )
    ]


async def queue_syncs(
    row: ConnectionRow,
    refs: Sequence[str],
    *,
    on: queue.QueueName = QUEUE,
    request_id: str | None = None,
    traceparent: str | None = None,
) -> tuple[list[str], list[str]]:
    """Queue each of ``refs`` on ``on``, after the commit. Returns
    ``(queued, already)``: already is a resource whose job is queued or running."""
    queued: list[str] = []
    already: list[str] = []
    for ref in refs:
        fresh = await _enqueue(
            str(row.project_id),
            str(row.id),
            ref,
            on=on,
            request_id=request_id,
            traceparent=traceparent,
        )
        (queued if fresh else already).append(ref)
    return queued, already


async def enqueue_syncs(
    session: Session,
    row: ConnectionRow,
    refs: Sequence[str],
    *,
    request_id: str | None = None,
    traceparent: str | None = None,
) -> tuple[list[str], list[str]]:
    """Sync now: mark ``refs`` queued, commit, then queue each on the ``index`` queue
    (a CR's repos). A ticket project goes through ``mark_queued`` and
    ``queue_syncs(on=TICKETS)``."""
    await mark_queued(session, row, refs)
    await session.commit()
    return await queue_syncs(row, refs, request_id=request_id, traceparent=traceparent)


async def enqueue_purge(
    org_id: uuid.UUID,
    project_id: uuid.UUID,
    connection_id: uuid.UUID,
    ref: str | None = None,
) -> None:
    """Queue the removal of one repo's stored index, or the connection's (``None``),
    under ``org_id``'s prefix (ADR 0018 P.5)."""
    await queue.enqueue(
        sync.purge,
        key=f"purge:{connection_id}:{ref or '*'}",
        queue=QUEUE,
        heartbeat_s=sync.HEARTBEAT_S,
        org_id=str(org_id),
        project_id=str(project_id),
        connection_id=str(connection_id),
        ref=ref,
    )


def _marks(row: ConnectionRow, ref: str) -> set[tuple[str, bool]]:
    return {(m.column, m.sensitive) for m in row.scope.marks if m.table == ref}


def remarked(before: ConnectionRow, after: ConnectionRow) -> list[str]:
    """The in-scope tables whose personal-data marks the save changed: saving reads
    them again, so their samples and code lists follow the marks (ADR 0013 §7)."""
    kept = set(service.in_scope(before)) & set(service.in_scope(after))
    return sorted(r for r in kept if _marks(before, r) != _marks(after, r))


@dataclass(frozen=True)
class ScopeChange:
    removed: list[str]
    added: list[str]


async def scope_changed(
    session: Session, before: ConnectionRow, after: ConnectionRow
) -> ScopeChange:
    """A saved scope's database work, in the caller's transaction: a repo or model that
    left it loses its nodes and status; each repo newly in it (all of them, when the
    connection was just switched on), and each table whose marks changed, is marked
    queued. Under an intake rule, a
    project newly in it reads matches from now on (``intake_through``), so its
    backlog never becomes CRs whenever the rule was saved (ADR 0011 §4). The caller
    commits, then calls :func:`queue_scope_change`."""
    old, new = set(service.in_scope(before)), service.in_scope(after)
    removed = sorted(old - set(new))
    for ref in removed:
        await graph.delete_object(session, after.project_id, after.plugin_id, ref)
    await connections.drop_sync(session, after.project_id, after.id, removed)
    added = new if not before.enabled else [r for r in new if r not in old]
    added += [r for r in remarked(before, after) if r not in added]
    added = added if after.enabled else []
    await mark_queued(session, after, added)
    if after.scope.intake is not None:
        now: dict[str, JsonValue] = {"intake_through": datetime.now(UTC).isoformat()}
        for ref in added:
            await connections.set_sync(session, after.project_id, after.id, ref, now)
    return ScopeChange(removed, added)


async def queue_scope_change(
    after: ConnectionRow,
    change: ScopeChange,
    *,
    purge: bool = True,
    on: queue.QueueName = QUEUE,
    request_id: str | None = None,
    traceparent: str | None = None,
) -> None:
    """After the commit: purge the removed repos' stored indexes (``purge``: a planning
    model or a ticket project has none), sync the added resources on ``on``."""
    for ref in change.removed if purge else ():
        await enqueue_purge(after.org_id, after.project_id, after.id, ref)
    await queue_syncs(
        after, change.added, on=on, request_id=request_id, traceparent=traceparent
    )


async def recover() -> None:
    """The worker's startup and reconcile: re-enqueue every resource left queued or
    running on its queue (the key refuses one still queued), then sweep the index
    cache and the scratch (``sync.sweep_orphans``)."""
    registry = sync.registry()
    async with session_scope() as session:
        pending = await connections.pending_syncs(session)
        plugins = {
            r.id: r.plugin_id for r in await connections.all_connections(session)
        }
    for project_id, connection_id, ref in pending:
        on = queue_for(registry, plugins.get(connection_id, ""))
        await _enqueue(str(project_id), str(connection_id), ref, on=on)
    await sync.sweep_orphans()


async def tick() -> None:
    """The tickets cron (``TICK_CRON``, ADR 0011 §3): queue an incremental sync of
    every in-scope project of every switched-on tickets connection that doesn't need
    a reconnect. The key refuses a project whose last tick is queued or running."""
    registry = sync.registry()
    on = registry.modes()
    async with session_scope() as session:
        rows = await connections.all_connections(session)
    for row in rows:
        due = row.enabled and row.health != "needs_reconnect" and row.plugin_id in on
        if due and service.category(registry, row.plugin_id) == "tickets":
            for ref in service.in_scope(row):
                await _enqueue(
                    str(row.project_id), str(row.id), ref, on=TICKETS, incremental=True
                )
