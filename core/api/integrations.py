"""Integrations and a project's connections (ADR 0003 §2). The connect flow is in
``connect.py``.

Every project route passes ``CurrentProject``, the one gate, and loads connections only
through that project, so project A's row is a 404 through project B's routes. Writes
are admin only, but anyone with access to the project may ask an admin to reconnect.
Everyone with access reads its connections; the whole grant (``resources``), the
authorizing account and the tenant are sent to admins only, and everyone else sees the
in-scope resources, their names only. No response holds a token.

No database transaction is held across a plugin's network calls: the routes read,
commit, call the plugin, then write in a fresh transaction.
"""

import uuid
from datetime import UTC, datetime

from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import BaseModel, ConfigDict

from core.api.auth.deps import CurrentAuth, is_admin, require_admin
from core.api.connection_view import ConnectionOut, connection_out
from core.api.deps import CurrentProject, DbSession, Plugins, RequestTrace
from core.api.problems import INVALID
from core.cr import suggest
from core.db.repos import connections as repo
from core.db.rows import (
    ConnectionRow,
    IntegrationScope,
)
from core.integrations import service, sync_queue, tickets
from core.integrations.tokens import ReconnectNeeded
from core.logging import get_logger
from inceptiq_sdk import InvalidFilter, Manifest, PluginError

Admin = [Depends(require_admin)]
log = get_logger("core.api.integrations")

router = APIRouter(prefix="/api", tags=["integrations"], responses=INVALID)


class Integration(BaseModel):
    manifest: Manifest
    enabled: bool
    """Listed in ``IQ_PLUGINS_ENABLED``, so projects may connect it."""
    sign_in: bool
    """Its OAuth sign-in is offered here. ``False`` for a plugin deployed for its
    credentials route alone (ADR 0019 §1), so only the token form connects."""


class SyncIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    refs: list[str] | None = None
    """Repos or models to sync; omitted, every one in the scope."""
    reindex: bool = False
    """Re-index (ADR 0017 §4, admins only): read and load each one again, even at an
    unchanged commit or revision; a ticket project's cursor restarts."""


class SyncOut(BaseModel):
    queued: list[str]
    already: list[str]
    """Already queued or running: nothing new was queued for these."""


class ScopeIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    scope: IntegrationScope
    enabled: bool
    dry_run: bool = False
    """Check the intake rule and answer as if saved, storing nothing: "Check
    filter" (ADR 0011 §6)."""


MAX_TABLES = 200
"""A database connection's scope holds at most this many tables (ADR 0013 §6).
Note: a ceiling for the index, not a limit of the database."""


async def _connection(
    session: DbSession, project: CurrentProject, connection_id: uuid.UUID
) -> ConnectionRow:
    row = await repo.get_connection(session, project.id, connection_id)
    if row is None:
        raise HTTPException(status_code=404, detail="No such connection")
    return row


async def _checked(
    session: DbSession,
    plugins: Plugins,
    row: ConnectionRow,
    scope: IntegrationScope,
    by: str | None,
) -> IntegrationScope:
    """The scope with its intake rule checked by the system (ADR 0011 §4). A refusal
    (``InvalidFilter``) passes through: ``problems`` answers it as ``422``
    ``filter_refused`` with the system's words, for the admin who wrote the filter."""
    if scope.intake is None:
        return scope
    await session.commit()  # no transaction across the system's reads
    try:
        now = datetime.now(UTC)
        return await tickets.check_intake(plugins, row, scope, now=now, by=by)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from None
    except InvalidFilter:
        raise  # problems.py: 422 filter_refused, the system's words as they are
    except PluginError as exc:
        raise HTTPException(status_code=502, detail=service.failure(exc)) from None


@router.get("/integrations", operation_id="integrations_list")
async def list_integrations(plugins: Plugins) -> list[Integration]:
    enabled = plugins.modes()
    return [
        Integration(manifest=m, enabled=m.id in enabled, sign_in=plugins.signs_in(m.id))
        for m in plugins.manifests()
    ]


@router.get("/projects/{project_id}/connections", operation_id="connections_list")
async def list_connections(
    project: CurrentProject, caller: CurrentAuth, session: DbSession
) -> list[ConnectionOut]:
    rows = await repo.list_connections(session, project.id)
    return [connection_out(row, admin=is_admin(caller)) for row in rows]


