"""LOGIQ's run end to end (ADR 0004 §4), with a scripted model on a real Redis and
Postgres: the CR moves, its questions are routed and D-0142 is reused; a provider
error leaves a ``run_failed`` event and Retry works; two schema failures end in
``needs_clarification``; a worker restart re-enqueues an unfinished run."""

import asyncio
import os
from collections.abc import AsyncIterator

import pytest

from core import queue, redis
from core.agents.logiq.tests.cr1042 import JSON, TEXT
from core.agents.testing import scripted
from core.cr import areas, intake
from core.cr.bundle import load
from core.cr.tests.explore_world import PICKS
from core.cr.understand import understand
from core.db import session_scope
from core.db.cr_rows import CrRow, NewDecision
from core.db.repos import crs, decisions, departments, profile
from core.db.rows import Project
from core.db.testing import grant, match
from core.logging import captured
from core.tests.jobs import wait

pytestmark = [
    pytest.mark.anyio,
    pytest.mark.integration,
    pytest.mark.usefixtures("asks_at_understand"),  # these read the questions it asks
]
DEPARTMENTS = {"lena": ["Finance"], "tomas": ["Finance"], "aisha": ["Sales Ops"]}


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


@pytest.fixture
async def world(engine_on: None) -> AsyncIterator[Project]:
    """Committed rows in the scratch schema, and the queue on the test Redis."""
    stale = await redis.connect(os.environ["REDIS_URL"])
    await stale.flushdb()  # pyright: ignore[reportUnknownMemberType] - test db only
    await stale.aclose()
    await queue.connect(os.environ["REDIS_URL"])
    async with session_scope() as session:
        org, _ = await profile.put_org(session, slug="k", name="Kestrel")
        project = await profile.create_project(session, name="P")
        for login, names in {"sofia": [], **DEPARTMENTS}.items():
            await profile.ensure_person(
                session, login=login, app_role="editor", seen=False
            )
            await grant(session, org.id, project.id, login, names)
        await match(session, org.id, project.id, PICKS)
        await decisions.add_decision(
            session,
            org.id,
            NewDecision(
                key="finance.credits.reduce_basis",
                scope={},
                value="Customer credits reduce the basis",
                department_id=(
                    await departments.create_department(session, org.id, "Finance")
                )[0].id,
                decided_by=None,
                cr_id="CR-0991",
            ),
            decision_id="D-0142",
        )
    yield project
    await queue.disconnect()


async def submit(project: Project) -> CrRow:
    async with session_scope() as session:
        org = await profile.get_org(session)
        assert org is not None
        people = {p.login: p for p in await profile.list_people(session, org.id)}
        cr, created = await intake.submit(
            session, org.id, project, people["sofia"], TEXT, None
        )
    assert created
    return cr


async def run_once(cr_id: str) -> str:
    async with queue.worker([understand]):
        return await wait(f"understand:{cr_id}", timeout_s=30)


async def test_the_run_routes_reuses_scores_and_waits(
    world: Project, monkeypatch: pytest.MonkeyPatch
) -> None:
    cr = await submit(world)
    assert await intake.enqueue(cr.id) is True
    assert await intake.enqueue(cr.id) is False  # the same key never queues twice
    with scripted(monkeypatch, [JSON]):
        assert await run_once(cr.id) == "complete"
    async with session_scope() as session:
        found = await crs.get_cr(session, cr.id)
        assert found is not None
        bundle = await load(session, found)
    assert found.status == "awaiting_answers"
    assert found.change_type == "logic_change"
    statuses = {q.key: q.status for q in bundle.questions}
    assert statuses == {  # no department picked: proposed to the requester (ADR 0010)
        "comp.policy.by": "proposed",
        "crm.deal.amendments": "proposed",
        "finance.credits.reduce_basis": "reused",
        "comp.quota.threshold": "proposed",
    }
    asked = {q.key: q.routed_to for q in bundle.questions if q.status == "proposed"}
    assert set(map(tuple, asked.values())) == {(found.owner_id,)}
    assert bundle.risk is not None
    assert (bundle.risk.impact, bundle.risk.likelihood, bundle.risk.level) == (
        5,
        3,
        "High",
    )
    assert bundle.run is not None
    assert (bundle.run.outcome, bundle.run.prompt_hash is not None) == ("ok", True)
    assert [e.to_status for e in bundle.events if e.type == "status_changed"] == [
        "received",
        "understanding",
        "needs_clarification",
        "awaiting_answers",
    ]


