"""The graph's sync jobs (ADR 0005 §5, ADR 0006 §5, ADR 0011 §3): ``sync_resource``,
one resource per run, keyed ``sync:<connection_id>:<ref>`` so a resource is never synced
twice at once; and ``purge``, which removes a repo's stored ``text.db`` and its
cached copies (ADR 0018). Queueing them is ``sync_queue``'s (``index``, or ``tickets``
for a ticket project).

**One job, three kinds:** a planning plugin's resource is a model, synced by
``plan_sync.sync_config``; a tickets plugin's is a project, synced by
``ticket_sync.sync_tickets``; any other is a repo, synced here, the only kind with a
stored index. The job picks by the plugin's manifest; ``sync_status`` says what a
failure stores.

``require_project`` → the plugin's ``checkout`` → **unchanged** when the SHA and the
indexer string match the index held and the bucket holds it → a fresh clone in a
scratch directory → index (inside an ``IQ_INDEX_CONCURRENCY`` slot) → ``text.db``,
stored → history and CODEOWNERS → the scratch removed → the load, in a transaction
that holds the connection's row lock. The status is written in a
transaction of its own, under the same lock. No transaction is held across git, the
indexer or the network.

**A repo that left the scope wins.** If the scope dropped it, or the connection went,
mid-run, nothing is stored and its stored index is purged: the run counts as skipped.

The status lives in ``connection.sync.resources[<ref>]``; ``sha`` and ``indexer`` there
name what the index holds, so a failure clears them and the next run re-indexes. The
auth header goes to git only; no log line or status holds it, an author's email, a
command's output or a repo's text.
"""

import asyncio
import contextlib
import shutil
import time
import uuid
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

from pydantic import JsonValue

from core import index_store, workspace
from core.blobs import BlobError
from core.db import session_scope
from core.db.repos import connections, profile
from core.db.rows import ConnectionRow
from core.integrations import (
    plan_sync,
    repo_sync,
    service,
    sync_status,
    table_sync,
    ticket_sync,
)
from core.integrations.registry import Registry
from core.integrations.sync_status import Kind
from core.logging import bound, get_logger

TIMEOUT_S = 1800
HEARTBEAT_S = 60
log = get_logger("core.integrations.sync")


@dataclass(frozen=True)
class _Env:
    registry: Registry
    redis_url: str
    index_slots: int
    plan_embeddings: bool
    on_synced: OnSynced | None


type OnSynced = Callable[[uuid.UUID, str | None, str | None], Awaitable[None]]
"""Called with the project, the request ID and the ``traceparent`` after a repo or a
model settles ``ok``: the suggestions' trigger (ADR 0009 §1), injected by the worker.
Its failure never fails the sync."""
_state: dict[str, _Env] = {}


def configure(
    registry: Registry,
    *,
    redis_url: str,
    index_slots: int,
    plan_embeddings: bool,
    on_synced: OnSynced | None = None,
) -> None:
    """The worker's boot. ``plan_embeddings`` is ``Settings.plan_embeddings`` (ADR
    0006 §6); ``on_synced`` runs after a repo or model settles ``ok`` only."""
    _state["env"] = _Env(registry, redis_url, index_slots, plan_embeddings, on_synced)


def _env() -> _Env:
    try:
        return _state["env"]
    except KeyError:
        msg = "sync.configure() hasn't run: the worker configures it at boot"
        raise RuntimeError(msg) from None


def registry() -> Registry:
    """The worker's registry, for the jobs that queue syncs (the tickets cron)."""
    return _env().registry


def _now() -> str:
    return datetime.now(UTC).isoformat()


_KINDS: dict[str | None, Kind] = {
    "planning": "model",
    "tickets": "tickets",
    "database": "table",
}
_SHORT = ("tickets", "table")
"""The kinds on the ``tickets`` queue, with its shorter timeout."""


def kind_of(registry: Registry, plugin_id: str) -> Kind:
    """What the plugin's resources are: a repo unless it is planning, tickets or a
    database."""
    return _KINDS.get(service.category(registry, plugin_id), "repo")


def _kind(registry: Registry, row: ConnectionRow) -> Kind:
    return kind_of(registry, row.plugin_id)


