"""An archived CR starts no job: PROTOLAB's simulation isn't queued
or opened, LOGIQ's understand stage reads nothing, and the worker's reconciles skip it;
once unarchived it is due again. Explore is checked on the in-memory store."""

from datetime import UTC, datetime

import pytest

from core.cr import explore, prototype, understand
from core.cr.prototype import store as simulation_store
from core.cr.prototype.runs import Outcome
from core.cr.prototype.store import SIMULATES, Finished
from core.cr.tests.store import Store
from core.cr.tests.test_explore_job import NO_SESSION, new_cr, store
from core.db import session_scope
from core.db.cr_rows import CrRow, NewSimulation
from core.db.repos import crs, explorations, profile, simulations

pytestmark = pytest.mark.anyio
__all__ = ["store"]  # the fixture
FP = "a" * 64


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


async def _archived() -> CrRow:
    """A CR in business review at ``FP`` with LOGIQ's run open, archived."""
    async with session_scope() as session:
        org, _ = await profile.put_org(session, slug="k", name="Kestrel")
        project = await profile.create_project(session, name="Comp")
        owner = await profile.ensure_person(
            session, login="sofia", app_role="editor", seen=True
        )
        assert owner is not None
        cr = await crs.create_cr(
            session,
            org_id=org.id,
            project_id=project.id,
            owner_id=owner.id,
            title="Pay 8%",
            text="Pay 8% commission on closed deals, net of customer credits.",
            status="in_business_review",
            idempotency_key=None,
        )
        await crs.open_run(
            session,
            org_id=org.id,
            cr_id=cr.id,
            agent="LOGIQ",
            version="0.0.0",
            model="workhorse",
        )
        return await crs.update_cr(
            session,
            cr.id,
            fingerprint=FP,
            archived_at=datetime.now(UTC),
            archived_by=owner.id,
        )


async def _never_run() -> list[str]:
    async with session_scope() as session:
        return [c for c, _ in await simulations.never_run(session, SIMULATES)]


@pytest.mark.integration
async def test_an_archived_cr_starts_no_job_until_it_is_unarchived(
    engine_on: None,
) -> None:
    del engine_on
    cr = await _archived()
    assert not await prototype.enqueue_if_needed(cr)  # never reaches the queue
    assert await simulation_store.start(cr.id, FP) is None
    assert cr.id not in await _never_run()
    await understand.understand(cr_id=cr.id)  # no model: it stops at the start
    async with session_scope() as session:
        after = await crs.get_cr(session, cr.id)
        run = await crs.latest_run(session, cr.id)
        await crs.update_cr(session, cr.id, status="ready_to_explore")
        waiting = await explorations.waiting_crs(session)
    assert after is not None
    assert after.status == "in_business_review"
    assert run is not None
    assert run.ended_at is None
    assert cr.id not in waiting
    async with session_scope() as session:
        await crs.update_cr(
            session,
            cr.id,
            status="in_business_review",
            archived_at=None,
            archived_by=None,
        )
    assert cr.id in await _never_run()  # due again, once unarchived


async def test_explore_leaves_an_archived_cr_alone(store: Store) -> None:
    cr_id = await new_cr(store)
    owner = store.crs[cr_id].owner_id
    await store.update_cr(
        NO_SESSION, cr_id, archived_at=datetime.now(UTC), archived_by=owner
    )
    await explore.explore(cr_id=cr_id)
    assert store.explorations == []
    assert store.crs[cr_id].status == "ready_to_explore"
    assert store.queued == []


@pytest.mark.integration
async def test_a_run_that_finishes_after_the_archive_fails_as_cancelled(
    engine_on: None,
) -> None:
    """The abort lost the race: the finish finds the CR archived and stores the run as
    the abort would, asking nothing and moving nothing."""
    del engine_on
    cr = await _archived()
    async with session_scope() as session:
        row = await simulations.create(
            session, cr.org_id, cr.id, NewSimulation(fingerprint=FP)
        )
        before = len(await crs.list_events(session, cr.id))
    started = simulation_store.Started(cr, row.id, FP)
    assert await simulation_store.finish(started, Outcome(outcome="ok")) == Finished()
    async with session_scope() as session:
        done = await simulations.get(session, row.id)
        after = await crs.get_cr(session, cr.id)
        events = await crs.list_events(session, cr.id)
    assert done is not None
    assert (done.outcome, done.error_kind) == ("error", "cancelled")
    assert done.ended_at is not None
    assert after is not None
    assert after.status == "in_business_review"
    assert len(events) == before
