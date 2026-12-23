"""QA for ADR 0012 §12.15 through the simulate job, on the scratch Postgres, the test
Redis and the real sandbox (``test_prototype_job``'s world), the model scripted:
interruptions mid-evaluation (test 6: Archive's abort, the abort that lost the race,
and a dead worker that ``recover`` abandons and runs again in full, each call written
once), Approve of an earlier ``ok`` run while Run again is open (the race guard), and
data safety (the interim's log line carries counts only; it stores no record beyond
what the finish stores)."""

import asyncio
import json
from datetime import UTC, datetime
from typing import Any, cast

import anyio
import pytest

from core import queue
from core.agents.protolab import agent
from core.agents.protolab.schemas import StoredRecord
from core.cr import approval, prototype, sim_phase, sim_view, simulate
from core.cr.answers import Refused
from core.cr.archive import archive
from core.cr.bundle import load
from core.cr.prototype import store, store_interim
from core.cr.tests.test_prototype_job import FP, World, box, compose, world
from core.cr.tests.test_two_runs import scripted, two_replies
from core.db import session_scope
from core.db.cr_rows import CrRow, NewSimulation, SimulationRow
from core.db.repos import crs, profile, questions, simulations
from core.logging import captured

__all__ = ["box", "compose", "world"]  # fixtures
pytestmark = [pytest.mark.anyio, pytest.mark.integration]
INTERIM_KEYS = {
    "frame",
    "records",
    "record_source",
    "runs",
    "cells",
    "picks",
    "cases",
    "baselines",
}


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


