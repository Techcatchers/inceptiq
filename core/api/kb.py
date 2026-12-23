"""The Knowledge base's project routes (ADR 0017 §1-§4): each source's health, the
index's entries, an entry and its neighbours, the contract versions, and Purge.

Admins only, reads included: ``require_admin`` answers 403 to editors and viewers.
Every route passes ``CurrentProject``, the one gate. Nothing here calls a system or a
model, and no response holds a token, a secret, a source body or an embedding."""

import uuid
from datetime import datetime
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, ConfigDict, TypeAdapter

from core.api.auth.deps import require_admin
from core.api.connection_view import ConnectionOut, connection_out
from core.api.deps import CurrentOrg, CurrentProject, DbSession, Plugins
from core.api.problems import INVALID, NO_NUL
from core.db.kb_rows import KbEdgeKind, KbNodeKind
from core.db.repos import connections, kb
from core.integrations import kb_health, sync_queue
from core.integrations.kb_health import KbResource, KbStale, KbTotals, PurgeOut
from core.knowledge import browse, used_in
from core.knowledge.kb_schemas import (
    KbContractPage,
    KbEntry,
    KbNeighbours,
    KbNodePage,
)
from core.logging import get_logger

log = get_logger("core.api.kb")
router = APIRouter(
    prefix="/api",
    tags=["knowledge"],
    dependencies=[Depends(require_admin)],
    responses=INVALID | {403: {"description": "Forbidden: admin only"}},
)
_AFTER = TypeAdapter(tuple[str, int])
"""A node page's sort key, ``(lower(name), id)``."""
_CONTRACT_AFTER = TypeAdapter(tuple[datetime, str, int])
"""A contract page's: its CR's ``created_at``, the CR and the version."""
GONE = "This entry is gone since the last sync"
Limit = Annotated[int, Query(ge=1, le=200)]
Search = Annotated[
    str | None, Query(min_length=browse.MIN_QUERY, max_length=200, pattern=NO_NUL)
]