async def _begin(
    project_id: uuid.UUID, connection_id: uuid.UUID, ref: str, env: _Env, *, tick: bool
) -> tuple[ConnectionRow, uuid.UUID, JsonValue] | None:
    """Load the connection through its project and mark the resource running, a
    model's or ticket project's ``reason`` cleared; a ``tick`` (the tickets cron's
    incremental read) keeps the last status until it settles. ``None``: the connection
    or project is gone, the resource left the scope, or the connection is off (its
    graph kept). Returns the row, the org and the resource's previous status."""
    async with session_scope() as session:
        org = await profile.get_org(session)
        if org is None:
            return None
        try:
            await service.require_project(session, org.id, project_id)
        except service.ProjectAccessError:
            return None
        row = await connections.get_connection(session, project_id, connection_id)
        if row is None or not row.enabled or ref not in service.in_scope(row):
            return None
        resources = row.sync.get("resources")
        prev = resources.get(ref) if isinstance(resources, dict) else None
        kind = _kind(env.registry, row)
        patch: dict[str, JsonValue] = {"status": "running", "started_at": _now()}
        if kind != "repo":
            patch["reason"] = None
        if kind == "table":
            patch["error_code"] = None
        if not (tick and kind == "tickets"):
            await connections.set_sync(session, project_id, connection_id, ref, patch)
    return row, org.id, prev


@dataclass
class _Outcome:
    status: dict[str, JsonValue]
    plugin_id: str | None = None
    kind: Kind | None = None
    """No ``on_synced`` after a ticket project: its cursor moves on every edit, and the
    suggestions never read tickets (ADR 0011 §3)."""
    error_kind: str | None = None
    hook_error: str | None = None
    """``on_synced``'s failure, after an ``ok`` settle: logged, never the sync's."""


async def _notify(
    project_id: str, request_id: str | None, traceparent: str | None
) -> str | None:
    """Run ``on_synced``; its failure's kind, or ``None``."""
    hook = _env().on_synced
    if hook is None:
        return None
    try:
        await hook(uuid.UUID(project_id), request_id, traceparent)
    except Exception as exc:  # noqa: BLE001 - the sync settled; this is only logged
        return type(exc).__name__
    return None


async def _settle(
    row: ConnectionRow,
    ref: str,
    prev: JsonValue,
    outcome: _Outcome,
    started: float,
) -> None:
    """Store the status under the connection's row lock. A resource that left the
    scope (or a connection that went) stores nothing, and a repo loses its stored
    index; a connection switched off before the load keeps its previous status."""
    seconds = round(time.perf_counter() - started, 1)
    async with session_scope() as session:
        current = await connections.lock_connection(session, row.project_id, row.id)
        gone = current is None or ref not in service.in_scope(current)
        if not gone:
            done: dict[str, JsonValue] = outcome.status | {
                "finished_at": _now(),
                "seconds": seconds,
            }
            if outcome.status["status"] == "skipped":  # switched off mid-run
                done = {"status": "queued"}
                if isinstance(prev, dict):
                    done = prev
            await connections.set_sync(session, row.project_id, row.id, ref, done)
    if gone:
        if outcome.kind == "repo":  # the upload came before the load
            with contextlib.suppress(BlobError):  # logged; the lifecycle rule backs it
                await index_store.purge(
                    str(row.org_id), str(row.project_id), str(row.id), ref
                )
        outcome.status, outcome.error_kind = {"status": "skipped"}, None


async def _sync(  # noqa: PLR0913 - one run's parts, by name
    env: _Env,
    kind: Kind,
    row: ConnectionRow,
    org_id: uuid.UUID,
    ref: str,
    prev: JsonValue,
    *,
    incremental: bool,
) -> dict[str, JsonValue]:
    if kind == "model":
        return await plan_sync.sync_config(
            env.registry, row, ref, prev, embeddings=env.plan_embeddings
        )
    if kind == "tickets":
        return await ticket_sync.sync_tickets(
            env.registry, row, ref, prev, incremental=incremental
        )
    if kind == "table":
        return await table_sync.sync_table(env.registry, row, ref)
    return await repo_sync.attempt(env, row, org_id, ref, prev)


async def _run(
    env: _Env,
    project_id: str,
    connection_id: str,
    ref: str,
    outcome: _Outcome,
    *,
    incremental: bool,
) -> None:
    """One sync, into ``outcome``. A failure is stored with ``sha`` and ``indexer``
    cleared (the disk or the graph may hold neither), and never retried; a
    cancellation is stored too, then re-raised."""
    pid, cid = uuid.UUID(project_id), uuid.UUID(connection_id)
    begun = await _begin(pid, cid, ref, env, tick=incremental)
    if begun is None:
        outcome.status = {"status": "skipped"}
        return
    row, org_id, prev = begun
    outcome.plugin_id = row.plugin_id
    outcome.kind = kind = _kind(env.registry, row)
    started = time.perf_counter()
    try:
        outcome.status = await _sync(
            env, kind, row, org_id, ref, prev, incremental=incremental
        )
    except asyncio.CancelledError:  # the job's timeout, or the worker stopping
        limit = ticket_sync.TIMEOUT_S if kind in _SHORT else TIMEOUT_S
        timed_out = time.perf_counter() - started >= limit - 1
        outcome.status = sync_status.stopped(kind, timed_out=timed_out)
        outcome.error_kind = "TimeoutError" if timed_out else "CancelledError"
        await asyncio.shield(_settle(row, ref, prev, outcome, started))
        raise
    except Exception as exc:  # noqa: BLE001 - every failure is stored and logged
        outcome.status = sync_status.failure(kind, exc)
        outcome.error_kind = sync_status.error_kind(exc)
    await _settle(row, ref, prev, outcome, started)


