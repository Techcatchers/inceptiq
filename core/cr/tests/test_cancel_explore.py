"""Stop during the explore stage, through the real queue (ADR 0008 §6): the job is
aborted while it waits on the repos, its exploration is closed as cancelled and never
written again, and nothing else happens."""

import asyncio
import time

import pytest

from core import queue
from core.cr import cancel, explore, explore_map
from core.cr.run_state import CANCELLED
from core.cr.tests.explore_world import World, new_cr
from core.cr.tests.test_explore import bundle_of, person, world
from core.db import session_scope
from core.db.repos import crs, explorations
from core.tests.jobs import wait

pytestmark = [pytest.mark.anyio, pytest.mark.integration]
__all__ = ["world"]  # the fixture


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


async def test_stop_while_exploring_aborts_the_job_and_freezes_the_run(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    entered = asyncio.Event()

    async def blocked(exploration_id: int, *_: object) -> list[object]:
        del exploration_id
        entered.set()
        await asyncio.Event().wait()  # the repos never finish syncing
        return []

    monkeypatch.setattr(explore_map, "wait", blocked)
    cr_id = await new_cr(world)
    sofia = await person(world, "sofia")
    assert await explore.enqueue(cr_id) is True
    async with queue.worker([explore.explore]):
        async with asyncio.timeout(10):
            await entered.wait()
        began = time.monotonic()
        async with session_scope() as session:
            cr = await crs.get_cr(session, cr_id, for_update=True)
            assert cr is not None
            assert await cancel.cancel(session, cr, sofia) == "explore"
        await cancel.abort_jobs(cr_id)
        assert time.monotonic() - began < 3
        assert await wait(f"explore:{cr_id}", timeout_s=1) == "aborted"
    bundle = await bundle_of(cr_id)
    row = bundle.explorations[0]
    assert (row.outcome, row.error_kind) == ("error", CANCELLED)
    assert bundle.cr.status == "on_hold"
    kinds = [e.type for e in bundle.events]
    assert kinds.count("run_cancelled") == 1
    assert not {"run_failed", "explored"} & set(kinds)
    cancelled = next(e for e in bundle.events if e.type == "run_cancelled")
    assert cancelled.data == {"stage": "explore", "from_status": "exploring"}
    async with session_scope() as session:  # a late write from the job lands nowhere
        await explorations.update_exploration(session, row.id, impact=[], notes=[])
    late = (await bundle_of(cr_id)).explorations[0]
    assert (late.impact, late.notes) == (row.impact, row.notes)
