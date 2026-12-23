"""QA for ``agent_run.ended_at`` through the simulate job on the scratch Postgres, the
test Redis and the real sandbox container (``test_prototype_job``'s world), with the
model scripted and each call staggered: every stored row ends at its own call, at or
after its start, and the frame's row ends before the runs start (SIM-0047)."""

from datetime import UTC, datetime, timedelta

import pytest

from core.agents.protolab import agent
from core.agents.protolab.tests.world import TO_BE
from core.agents.testing import scripted_by_alias
from core.cr import prototype
from core.cr.tests.test_prototype_job import FP, World, box, compose, world
from core.cr.tests.test_prototype_pipeline import replies
from core.cr.tests.test_run_ends_qa import STEP, staggered
from core.cr.tests.test_two_runs import scripted, two_replies
from core.db import session_scope
from core.db.repos import crs, simulations

__all__ = ["box", "compose", "world"]  # fixtures
pytestmark = [pytest.mark.anyio, pytest.mark.integration]


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


async def _stored(world: World) -> list[datetime]:
    async with session_scope() as session:
        row = await simulations.latest(session, world.cr.id, FP, ok_only=True)
        runs = await crs.list_runs(session, world.cr.id)
    assert row is not None
    mine = [r for r in runs if r.id in set(row.agent_run_ids)]
    assert len(mine) == len(row.agent_run_ids)
    ends = [r.ended_at for r in mine]
    assert all(e is not None for e in ends)
    assert len(set(ends)) == len(ends), [(r.model, r.ended_at) for r in mine]
    for r in mine:
        assert r.ended_at is not None
        assert r.ended_at - r.started_at >= timedelta(seconds=STEP)
    framed = min(mine, key=lambda r: r.started_at)
    assert framed.ended_at is not None
    assert all(framed.ended_at <= r.started_at for r in mine if r is not framed)
    return [e for e in ends if e is not None]


async def test_two_runs_store_each_calls_own_end(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(agent, "TWO_RUNS", True)
    with scripted(monkeypatch, two_replies()), staggered(monkeypatch):
        await prototype.simulate(cr_id=world.cr.id, fingerprint=FP)
        finished = datetime.now(UTC)  # on staggered's frozen clock: the job's finish
    ends = await _stored(world)
    assert len(ends) == 6
    assert min(ends) < finished - timedelta(seconds=STEP)


@pytest.mark.usefixtures("k3")
async def test_k3_stores_each_calls_own_end(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    with (
        scripted_by_alias(monkeypatch, replies(TO_BE, TO_BE, TO_BE)),
        staggered(monkeypatch),
    ):
        await prototype.simulate(cr_id=world.cr.id, fingerprint=FP)
        finished = datetime.now(UTC)  # on staggered's frozen clock: the job's finish
    ends = await _stored(world)
    assert len(ends) == 4
    assert min(ends) < finished - timedelta(seconds=STEP)