@router.get(
    "/projects/{project_id}/connections/{connection_id}/held",
    operation_id="connection_held",
)
async def held_issues(
    connection_id: uuid.UUID,
    project: CurrentProject,
    session: DbSession,
    caller: CurrentAuth,
) -> list[tickets.HeldIssue]:
    """A tickets connection's issues waiting for an owner (ADR 0011 §6), each with
    its summary, link and reporter joined from the stored issue: an admin maps the
    reporter's account to a person ("This is…", ``PATCH /api/people/{id}``) and the
    next tick releases it. Empty for any other connection. The reporter's account is
    sent to admins only: only they map people."""
    row = await _connection(session, project, connection_id)
    found = await tickets.held(session, row)
    if is_admin(caller):
        return found
    return [h.model_copy(update={"reporter_account": None}) for h in found]


@router.put(
    "/projects/{project_id}/connections/{connection_id}",
    operation_id="connection_put",
    dependencies=Admin,
)
async def put_scope(  # noqa: PLR0913, PLR0917 - FastAPI dependencies
    connection_id: uuid.UUID,
    body: ScopeIn,
    project: CurrentProject,
    session: DbSession,
    plugins: Plugins,
    trace: RequestTrace,
    caller: CurrentAuth,
) -> ConnectionOut:
    """Pick one, several or all of the connection's resources, and switch it on or
    off for this project. A planning or tickets connection can't take "all" (422). A
    tickets connection's intake rule is checked by the system on save: refused, 422
    with its words; accepted, stored with ``since`` (now, unless the filter is
    unchanged) and the match count; with ``dry_run``, only checked and answered."""
    row = await _connection(session, project, connection_id)
    on = row.plugin_id in plugins.modes()
    if (body.enabled or body.scope.intake) and not on:
        raise HTTPException(status_code=409, detail="The plugin isn't enabled")
    category = service.category(plugins, row.plugin_id)
    if body.scope.all and category in ("planning", "tickets", "database"):
        # Its token may read colleagues' models or projects: only refs picked one by
        # one are read (ADR 0006 §8, ADR 0011 §1).
        detail = f"A {category} connection's scope lists its resources; it can't be all"
        raise HTTPException(status_code=422, detail=detail)
    refs = body.scope.resources
    if category == "database" and len(refs) > MAX_TABLES:
        detail = f"At most {MAX_TABLES} tables: {len(refs)} are picked"
        raise HTTPException(status_code=422, detail=detail)
    granted = {resource.ref for resource in row.resources or ()}
    if len(set(refs)) != len(refs) or not set(refs) <= granted:
        detail = f"Not granted, or listed twice: {sorted(set(refs) - granted)}"
        raise HTTPException(status_code=422, detail=detail)
    scope = await _checked(session, plugins, row, body.scope, caller.user)
    if body.dry_run:
        return connection_out(row.model_copy(update={"scope": scope}), admin=True)
    stored = await repo.put_scope(
        session, project.id, connection_id, scope=scope, enabled=body.enabled
    )
    if stored is None:
        raise HTTPException(status_code=404, detail="No such connection")
    change = None
    if sync_queue.is_synced(plugins, row.plugin_id):
        change = await sync_queue.scope_changed(session, row, stored)
        stored = await repo.get_connection(session, project.id, connection_id)
    await session.commit()
    if change is not None and stored is not None:
        await sync_queue.queue_scope_change(
            stored,
            change,
            purge=sync_queue.is_code(plugins, row.plugin_id),
            on=sync_queue.queue_for(plugins, row.plugin_id),
            request_id=trace.request_id,
            traceparent=trace.traceparent,
        )
        if change.removed:  # an add triggers it when its sync settles
            await suggest.enqueue(
                project.id, request_id=trace.request_id, traceparent=trace.traceparent
            )
    return connection_out(stored or row, admin=True)


@router.post(
    "/projects/{project_id}/connections/{connection_id}/refresh",
    operation_id="connection_refresh",
    dependencies=Admin,
)
async def refresh(
    connection_id: uuid.UUID,
    project: CurrentProject,
    session: DbSession,
    plugins: Plugins,
) -> ConnectionOut:
    """Check health and re-read the grant, store both, and return the row. A dead
    authorization answers 409 ``reconnect_needed``."""
    row = await _connection(session, project, connection_id)
    if row.plugin_id not in plugins.modes():
        raise HTTPException(status_code=409, detail="The plugin isn't enabled")
    return connection_out(await service.refresh(session, plugins, row), admin=True)