@pytest.fixture(autouse=True)
def two_runs(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(agent, "TWO_RUNS", True)


async def _rows(cr_id: str) -> tuple[list[SimulationRow], set[Any]]:
    """The CR's simulations, newest first, and its PROTOLAB ``agent_run`` IDs."""
    async with session_scope() as session:
        steps = await simulations.steps(session, cr_id)
        rows = [await simulations.get(session, s.id) for s in reversed(steps)]
        calls = await crs.list_runs(session, cr_id)
    return [r for r in rows if r], {c.id for c in calls if c.agent == "PROTOLAB"}


async def _counts(cr_id: str) -> tuple[str, int]:
    async with session_scope() as session:
        cr = await crs.get_cr(session, cr_id)
        assert cr is not None
        return cr.status, len(await questions.list_questions(session, cr_id))


async def test_archive_mid_evaluation_cancels_and_keeps_the_interims_calls(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The evaluator in flight when Archive's abort cancels the job: the row ends
    ``error``/``cancelled``, the four calls stay recorded once, and no round runs."""
    real = store_interim.evaluating
    reached, never = asyncio.Event(), asyncio.Event()

    async def held(cr: CrRow, simulation_id: str, provisional: Any) -> None:
        await real(cr, simulation_id, provisional)
        reached.set()
        await never.wait()  # the evaluator's call, in flight until cancelled

    monkeypatch.setattr(store_interim, "evaluating", held)
    status, asked = await _counts(world.cr.id)
    with scripted(monkeypatch, two_replies()):
        job = asyncio.create_task(prototype.simulate(cr_id=world.cr.id, fingerprint=FP))
        with anyio.fail_after(60):
            await reached.wait()
        async with session_scope() as session:
            cr = await crs.get_cr(session, world.cr.id, for_update=True)
            owner = await profile.ensure_person(
                session, login="sofia", app_role="editor", seen=True
            )
            assert cr is not None
            assert owner is not None
            await archive(session, cr, owner)
        job.cancel()  # what queue.abort does to the worker's task
        with pytest.raises(asyncio.CancelledError):
            await job

    (row, *_), calls = await _rows(world.cr.id)
    assert (row.outcome, row.error_kind) == ("error", "cancelled")
    assert len(row.agent_run_ids) == 4  # the frame, both runs, Run 2's cases
    assert set(row.agent_run_ids) == calls  # kept, each once
    assert row.interim is None  # cleared at the finish (the review, 25 Nov)
    assert sim_phase.phase(row) == "done"
    assert sim_view.simulation_out(row).cells == []
    assert await _counts(world.cr.id) == (status, asked)  # no round, no move


async def test_a_finish_after_the_archive_writes_only_the_later_calls(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The abort lost the race: the CR is archived while the evaluator scores and the
    job finishes; it closes as ``cancelled`` with every call once, the evaluator's
    two after the interim's four."""
    real = store_interim.evaluating

    async def archived_meanwhile(cr: CrRow, simulation_id: str, p: Any) -> None:
        await real(cr, simulation_id, p)
        async with session_scope() as session:
            await crs.update_cr(
                session, cr.id, archived_at=datetime.now(UTC), archived_by=cr.owner_id
            )

    monkeypatch.setattr(store_interim, "evaluating", archived_meanwhile)
    with scripted(monkeypatch, two_replies()):
        await prototype.simulate(cr_id=world.cr.id, fingerprint=FP)
    (row, *_), calls = await _rows(world.cr.id)
    assert (row.outcome, row.error_kind) == ("error", "cancelled")
    assert len(row.agent_run_ids) == len(set(row.agent_run_ids)) == 6
    assert set(row.agent_run_ids) == calls


async def test_a_dead_worker_mid_evaluation_is_abandoned_and_run_again_in_full(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The worker dies while the evaluator scores (nothing closes the row): ``recover``
    abandons it and queues a new run, which starts over; no call is written twice
    and the abandoned row's four stay its own."""
    real = store_interim.evaluating
    dead = {"on": True}

    class DiedError(Exception):
        pass

    async def dies(cr: CrRow, simulation_id: str, provisional: Any) -> None:
        await real(cr, simulation_id, provisional)
        if dead["on"]:
            raise DiedError

    async def nothing(started: Any, kind: str) -> None:
        del started, kind  # a dead worker closes nothing

    monkeypatch.setattr(store_interim, "evaluating", dies)
    monkeypatch.setattr(store, "fail", nothing)
    with scripted(monkeypatch, two_replies()), pytest.raises(DiedError):
        await prototype.simulate(cr_id=world.cr.id, fingerprint=FP)
    (first, *_), _ = await _rows(world.cr.id)
    assert sim_phase.phase(first) == "evaluating"
    async with session_scope() as session:
        cr = await crs.get_cr(session, world.cr.id)
        assert cr is not None
        with pytest.raises(Refused) as refused:
            await approval.approve(session, cr.id, cr.owner_id, FP, first.id)
        assert (refused.value.status, refused.value.detail) == (
            409,
            approval.EVALUATING,
        )
        await session.rollback()

    monkeypatch.setattr(prototype, "ABANDON_S", -60)  # "started long ago"
    await prototype.recover()
    key = f"simulate:{world.cr.id}:{FP}"
    assert await queue.pending(key)  # abandoned counts as never run
    await queue.abort(key)

    dead["on"] = False
    with scripted(monkeypatch, two_replies()):
        await prototype.simulate(cr_id=world.cr.id, fingerprint=FP)
    (second, abandoned), calls = await _rows(world.cr.id)
    assert (abandoned.id, abandoned.outcome, abandoned.error_kind) == (
        first.id,
        "error",
        "abandoned",
    )
    assert abandoned.agent_run_ids == first.agent_run_ids  # its four, untouched
    assert sim_phase.phase(abandoned) == "done"
    assert second.outcome == "ok"
    assert len(second.agent_run_ids) == len(set(second.agent_run_ids)) == 6
    assert not set(second.agent_run_ids) & set(abandoned.agent_run_ids)  # full run
    assert calls == set(second.agent_run_ids) | set(abandoned.agent_run_ids)
    assert len(calls) == 10


async def test_an_earlier_ok_run_cant_be_approved_while_run_again_is_open(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The guard is on any open row: Run again's running row, then its interim, both
    refuse Approve of the earlier ``ok`` simulation at the same fingerprint."""
    with scripted(monkeypatch, two_replies()):
        await prototype.simulate(cr_id=world.cr.id, fingerprint=FP)
    (earlier, *_), _ = await _rows(world.cr.id)
    assert earlier.outcome == "ok"

    async def attempt() -> tuple[int, str] | None:
        async with session_scope() as session:
            cr = await crs.get_cr(session, world.cr.id)
            assert cr is not None
            try:
                await approval.approve(session, cr.id, cr.owner_id, FP, earlier.id)
            except Refused as refused:
                return refused.status, refused.detail
            finally:
                await session.rollback()
        return None

    before = await attempt()  # the control: not the open-row refusal
    assert before is None or before[1] not in {
        approval.EVALUATING,
        approval.SIMULATING,
    }
    async with session_scope() as session:
        again = await simulations.create(
            session, world.cr.org_id, world.cr.id, NewSimulation(fingerprint=FP)
        )
    assert await attempt() == (409, approval.SIMULATING)
    async with session_scope() as session:
        cr = await crs.get_cr(session, world.cr.id)
        assert cr is not None
        assert simulate.approvable(await load(session, cr)) is None
        stored = await simulations.evaluating(
            session,
            again.id,
            interim={"at": datetime.now(UTC).isoformat(), "cells": earlier.cells},
            agent_run_ids=[],
        )
        assert stored
    assert await attempt() == (409, approval.EVALUATING)


async def test_the_interim_logs_counts_only_and_stores_what_the_finish_stores(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    written_view: list[dict[str, Any]] = []
    real = store_interim.evaluating

    async def kept(cr: CrRow, simulation_id: str, provisional: Any) -> None:
        await real(cr, simulation_id, provisional)
        async with session_scope() as session:
            got = await simulations.get(session, simulation_id)
        assert got is not None
        assert got.interim is not None
        written_view.append(got.interim)  # read while it evaluates: cleared after

    monkeypatch.setattr(store_interim, "evaluating", kept)
    with captured() as lines, scripted(monkeypatch, two_replies()):
        await prototype.simulate(cr_id=world.cr.id, fingerprint=FP)
    (row, *_), _ = await _rows(world.cr.id)
    assert row.interim is None  # cleared at the finish (the review, 25 Nov)
    (interim,) = written_view
    assert set(interim) == INTERIM_KEYS  # nothing beyond §12.15 b's columns
    assert interim["records"] == row.records  # the same records, no more
    assert interim["record_source"] == row.record_source
    assert interim["frame"] == row.frame  # the evaluator moved no figure here

    written = [line for line in lines if line.get("event") == "simulation.interim"]
    assert len(written) == 1
    attrs = cast("dict[str, object]", written[0]["attrs"])
    assert set(attrs) == {"calls", "cells", "agreed", "differing"}
    assert all(isinstance(v, int) for v in attrs.values())
    assert attrs["calls"] == 4

    logged = json.dumps(lines, default=str)
    stored = [StoredRecord.model_validate(r) for r in row.records]
    values = [
        v
        for r in stored
        for v in r.values.values()
        if isinstance(v, str) and len(v) > 3
    ]
    assert values  # the check has something to find
    assert not [v for v in values if v in logged]  # no record value in any line
    assert "def " not in logged  # no code


async def test_the_stage_and_approve_agree_while_an_older_fingerprint_is_open(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    with scripted(monkeypatch, two_replies()):
        await prototype.simulate(cr_id=world.cr.id, fingerprint=FP)
    async with session_scope() as session:
        await simulations.create(
            session, world.cr.org_id, world.cr.id, NewSimulation(fingerprint="0" * 64)
        )
    async with session_scope() as session:
        cr = await crs.get_cr(session, world.cr.id)
        assert cr is not None
        bundle = await load(session, cr)
        refused = None
        try:
            await approval.approve(
                session,
                cr.id,
                cr.owner_id,
                FP,
                bundle.simulation.id if bundle.simulation else None,
            )
        except Refused as error:
            refused = (error.status, error.detail)
        await session.rollback()
    assert refused == (409, approval.SIMULATING)  # Approve refuses: the guard holds
    assert simulate.approvable(bundle) is None  # and the stage agrees (bundle.open)
