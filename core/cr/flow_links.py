"""The index's edges among a simulation's slices, for the code path (``flow_path``):
``calls`` between code slices, ``reads`` between planning line items
(``graph.edges_among``). ``recorded`` stores them on each system as PROTOLAB's run is
stored, while the index is at the commit it read, so a later sync never moves a pinned
path. ``fallback`` reads them now, for a row stored before that (SIM-0027)."""

import uuid
from collections.abc import Sequence

from core.agents.protolab.schemas import Matrix, SystemRef
from core.cr.flow_path import Link
from core.db import Session
from core.db.cr_rows import SimulationRow
from core.db.repos import graph

_KINDS = {"code": "calls", "planning": "reads"}


async def _among(
    session: Session, project_id: uuid.UUID, systems: Sequence[SystemRef]
) -> dict[str, list[Link]]:
    return {
        s.id: await graph.edges_among(
            session, project_id, _KINDS[s.kind], [x.ref for x in s.sources]
        )
        for s in systems
        if s.kind in _KINDS
    }


async def recorded(session: Session, project_id: uuid.UUID, matrix: Matrix) -> Matrix:
    """``matrix`` with each code and planning system's ``links`` filled."""
    found = await _among(session, project_id, matrix.systems)
    systems = [
        s.model_copy(update={"links": found[s.id]}) if s.id in found else s
        for s in matrix.systems
    ]
    return matrix.model_copy(update={"systems": systems})


async def fallback(
    session: Session, project_id: uuid.UUID, row: SimulationRow
) -> list[Link]:
    """The index's edges now, for an ``ok`` row's systems that recorded none: empty
    for any other row, without a query."""
    if row.outcome != "ok" or row.cells is None:
        return []
    old = [s for s in Matrix.model_validate(row.cells).systems if s.links is None]
    found = await _among(session, project_id, old)
    return [link for links in found.values() for link in links]
