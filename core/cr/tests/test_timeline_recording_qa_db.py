"""QA for what each ``agent_run`` writer records, against the scratch
Postgres and the test Redis with the model scripted (no paid call): LOGIQ's read and
Titler through the understand job, the Matcher and the Suggester each store their
``purpose``, and a reply refused then retried stores ``refusals = 1``."""

import json
import uuid

import pytest

from core.agents.logiq.tests.cr1042 import JSON
from core.agents.testing import scripted
from core.cr import areas, intake, suggest
from core.cr.tests.test_areas import pick, project
from core.cr.tests.test_suggest_job import GOOD, World
from core.cr.tests.test_suggest_job import world as suggest_world
from core.cr.tests.test_titling import NAMED, titler_on
from core.cr.tests.test_understand import run_once, submit, world
from core.db import session_scope, testing
from core.db.cr_rows import AgentRunRow, RunResult
from core.db.repos import crs
from core.db.rows import Project

__all__ = ["project", "suggest_world", "titler_on", "world"]  # fixtures
pytestmark = [pytest.mark.anyio, pytest.mark.integration]
BAD = '{"not": "the schema"}'


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


async def _runs(agent: str) -> list[AgentRunRow]:
    async with session_scope() as session:
        return await testing.agent_runs(session, agent)


async def test_the_read_and_the_titler_store_purpose_and_one_refusal(
    world: Project, monkeypatch: pytest.MonkeyPatch, titler_on: list[RunResult]
) -> None:
    del titler_on
    cr = await submit(world)
    named = json.dumps({"title": NAMED})
    with scripted(monkeypatch, [BAD, named, BAD, JSON]):
        await intake.enqueue(cr.id)
        assert await run_once(cr.id) == "complete"
    async with session_scope() as session:
        runs = await crs.list_runs(session, cr.id)
    got = sorted((r.agent, r.purpose, r.tries, r.refusals, r.timed) for r in runs)
    assert got == [
        ("LOGIQ", "read", 1, 1, True),
        (crs.TITLER, "title", 1, 1, True),
    ]


async def test_a_clean_read_stores_no_refusal(
    world: Project, monkeypatch: pytest.MonkeyPatch, titler_on: list[RunResult]
) -> None:
    del titler_on
    cr = await submit(world)
    with scripted(monkeypatch, [json.dumps({"title": NAMED}), JSON]):
        await intake.enqueue(cr.id)
        assert await run_once(cr.id) == "complete"
    async with session_scope() as session:
        runs = await crs.list_runs(session, cr.id)
    assert sorted((r.purpose, r.refusals) for r in runs) == [("read", 0), ("title", 0)]


async def test_the_matcher_stores_match_and_one_refusal(
    project: tuple[uuid.UUID, uuid.UUID], monkeypatch: pytest.MonkeyPatch
) -> None:
    org_id, project_id = project
    replies = [BAD, pick("Finance")] + [pick("none")] * 3
    with scripted(monkeypatch, replies):
        await areas.resolve(org_id, project_id, ["invoice.terms"])
    runs = await _runs(crs.MATCHER)
    assert sorted((r.purpose, r.refusals, r.tries) for r in runs) == [
        ("match", 0, 1),
        ("match", 0, 1),
        ("match", 0, 1),
        ("match", 1, 1),
    ]
    assert {(r.cr_id, r.project_id) for r in runs} == {(None, project_id)}


async def test_the_suggester_stores_suggest_and_one_refusal(
    suggest_world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    with scripted(monkeypatch, [BAD, GOOD]):
        await suggest.suggest(project_id=str(suggest_world.project_id))
    (run,) = await _runs(suggest.AGENT)
    assert (run.purpose, run.refusals, run.tries, run.outcome) == (
        "suggest",
        1,
        1,
        "ok",
    )


async def test_a_cancelled_read_keeps_its_purpose(
    world: Project, monkeypatch: pytest.MonkeyPatch
) -> None:
    from core.cr import cancel, understand  # noqa: PLC0415
    from core.db.repos import profile  # noqa: PLC0415

    cr = await submit(world)

    async def cancelled(cr_id: str, trace_id: str) -> None:
        del trace_id
        async with session_scope() as session:
            found = await crs.get_cr(session, cr_id, for_update=True)
            assert found is not None
            people = await profile.list_people(session, found.org_id)
            owner = next(p for p in people if p.id == found.owner_id)
            await cancel.cancel(session, found, owner)

    monkeypatch.setattr(understand, "_retitle", cancelled)
    with scripted(monkeypatch, []):
        await intake.enqueue(cr.id)
        assert await run_once(cr.id) == "complete"
    async with session_scope() as session:
        runs = await crs.list_runs(session, cr.id)
    (read,) = [r for r in runs if r.agent == "LOGIQ"]
    assert read.error_kind is not None  # cancelled
    assert read.purpose == "read"