async def test_a_failed_resolve_never_fails_the_understand_run(
    world: Project, monkeypatch: pytest.MonkeyPatch
) -> None:
    """ADR 0014 §2: the Matcher's cache can't be filled; LOGIQ still reads and asks,
    and the failure is logged by kind only."""

    async def broken(*_: object) -> None:
        msg = "the cache is down"
        raise RuntimeError(msg)

    monkeypatch.setattr(areas, "_resolve", broken)
    cr = await submit(world)
    assert await intake.enqueue(cr.id) is True
    with scripted(monkeypatch, [JSON]), captured() as logs:
        assert await run_once(cr.id) == "complete"
    async with session_scope() as session:
        found = await crs.get_cr(session, cr.id)
    assert found is not None
    assert found.status == "awaiting_answers"
    failed = [line for line in logs if line["event"] == "areas.resolve_failed"]
    assert [f["attrs"] for f in failed] == [{"kind": "RuntimeError"}]


async def test_a_provider_error_is_a_failed_run_and_retry_works(
    world: Project, monkeypatch: pytest.MonkeyPatch
) -> None:
    cr = await submit(world)

    def boom() -> str:
        msg = "provider down"
        raise ConnectionError(msg)

    with scripted(monkeypatch, [boom]):
        await intake.enqueue(cr.id)
        await run_once(cr.id)
    async with session_scope() as session:
        failed = await crs.get_cr(session, cr.id)
        assert failed is not None
        bundle = await load(session, failed)
        assert failed.status == "understanding"
        assert bundle.run is not None
        assert (bundle.run.outcome, bundle.run.error_kind) == (
            "error",
            "ConnectionError",
        )
        assert bundle.events[-1].type == "run_failed"
        await intake.request_run(session, failed)
    with scripted(monkeypatch, [JSON]):
        assert await intake.enqueue(cr.id) is True
        assert await run_once(cr.id) == "complete"
    async with session_scope() as session:
        done = await crs.get_cr(session, cr.id)
    assert done is not None
    assert done.status == "awaiting_answers"


async def test_two_schema_failures_end_in_needs_clarification(
    world: Project, monkeypatch: pytest.MonkeyPatch
) -> None:
    cr = await submit(world)
    with scripted(monkeypatch, ["{}", "not json"]):
        await intake.enqueue(cr.id)
        await run_once(cr.id)
    async with session_scope() as session:
        found = await crs.get_cr(session, cr.id)
        assert found is not None
        bundle = await load(session, found)
    assert found.status == "needs_clarification"
    assert bundle.run is not None
    assert bundle.run.outcome == "schema_invalid"
    assert any(e.type == "finding" for e in bundle.events)


async def test_a_restart_re_enqueues_an_unfinished_run(
    world: Project, monkeypatch: pytest.MonkeyPatch
) -> None:
    cr = await submit(world)  # committed, never enqueued: the crash between the two
    with scripted(monkeypatch, [JSON]):
        async with queue.worker([understand], startup=intake.recover):
            assert await wait(f"understand:{cr.id}", timeout_s=30) == "complete"


async def test_a_dead_workers_run_is_swept_and_reconciled_by_the_cron(
    world: Project, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(intake, "HEARTBEAT_S", 1)
    cr = await submit(world)
    assert await intake.enqueue(cr.id) is True
    # A worker takes the job and dies: it never reports in again.
    main = queue._queue("inceptiq")  # pyright: ignore[reportPrivateUsage]
    dead = await main.dequeue()
    assert dead is not None
    await dead.update(
        status=type(dead.status)("active"), attempts=1, started=dead.queued
    )
    client = await redis.connect(os.environ["REDIS_URL"])
    await client.delete(main._sweep)  # pyright: ignore
    await client.aclose()
    every_second = [(intake.recover, "* * * * * *")]
    with scripted(monkeypatch, [JSON]):
        async with queue.worker([understand], cron=every_second, sweep_s=1):
            status = await settled(cr.id)
    assert status == "awaiting_answers"  # never left stuck mid-run


async def settled(cr_id: str) -> str:
    """The CR's status once LOGIQ's run has left it (polls Postgres; no event to await)."""
    async with asyncio.timeout(30):
        for _ in iter(int, 1):
            async with session_scope() as session:
                found = await crs.get_cr(session, cr_id)
            assert found is not None
            if found.status not in {"received", "understanding"}:
                return found.status
            await asyncio.sleep(0.2)
    raise AssertionError  # unreachable: the loop ends by returning or timing out
