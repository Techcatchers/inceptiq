"""Act 6's read step (ADR 0012 §6): sync the system's resource through the existing sync
job and wait for it, as exploration does; then read the same cited symbols (code) or
line items (planning) at the commit or revision it now holds, and what PROTOLAB's
Logic reads beside them. No transaction is held across the wait or the reads.
"""

import asyncio
import time
import uuid
from dataclasses import dataclass

from core.agents.protolab.inputs import Inputs, Piece, SystemIn
from core.agents.protolab.schemas import SystemRef
from core.cr import explore_map
from core.cr.bundle import load
from core.cr.prototype.inputs import decided
from core.cr.rederive_checks import SYNCED, resource
from core.cr.snapshot import System
from core.db import Session, session_scope
from core.db.cr_rows import CrRow
from core.db.repos import connections, crs
from core.db.repos import plan as plan_repo
from core.db.rows import ConnectionRow, PlanItemRow, RepoSync
from core.integrations import sync_queue
from core.integrations.service import in_scope
from core.knowledge import impact

_clock = time.monotonic
_sleep = asyncio.sleep
"""The wait's clock and sleep: a test advances its own instead of waiting."""
POLL_S = explore_map.POLL_S
WAIT_S = explore_map.WAIT_S


@dataclass(frozen=True)
class Read:
    system: SystemIn
    """The system at the new commit: the cited symbols or line items still there
    (none: they're gone)."""
    existing: list[PlanItemRow]
    """The line items that exist now, for proposed structure (§6)."""


async def target(
    session: Session, project_id: uuid.UUID, system_id: str
) -> ConnectionRow | None:
    """The switched-on connection whose scope holds the system's resource."""
    ref = resource(system_id)
    for row in await connections.list_connections(session, project_id):
        if row.enabled and row.health != "needs_reconnect" and ref in in_scope(row):
            return row
    return None


async def _state(row: ConnectionRow, ref: str) -> RepoSync | None:
    async with session_scope() as session:
        found = await connections.project_sync_state(session, row.project_id)
    return next((r for r in found if r.connection_id == row.id and r.ref == ref), None)


async def synced(
    row: ConnectionRow, ref: str, trace: dict[str, str | None]
) -> RepoSync | None:
    """Sync ``ref`` (``enqueue_syncs`` commits, then queues; a sync already queued or
    running is the one waited for), then poll until it isn't busy. The resource as
    synced, or None when it failed, left the scope or outlived ``WAIT_S``."""
    async with session_scope() as session:
        await sync_queue.enqueue_syncs(session, row, [ref], **trace)
    deadline = _clock() + WAIT_S
    while True:
        found = await _state(row, ref)
        if found is None:
            return None
        if found.status not in sync_queue.BUSY:
            return found if found.status in SYNCED and found.sha else None
        if _clock() >= deadline:
            return None
        await _sleep(POLL_S)


async def _code(
    project_id: uuid.UUID, row: ConnectionRow, old: SystemRef, sha: str
) -> tuple[Piece, ...]:
    """The cited functions at ``sha``.

    Raises:
        index_store.IndexMissing: No index for ``sha``.
        BlobError: Storage failed.
    """
    ref = resource(old.id)
    held = System(
        connection_id=row.id,
        system=row.plugin_id,
        object=ref,
        state="done",
        commit=sha,
        error=None,
    )
    db = await explore_map.text_db(row.org_id, project_id, held)
    found = await impact.by_ref(db, [s.ref for s in old.sources], repo=ref)
    return tuple(
        Piece(
            ref=s.ref,
            path=s.path,
            start_line=s.start_line,
            lines=tuple((s.source or "").splitlines()),
        )
        for s in found
    )


def _plan(items: list[PlanItemRow], old: SystemRef) -> tuple[Piece, ...]:
    """The line items the simulation sent, at the model's revision now.

    Note: the graph's rows are the last sync's, which ``synced`` just ran; a
    revision stamped between the two reads is read as the newer one."""
    wanted = {s.ref for s in old.sources}
    model = resource(old.id)
    return tuple(
        Piece(
            ref=i.ref,
            path=f"{i.module} / {i.name}",
            start_line=1,
            lines=(i.formula or "",),
            module=i.module,
            name=i.name,
            format=i.format,
            applies_to=tuple(i.applies_to),
            model=i.object,
        )
        for i in items
        if i.object == model and i.ref in wanted
    )


async def read(
    project_id: uuid.UUID, row: ConnectionRow, old: SystemRef, sha: str
) -> Read:
    """The system at ``sha``, its pieces empty when none of its cited symbols or line
    items are there any more. A code system's index that can't be fetched raises
    (``_code``): a failure, not a finding. A planning system's existing structure is
    its own model's line items; a code system's, every model's.

    Note: a code system's proposed line item is matched by module and name across
    the project's models."""
    async with session_scope() as session:
        graph = await plan_repo.plan_graph(session, project_id)
    existing = graph.items
    if old.kind == "code":
        pieces = await _code(project_id, row, old, sha)
    else:
        pieces = _plan(graph.items, old)
        existing = [i for i in graph.items if i.object == resource(old.id)]
    ref = old.model_copy(
        update={"commit": sha, "sources": [], "today": [], "after": []}
    )
    return Read(SystemIn(ref, pieces), existing)


async def inputs(cr: CrRow, system: SystemIn) -> Inputs:
    """What the Logic reads beside the frame, as PROTOLAB read it: the request, the
    card, the decisions in force and the open questions, and the one system."""
    async with session_scope() as session:
        bundle = await load(session, cr)
        slots = await crs.list_slots(session, cr.id)
    decisions, questions, bound = decided(bundle)
    card = explore_map.explorer_card(bundle, slots)
    return Inputs(
        request=cr.text,
        card=card.text,
        decisions=tuple(decisions),
        questions=tuple(questions),
        bound=tuple(bound),
        systems=(system,),
    )