class KbSource(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    connection: ConnectionOut
    resources: list[KbResource]
    stale: list[KbStale]


class KbSources(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    totals: KbTotals
    sources: list[KbSource]


class PurgeIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    objects: list[str] | None = None
    """The stale objects to purge; omitted, every stale one."""


def _after[T](cursor: str | None, shape: TypeAdapter[T]) -> T | None:
    try:
        return browse.decode(cursor, shape) if cursor else None
    except browse.BadCursorError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from None


@router.get("/projects/{project_id}/kb/sources", operation_id="kb_sources")
async def sources(
    project: CurrentProject, org: CurrentOrg, session: DbSession, plugins: Plugins
) -> KbSources:
    """Each connection with its resources' health and stale entries, and what the
    project's index holds by kind."""
    rows = await connections.list_connections(session, project.id)
    health, totals = await kb_health.health(session, plugins, org.id, project.id, rows)
    return KbSources(
        totals=totals,
        sources=[
            KbSource(
                connection=connection_out(row, admin=True),
                resources=health[row.id].resources,
                stale=health[row.id].stale,
            )
            for row in rows
        ],
    )


@router.get("/projects/{project_id}/kb/nodes", operation_id="kb_nodes")
async def nodes(  # noqa: PLR0913, PLR0917 - the page's filters, by name
    project: CurrentProject,
    session: DbSession,
    kind: KbNodeKind | None = None,
    q: Search = None,
    ref: str | None = None,
    connection_id: uuid.UUID | None = None,
    linked_to: int | None = None,
    edge: KbEdgeKind | None = None,
    direction: Literal["in", "out"] | None = None,
    cursor: str | None = None,
    limit: Limit = 50,
) -> KbNodePage:
    """Entries by name, searched (``q``: name, ref, path, signature, a formula;
    ``%`` and ``_`` match literally) or looked up by ``ref``. ``linked_to`` with
    ``edge`` and ``direction`` lists one entry's links of one kind in full. 422 for
    an unknown kind or link kind, a half-given link filter, or a bad cursor."""
    linked = None
    if linked_to is not None or edge is not None or direction is not None:
        if linked_to is None or edge is None or direction is None:
            detail = "linked_to, edge and direction go together"
            raise HTTPException(status_code=422, detail=detail)
        if await kb.get_node(session, project.id, linked_to) is None:
            raise HTTPException(status_code=404, detail=GONE)
        linked = (linked_to, edge, direction)
    found, total, after = await kb.node_page(
        session,
        project.id,
        kind=kind,
        q=q,
        ref=ref,
        connection_id=connection_id,
        linked=linked,
        after=_after(cursor, _AFTER),
        limit=limit,
    )
    return KbNodePage(
        items=[browse.node_out(n) for n in found],
        total=total,
        next_cursor=browse.encode(*after) if after else None,
    )


@router.get("/projects/{project_id}/kb/nodes/{node_id}", operation_id="kb_node")
async def node(
    node_id: int, project: CurrentProject, session: DbSession, plugins: Plugins
) -> KbEntry:
    """One entry: where it came from (a link to its lines at the version read, never
    its body), its embedded text, its links by kind, findings and "Used in". 404 for
    an ID the index no longer holds."""
    found = await kb.get_node(session, project.id, node_id)
    if found is None:
        raise HTTPException(status_code=404, detail=GONE)
    url = (
        plugins.line_url(
            found.system,
            found.object,
            found.source_version,
            found.path,
            found.start_line,
            found.end_line,
        )
        if found.path
        else None
    )
    return browse.entry(
        found,
        links=await kb.links(session, found.id),
        chunk=await kb.chunk(session, found.id),
        used_in=used_in.used_in(
            found.ref,
            await kb.contracts(session, project.id),
            await kb.latest_impacts(session, project.id),
        ),
        url=url,
    )


@router.get(
    "/projects/{project_id}/kb/nodes/{node_id}/neighbours", operation_id="kb_neighbours"
)
async def neighbours(
    node_id: int,
    project: CurrentProject,
    session: DbSession,
    per_group: Annotated[int, Query(ge=1, le=50)] = 12,
) -> KbNeighbours:
    """One hop each way, at most ``per_group`` per (direction, link kind), each
    group with its total."""
    if await kb.get_node(session, project.id, node_id) is None:
        raise HTTPException(status_code=404, detail=GONE)
    return browse.neighbours(
        await kb.neighbours(session, project.id, node_id, per_group)
    )


@router.get("/projects/{project_id}/kb/contracts", operation_id="kb_contracts")
async def contracts(
    project: CurrentProject,
    session: DbSession,
    q: Search = None,
    cursor: str | None = None,
    limit: Limit = 50,
) -> KbContractPage:
    """The project's contract versions, newest CR first; ``q`` matches a CR's ID or
    title. The detail is the Contract page."""
    found, total, after = await kb.contract_page(
        session,
        project.id,
        q=q,
        after=_after(cursor, _CONTRACT_AFTER),
        limit=limit,
    )
    return KbContractPage(
        items=[browse.contract_out(c.contract, c.title) for c in found],
        total=total,
        next_cursor=browse.encode(after[0].isoformat(), after[1], after[2])
        if after
        else None,
    )


@router.post(
    "/projects/{project_id}/connections/{connection_id}/purge",
    operation_id="connection_purge",
)
async def purge(
    connection_id: uuid.UUID,
    project: CurrentProject,
    session: DbSession,
    plugins: Plugins,
    body: PurgeIn = PurgeIn(),  # noqa: B008 - an immutable default: a bare POST purges all
) -> PurgeOut:
    """Purge stale entries (ADR 0017 §4): delete the entries of objects out of the
    scope, or in it but unreadable, with their links and chunks. The scope is never
    changed; a removed repo's stored code index goes too. Twice is zeros. 422 for an
    object that isn't stale."""
    row = await connections.get_connection(session, project.id, connection_id)
    if row is None:
        raise HTTPException(status_code=404, detail="No such connection")
    try:
        done = await kb_health.purge(session, row, body.objects)
    except kb_health.NotStaleError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from None
    if done is None:
        raise HTTPException(status_code=404, detail="No such connection")
    out, removed = done
    await session.commit()
    if sync_queue.is_code(plugins, row.plugin_id):
        for object_ in removed:
            await sync_queue.enqueue_purge(row.org_id, project.id, row.id, object_)
    log.info(
        "kb.purged",
        connection_id=str(row.id),
        outcome="ok" if out.objects else "skipped",
        attrs={
            "objects": len(out.objects),
            "nodes": out.nodes,
            "edges": out.edges,
            "chunks": out.chunks,
        },
    )
    return out
