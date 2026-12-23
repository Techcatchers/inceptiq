"""ADR 0012 §12.15 through the simulate job, on the scratch Postgres, the test Redis and
the real sandbox container (``test_prototype_job``'s world), the model scripted: the
interim write records the calls so far and the provisional view on the open row, with
no outcome, event, question or move; Approve is 409 meanwhile; the finish writes each
later call once, after the stored IDs, each run keeping its ``agent_run``."""

import asyncio
import contextlib
import uuid
from datetime import UTC, datetime
from typing import Any

import pytest

from core.agents.protolab import agent
from core.agents.protolab.schemas import Run
from core.cr import approval, prototype, sim_phase
from core.cr.answers import Refused
from core.cr.prototype import store_interim
from core.cr.tests.test_prototype_job import FP, World, box, compose, world
from core.cr.tests.test_two_runs import scripted, two_replies
from core.db import session_scope
from core.db.cr_rows import CrRow, SimulationRow
from core.db.repos import crs, simulations
from core.logging import captured

__all__ = ["box", "compose", "world"]  # fixtures
pytestmark = [pytest.mark.anyio, pytest.mark.integration]


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


async def test_the_interim_then_the_finish_record_each_call_once(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(agent, "TWO_RUNS", True)
    seen: dict[str, Any] = {}
    real = store_interim.evaluating

    async def evaluating(cr: CrRow, simulation_id: str, provisional: Any) -> None:
        await real(cr, simulation_id, provisional)
        async with session_scope() as session:
            row = await simulations.get(session, simulation_id)
            assert row is not None
            seen["row"] = row
            seen["events"] = len(await crs.list_events(session, cr.id))
            try:
                await approval.approve(session, cr.id, cr.owner_id, FP, simulation_id)
            except Refused as refused:
                seen["approve"] = (refused.status, refused.detail)
            await session.rollback()

    monkeypatch.setattr(store_interim, "evaluating", evaluating)
    async with session_scope() as session:
        before = len(await crs.list_events(session, world.cr.id))
    with scripted(monkeypatch, two_replies()):
        await prototype.simulate(cr_id=world.cr.id, fingerprint=FP)

    interim = seen["row"]
    assert sim_phase.phase(interim) == "evaluating"
    assert interim.outcome is None
    assert (interim.frame, interim.cells, interim.picks) == (None, None, None)
    assert (interim.evaluation, interim.guessed) == (None, [])
    assert len(interim.agent_run_ids) == 4  # the frame, both runs, Run 2's cases
    assert interim.interim is not None
    assert interim.interim["cells"]
    assert seen["events"] == before  # no event, question or move
    assert seen["approve"] == (409, "PROTOLAB is still evaluating which run to pick")

    async with session_scope() as session:
        row = await simulations.latest(session, world.cr.id, FP, ok_only=True)
        calls = await crs.list_runs(session, world.cr.id)
    assert row is not None
    assert row.agent_run_ids[:4] == interim.agent_run_ids  # the prefix, unchanged
    assert len(row.agent_run_ids) == len(set(row.agent_run_ids)) == 6
    mine = [c for c in calls if c.id in set(row.agent_run_ids)]
    assert len(mine) == 6  # one row per call, none written twice
    by_id = {c.id: c for c in mine}
    assert [by_id[i].purpose for i in row.agent_run_ids] == [
        "frame",
        "logic",
        "logic",
        "cases",
        "evaluate",
        "evaluate",
    ]
    before_ids = [Run.model_validate(r).agent_run_id for r in interim.interim["runs"]]
    after_ids = [Run.model_validate(r).agent_run_id for r in row.runs]
    assert before_ids == after_ids  # each run keeps its agent_run
    assert row.interim is None  # cleared at the finish: no duplicate view kept


async def test_the_interim_writes_nothing_on_a_closed_row(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    """An abort or ``abandon`` closed it first: no calls and no view."""
    monkeypatch.setattr(agent, "TWO_RUNS", True)
    real = store_interim.evaluating

    async def closed_first(cr: CrRow, simulation_id: str, provisional: Any) -> None:
        async with session_scope() as session:
            await simulations.finish(
                session,
                simulation_id,
                outcome="error",
                error_kind="cancelled",
                ended_at=datetime.now(UTC),
            )
        await real(cr, simulation_id, provisional)
        raise RuntimeError("stop here")  # the job's own path no longer matters

    monkeypatch.setattr(store_interim, "evaluating", closed_first)
    with scripted(monkeypatch, two_replies()), pytest.raises(RuntimeError):
        await prototype.simulate(cr_id=world.cr.id, fingerprint=FP)
    async with session_scope() as session:
        row = await simulations.latest(session, world.cr.id, FP)
        calls = await crs.list_runs(session, world.cr.id)
    assert row is not None
    assert (row.interim, row.agent_run_ids) == (None, [])
    assert not [c for c in calls if c.agent == "PROTOLAB"]


async def _interim_then(
    world: World, monkeypatch: pytest.MonkeyPatch, then: Any
) -> tuple[SimulationRow, list[uuid.UUID]]:
    """Run the job; right after the interim is written, ``then(cr, simulation_id)``.
    Returns the row as the job left it and the IDs the interim stored."""
    monkeypatch.setattr(agent, "TWO_RUNS", True)
    stored: list[uuid.UUID] = []
    real = store_interim.evaluating

    async def evaluating(cr: CrRow, simulation_id: str, provisional: Any) -> None:
        await real(cr, simulation_id, provisional)
        async with session_scope() as session:
            row = await simulations.get(session, simulation_id)
        assert row is not None
        stored.extend(row.agent_run_ids)
        await then(cr, simulation_id)

    monkeypatch.setattr(store_interim, "evaluating", evaluating)
    with scripted(monkeypatch, two_replies()), contextlib.suppress(BaseException):
        await prototype.simulate(cr_id=world.cr.id, fingerprint=FP)
    async with session_scope() as session:
        row = await simulations.latest(session, world.cr.id, FP)
    assert row is not None
    return row, stored


async def test_a_cancel_mid_evaluation_clears_the_view_and_keeps_its_calls(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Stop or archive's abort cancels the job: ``store.fail`` closes the row, the
    interim's calls stay recorded, and its view, read rows and all, is gone."""

    async def cancelled(cr: CrRow, simulation_id: str) -> None:
        del cr, simulation_id
        raise asyncio.CancelledError

    row, stored = await _interim_then(world, monkeypatch, cancelled)
    assert (row.outcome, row.error_kind) == ("error", "cancelled")
    assert row.interim is None
    assert len(stored) == 4
    assert row.agent_run_ids == stored  # their spend kept


async def test_the_finishs_archived_branch_records_only_the_later_calls(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Archived while the evaluator scored, the abort lost the race: the finish
    closes it as ``error``/``cancelled``, writing the evaluator's calls after the
    interim's, none twice, and clears the view."""

    async def archived(cr: CrRow, simulation_id: str) -> None:
        del simulation_id
        async with session_scope() as session:
            await crs.update_cr(
                session, cr.id, archived_at=datetime.now(UTC), archived_by=cr.owner_id
            )

    row, stored = await _interim_then(world, monkeypatch, archived)
    assert (row.outcome, row.error_kind) == ("error", "cancelled")
    assert row.interim is None
    assert row.agent_run_ids[:4] == stored
    assert len(row.agent_run_ids) == len(set(row.agent_run_ids)) == 6


async def test_a_failed_interim_write_never_fails_the_run(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    """It is logged with its kind only, the evaluator runs, and the finish records
    every call itself (no prefix was stored)."""
    monkeypatch.setattr(agent, "TWO_RUNS", True)

    async def broken(*_: object) -> None:
        raise RuntimeError("SECRET-ROW-VALUE")

    monkeypatch.setattr(store_interim, "_write", broken)
    with captured() as lines, scripted(monkeypatch, two_replies()):
        await prototype.simulate(cr_id=world.cr.id, fingerprint=FP)
    async with session_scope() as session:
        row = await simulations.latest(session, world.cr.id, FP)
    assert row is not None
    assert (row.outcome, row.interim) == ("ok", None)
    assert len(row.agent_run_ids) == len(set(row.agent_run_ids)) == 6
    (failed,) = [line for line in lines if line.get("event") == "simulation.interim"]
    assert (failed["outcome"], failed["error"]) == ("error", {"kind": "RuntimeError"})
    assert "SECRET-ROW-VALUE" not in str(lines)
