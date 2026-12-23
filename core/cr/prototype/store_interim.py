"""The simulate job's provisional write (ADR 0012 §12.15 b), and the steps ``finish``
shares with it: once both runs and Run 2's cases are in and the evaluator is about to
score, the calls so far are recorded and Simulate's view of code's provisional picks
is stored in ``simulation.interim``, so the screen and the Timeline show the runs while
the evaluator scores. One transaction, the CR locked first as ``finish`` does; only on
a row still open. No event, question, price or status: the round, pricing and the
loop stay in ``finish``, on the final picks."""

import uuid

from pydantic import JsonValue

from core.agents.protolab import agent
from core.agents.protolab.schemas import Matrix, Run
from core.cr import flow_links
from core.cr.coverage import Baseline
from core.cr.prototype import inherited
from core.cr.prototype.pipeline import Outcome
from core.cr.sim_view import AGREE
from core.db import Session, session_scope
from core.db.cr_rows import CrRow
from core.db.repos import crs, explorations, simulations
from core.logging import get_logger

AGENT = "PROTOLAB"
log = get_logger("core.cr.prototype")


async def ledger(
    session: Session, cr: CrRow, done: Outcome, *, stored: int = 0
) -> list[uuid.UUID]:
    """An ``agent_run`` row per ledger entry after the first ``stored`` (the ones the
    interim recorded), so no call is written twice."""
    ids: list[uuid.UUID] = []
    for model, started, result in done.ledger[stored:]:
        recorded = await explorations.record_run(
            session,
            org_id=cr.org_id,
            cr_id=cr.id,
            agent=AGENT,
            version=agent.VERSION,
            model=model,
            started_at=started,
            result=result,
        )
        ids.append(recorded.id)
    return ids


def linked(done: Outcome, ids: list[uuid.UUID]) -> list[Run]:
    """Each run with its ``agent_run``: the frame's calls come first, then each run's
    in order; a re-run with no model keeps the code's own runs."""
    at = done.frames
    return [
        r.model_copy(
            update={
                "agent_run_id": ids[i + at] if i + at < len(ids) else r.agent_run_id
            }
        )
        for i, r in enumerate(done.runs)
    ]


async def shown(
    session: Session, project_id: uuid.UUID, done: Outcome, matrix: Matrix | None
) -> tuple[Matrix | None, list[Baseline]]:
    """The matrix as Simulate shows it, with the index's edges among each system's
    slices at the commit the run read (``flow_links.recorded``), and the inherited
    cases compared on it (ADR 0015 §4)."""
    if matrix is None:
        return None, list(done.baselines)
    matrix = await flow_links.recorded(session, project_id, matrix)
    values = {r.id: r.values for r in done.records}
    return matrix, inherited.compare(done.baselines, matrix, values, done.frame)


async def evaluating(cr: CrRow, simulation_id: str, provisional: Outcome) -> None:
    """Record the calls so far and store the provisional view on the open row; a row
    closed meanwhile (an abort, ``abandon``) or an archived CR gets nothing, not even
    the calls. A write that fails is logged and the run goes on to the evaluator: the
    view is a courtesy, and the finish then records every call (no prefix stored)."""
    try:
        counts = await _write(cr, simulation_id, provisional)
    except Exception as error:  # noqa: BLE001 - logged; the run never fails for it
        log.warning(
            "simulation.interim",
            cr_id=cr.id,
            outcome="error",
            error={"kind": type(error).__name__},
        )
        return
    if counts is not None:
        log.info("simulation.interim", cr_id=cr.id, outcome="ok", attrs=counts)


async def _write(
    cr: CrRow, simulation_id: str, provisional: Outcome
) -> dict[str, int] | None:
    async with session_scope() as session:
        locked = await crs.get_cr(session, cr.id, for_update=True)
        row = await simulations.get(session, simulation_id)
        if locked is None or locked.archived_at is not None:
            return None
        if row is None or row.outcome is not None:
            return None
        ids = await ledger(session, cr, provisional)
        matrix, baselines = await shown(
            session, cr.project_id, provisional, provisional.matrix
        )
        frame = provisional.frame
        interim: dict[str, JsonValue] = {
            "frame": frame.model_dump(mode="json") if frame else None,
            "records": [r.model_dump(mode="json") for r in provisional.records],
            "record_source": provisional.record_source,
            "runs": [r.model_dump(mode="json") for r in linked(provisional, ids)],
            "cells": matrix.model_dump(mode="json") if matrix else None,
            "picks": [p.model_dump(mode="json") for p in provisional.pick_rows or []],
            "cases": provisional.cases.model_dump(mode="json")
            if provisional.cases
            else None,
            "baselines": [b.model_dump(mode="json") for b in baselines],
        }
        if not await simulations.evaluating(
            session, simulation_id, interim=interim, agent_run_ids=ids
        ):
            await session.rollback()  # closed between the read and the write
            return None
    cells = matrix.cells if matrix else []
    agreed = sum(c.agreement in AGREE for c in cells)
    return {
        "calls": len(ids),
        "cells": len(cells),
        "agreed": agreed,
        "differing": len(cells) - agreed,
    }