@router.delete(
    "/projects/{project_id}/connections/{connection_id}",
    operation_id="connection_delete",
    status_code=204,
    dependencies=Admin,
)
async def delete(
    connection_id: uuid.UUID,
    project: CurrentProject,
    session: DbSession,
    plugins: Plugins,
) -> None:
    """Delete our row and its tokens only: nothing is revoked in the system
    (``manage_url`` is where to do that). Its graph (code or planning) goes with the
    row, and its stored text indexes by ``purge``."""
    row = await _connection(session, project, connection_id)
    await repo.delete_connection(session, project.id, connection_id)
    await session.commit()
    await plugins.drop(row.plugin_id, str(row.id))
    if sync_queue.is_code(plugins, row.plugin_id):
        await sync_queue.enqueue_purge(row.org_id, project.id, row.id)


@router.post(
    "/projects/{project_id}/connections/{connection_id}/sync",
    operation_id="connection_sync",
    status_code=202,
    responses={
        409: {
            "description": "The plugin isn't enabled, the connection holds nothing to"
            " sync, is switched off, or needs a reconnect (`type` `reconnect_needed`)"
        }
    },
)
async def sync_now(  # noqa: PLR0913, PLR0917 - FastAPI dependencies
    connection_id: uuid.UUID,
    project: CurrentProject,
    session: DbSession,
    plugins: Plugins,
    trace: RequestTrace,
    caller: CurrentAuth,
    body: SyncIn = SyncIn(),  # noqa: B008 - an immutable default: a bare POST syncs all
) -> SyncOut:
    """Sync now: queue the repos or planning models (default: every one in the scope).
    Admins and editors (the gate refuses a viewer's POST); ``reindex``, admins only
    (403). 409 when the plugin isn't enabled, the connection holds nothing to sync, is
    off or needs a reconnect; 422 for a ref outside the scope."""
    if body.reindex and not is_admin(caller):
        raise HTTPException(status_code=403, detail="Forbidden: admin only")
    row = await _connection(session, project, connection_id)
    if row.plugin_id not in plugins.modes():
        raise HTTPException(status_code=409, detail="The plugin isn't enabled")
    if not sync_queue.is_synced(plugins, row.plugin_id):
        raise HTTPException(
            status_code=409, detail="The connection holds nothing to sync"
        )
    if not row.enabled:
        raise HTTPException(status_code=409, detail="The connection is switched off")
    if row.health == "needs_reconnect":
        raise ReconnectNeeded(row.health_detail)  # 409 reconnect_needed
    scope = service.in_scope(row)
    refs = scope if body.refs is None else body.refs
    if outside := sorted(set(refs) - set(scope)):
        raise HTTPException(status_code=422, detail=f"Not in the scope: {outside}")
    refs = list(dict.fromkeys(refs))
    marked = await sync_queue.mark_queued(session, row, refs, reindex=body.reindex)
    await session.commit()
    if body.reindex:
        log.info(
            "kb.reindex_queued",
            connection_id=str(row.id),
            outcome="ok" if marked else "skipped",
            attrs={"refs": len(marked)},
        )
    queued, already = await sync_queue.queue_syncs(
        row,
        refs,
        on=sync_queue.queue_for(plugins, row.plugin_id),
        request_id=trace.request_id,
        traceparent=trace.traceparent,
    )
    return SyncOut(queued=queued, already=already)


@router.post(
    "/projects/{project_id}/connections/{connection_id}/reconnect-request",
    operation_id="connection_reconnect_request",
    status_code=204,
)
async def reconnect_request(
    connection_id: uuid.UUID,
    project: CurrentProject,
    caller: CurrentAuth,
    session: DbSession,
) -> Response:
    """Ask an admin to reconnect. Anyone with access to the project may, while the
    connection needs a reconnect; asking again updates who and when. 409 otherwise."""
    row = await _connection(session, project, connection_id)
    if not await repo.request_reconnect(session, project.id, row.id, caller.user or ""):
        raise HTTPException(status_code=409, detail="The connection doesn't need one")
    await session.commit()
    log.info("plugin.reconnect_requested", plugin_id=row.plugin_id, outcome="ok")
    return Response(status_code=204)