async def sync_resource(
    *,
    project_id: str,
    connection_id: str,
    ref: str,
    request_id: str | None = None,
    traceparent: str | None = None,
    incremental: bool = False,
) -> None:
    """The queue job: sync one resource (a repo, a planning model or a ticket
    project) of one connection. Safe to run twice. Logs one ``plugin.sync`` whatever
    happens, with the request that queued it (PRD 16): at debug for an ``unchanged``
    tick of the tickets cron (``incremental``), which runs every 30 s."""
    trace_id = traceparent.split("-")[1] if traceparent else uuid.uuid4().hex
    with bound(
        project_id=project_id,
        connection_id=connection_id,
        request_id=request_id,
        trace_id=trace_id,
    ):
        started = time.perf_counter()
        outcome = _Outcome({"status": "failed"})
        try:
            await _run(
                _env(), project_id, connection_id, ref, outcome, incremental=incremental
            )
            if outcome.status["status"] == "ok" and outcome.kind not in _SHORT:
                outcome.hook_error = await _notify(project_id, request_id, traceparent)
        except BaseException as exc:
            outcome.error_kind = outcome.error_kind or type(exc).__name__
            if outcome.status["status"] != "skipped":
                outcome.status = {**outcome.status, "status": "failed"}
            raise
        finally:
            status = str(outcome.status["status"])
            fields: dict[str, object] = {
                "plugin_id": outcome.plugin_id,
                "duration_ms": round((time.perf_counter() - started) * 1000),
                "attrs": {"status": status}
                | (
                    {"reason": reason}
                    if (reason := outcome.status.get("reason"))
                    else {}
                ),
            }
            if outcome.error_kind:
                fields["error"] = {"kind": outcome.error_kind}
            if outcome.hook_error:  # the sync is ok; the trigger after it failed
                fields["attrs"] = {"status": status, "on_synced": outcome.hook_error}
                log.warning("plugin.sync", outcome="ok", **fields)
            elif status == "failed":
                log.error("plugin.sync", outcome="error", **fields)
            elif incremental and status == "unchanged":
                log.debug("plugin.sync", outcome="ok", **fields)
            else:
                outcome_ = "skipped" if status == "skipped" else "ok"
                log.info("plugin.sync", outcome=outcome_, **fields)


async def purge(
    *, org_id: str, project_id: str, connection_id: str, ref: str | None = None
) -> None:
    """The queue job: remove one repo's stored index and cached copies (``ref``, ADR
    0018 §4 and P.5) or the whole connection's. A repo back in the scope by now is
    kept: its next sync owns it."""
    if ref is not None:
        async with session_scope() as session:
            pid, cid = uuid.UUID(project_id), uuid.UUID(connection_id)
            row = await connections.get_connection(session, pid, cid)
        if row is not None and ref in service.in_scope(row):
            return
    await index_store.purge(org_id, project_id, connection_id, ref)


async def sweep_orphans() -> int:
    """Delete every repo directory in the index cache that no connection's scope holds
    now (a purge that was lost), then the scratch a killed sync left and the cached
    copies idle past ``index_store.IDLE_S`` (ADR 0018 P.7 and P.8); returns how many
    repo directories went. Nothing to do on a worker with no cache (no code plugin)."""
    root = index_store.cache_dir()
    if root is None:
        return 0
    async with session_scope() as session:
        rows = await connections.all_connections(session)
    wanted: set[Path] = set()
    for row in rows:
        for ref in service.in_scope(row):
            try:
                repo = workspace.repo_dir(root, str(row.project_id), str(row.id), ref)
            except workspace.WorkspaceError:
                continue  # never a path: nothing on disk to keep
            wanted.add(repo)
    orphans = [
        d for d in await asyncio.to_thread(workspace.repos, root) if d not in wanted
    ]
    for orphan in orphans:
        await asyncio.to_thread(shutil.rmtree, orphan, ignore_errors=True)
    await asyncio.to_thread(workspace.sweep_scratch)
    await index_store.expire()
    return len(orphans)
