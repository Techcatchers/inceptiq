"""A job that wakes after a cancel (ADR 0008 §6) writes nothing more: the explore stage
with its repositories in memory. The understand stage is ``test_cancel_flow.py``."""

import pytest

from core.cr import explore, explore_read
from core.cr.explore_read import Reading
from core.cr.run_state import CANCELLED
from core.cr.tests.store import Store
from core.cr.tests.test_explore_job import NO_SESSION, moves, new_cr, store

pytestmark = pytest.mark.anyio
__all__ = ["store"]  # the fixture


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


@pytest.mark.parametrize("fails", [False, True])
async def test_a_cancelled_exploration_stores_nothing_more(
    store: Store, monkeypatch: pytest.MonkeyPatch, fails: bool
) -> None:
    cr_id = await new_cr(store)

    async def cancelled_while_reading(*_: object, **__: object) -> Reading:
        await store.finish(
            NO_SESSION,
            store.explorations[-1].id,
            outcome="error",
            error_kind=CANCELLED,
        )
        return Reading(failed="explorer:Timeout") if fails else Reading()

    monkeypatch.setattr(explore_read, "read", cancelled_while_reading)
    await explore.explore(cr_id=cr_id)
    row = store.explorations[-1]
    assert (row.outcome, row.error_kind) == ("error", CANCELLED)  # the cancel's
    kinds = {e.type for e in store.events if e.cr_id == cr_id}
    assert not kinds & {"explored", "run_failed"}
    assert moves(store, cr_id) == ["exploring"]
    assert store.crs[cr_id].status == "exploring"  # the route moves it on hold
