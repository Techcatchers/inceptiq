"""The suggestion routes (ADR 0009 §6) against Postgres and the test Redis: the GET
shape and that it never generates, Refresh and its 409, dismiss and undo with their
roles and 404s, and ``from_suggestion`` on ``POST /crs``."""

import os
import uuid
from datetime import UTC, datetime

import pytest
from httpx import AsyncClient
from pydantic import JsonValue

from core import queue, redis
from core.api.auth.tests.support import settings
from core.api.tests.conftest import Api
from core.api.tests.test_crs import USERS, sign_in
from core.cr import suggest
from core.db.cr_rows import NewSuggestion, RunResult
from core.db.repos import crs, explorations, plan, suggestions
from core.db.testing import Sessions
from core.db.tests.test_graph import seed
from core.logging import captured
from core.tests.planning import SYSTEM, batch

pytestmark = [pytest.mark.anyio, pytest.mark.integration]
MODEL = "w1/m1"
BASIS = f"{MODEL}:line_item/i3"


@pytest.fixture
async def stored(db: Sessions) -> tuple[uuid.UUID, uuid.UUID, uuid.UUID]:
    """A project whose graph holds a model, with two suggestions on it; the project,
    the suggestions."""
    stale = await redis.connect(os.environ["REDIS_URL"])
    await stale.flushdb()  # pyright: ignore[reportUnknownMemberType] - test db only
    await stale.aclose()
    org, project, conn = await seed(db)
    async with db() as s:
        await plan.load_batch(
            s,
            org_id=org,
            project_id=project,
            connection_id=conn,
            system=SYSTEM,
            object_=MODEL,
            batch=batch(MODEL, "v1"),
            observed_at=datetime.now(UTC),
        )
        run = await explorations.record_run(
            s,
            org_id=org,
            cr_id=None,
            project_id=project,
            agent="LOGIQ",
            version="0.3.0",
            model="everyday",
            started_at=datetime.now(UTC),
            result=RunResult(outcome="ok"),
        )
        cite: dict[str, JsonValue] = {
            "ref": BASIS,
            "kind": "line_item",
            "label": "Basis",
            "parent": "Comp Model",
        }
        await suggestions.replace(
            s,
            org_id=org,
            project_id=project,
            agent_run_id=run.id,
            snapshot={},
            new=[
                NewSuggestion(text=t, change_type="logic_change", why="w", cites=[cite])
                for t in ("Make Basis leave out credits", "Make Basis read amendments")
            ],
        )
        a, b = await suggestions.listed(s, project)
        await s.commit()
    return project, a.id, b.id


async def client(api: Api) -> AsyncClient:
    return await api(settings(ui_auth_users_json=USERS))


async def test_the_get_lists_them_and_never_generates(
    api: Api, stored: tuple[uuid.UUID, uuid.UUID, uuid.UUID]
) -> None:
    project, a, _ = stored
    http = await client(api)
    val = await sign_in(http, "val")
    got = await http.get(f"/api/projects/{project}/suggestions", headers=val)
    assert got.status_code == 200
    body = got.json()
    assert (body["state"], body["failed_at"]) == ("ready", None)
    assert body["generated_at"] is not None
    assert body["items"][0] == {
        "id": str(a),
        "text": "Make Basis leave out credits",
        "change_type": "logic_change",
        "why": "w",
        "touches": [{"kind": "line_item", "label": "Basis", "parent": "Comp Model"}],
    }
    assert not await queue.pending(suggest.key(project))
    nowhere = await http.get(f"/api/projects/{uuid.uuid4()}/suggestions", headers=val)
    assert nowhere.status_code == 404


async def test_refresh_queues_once_and_a_viewer_cant(
    api: Api, stored: tuple[uuid.UUID, uuid.UUID, uuid.UUID]
) -> None:
    project, _, _ = stored
    http = await client(api)
    url = f"/api/projects/{project}/suggestions/refresh"
    val, sofia = await sign_in(http, "val"), await sign_in(http, "sofia")
    assert (await http.post(url, headers=val)).status_code == 403
    assert (await http.post(url, headers=sofia)).status_code == 202
    assert (await http.post(url, headers=sofia)).status_code == 409
    got = await http.get(f"/api/projects/{project}/suggestions", headers=val)
    assert got.json()["state"] == "preparing"


async def test_dismiss_and_undo_are_safe_to_repeat_and_project_scoped(
    api: Api, stored: tuple[uuid.UUID, uuid.UUID, uuid.UUID]
) -> None:
    project, a, _ = stored
    http = await client(api)
    val, sofia = await sign_in(http, "val"), await sign_in(http, "sofia")
    url = f"/api/projects/{project}/suggestions/{a}/dismiss"
    listing = f"/api/projects/{project}/suggestions"
    assert (await http.post(url, headers=val)).status_code == 403
    assert (await http.delete(url, headers=val)).status_code == 403
    for _ in range(2):
        assert (await http.post(url, headers=sofia)).status_code == 204
    ids = [i["id"] for i in (await http.get(listing, headers=val)).json()["items"]]
    assert str(a) not in ids
    for _ in range(2):
        assert (await http.delete(url, headers=sofia)).status_code == 204
    ids = [i["id"] for i in (await http.get(listing, headers=val)).json()["items"]]
    assert str(a) in ids
    stray = f"/api/projects/{project}/suggestions/{uuid.uuid4()}/dismiss"
    assert (await http.post(stray, headers=sofia)).status_code == 404
    assert (await http.delete(stray, headers=sofia)).status_code == 404


async def test_a_cr_from_a_suggestion_marks_it_used(
    api: Api, stored: tuple[uuid.UUID, uuid.UUID, uuid.UUID], db: Sessions
) -> None:
    project, a, _ = stored
    http = await client(api)
    sofia = await sign_in(http, "sofia")
    url = f"/api/projects/{project}/crs"
    unknown = {"text": "Rewritten", "from_suggestion": str(uuid.uuid4())}
    assert (await http.post(url, json=unknown, headers=sofia)).status_code == 202
    made = await http.post(
        url, json={"text": "Rewritten", "from_suggestion": str(a)}, headers=sofia
    )
    assert made.status_code == 202
    listing = await http.get(f"/api/projects/{project}/suggestions", headers=sofia)
    assert str(a) not in [i["id"] for i in listing.json()["items"]]
    async with db() as s:
        cr = await crs.get_cr(s, made.json()["id"])
    assert cr is not None
    assert cr.from_suggestion_id == a


async def test_from_suggestion_in_another_project_makes_an_unlinked_cr(
    api: Api, stored: tuple[uuid.UUID, uuid.UUID, uuid.UUID], db: Sessions
) -> None:
    """A suggestion of project B, named as from_suggestion in project A, still makes
    the CR, with no link: a foreign ID is never stored, and B's row stays unused."""
    project, _, _ = stored
    http = await client(api)
    sofia = await sign_in(http, "sofia")
    # Seed a second project with one suggestion
    other_ids = await seed(db, "other2")
    org2, project2, conn2 = other_ids
    async with db() as s:
        await plan.load_batch(
            s,
            org_id=org2,
            project_id=project2,
            connection_id=conn2,
            system=SYSTEM,
            object_=MODEL,
            batch=batch(MODEL, "v1"),
            observed_at=datetime.now(UTC),
        )
        run = await explorations.record_run(
            s,
            org_id=org2,
            cr_id=None,
            project_id=project2,
            agent="LOGIQ",
            version="0.3.0",
            model="everyday",
            started_at=datetime.now(UTC),
            result=RunResult(outcome="ok"),
        )
        cite: dict[str, JsonValue] = {
            "ref": f"{MODEL}:line_item/i3",
            "kind": "line_item",
            "label": "Basis",
            "parent": "Comp Model",
        }
        await suggestions.replace(
            s,
            org_id=org2,
            project_id=project2,
            agent_run_id=run.id,
            snapshot={},
            new=[
                NewSuggestion(
                    text="Project B suggestion",
                    change_type="logic_change",
                    why="w",
                    cites=[cite],
                )
            ],
        )
        (other_sugg,) = await suggestions.listed(s, project2)
        await s.commit()
    # other_sugg.id exists in the DB but belongs to project2, not project
    r = await http.post(
        f"/api/projects/{project}/crs",
        json={"text": "Rewritten", "from_suggestion": str(other_sugg.id)},
        headers=sofia,
    )
    assert r.status_code == 202
    async with db() as s:
        cr = await crs.get_cr(s, r.json()["id"])
        still = await suggestions.listed(s, project2)
    assert cr is not None
    assert cr.from_suggestion_id is None
    assert [x.id for x in still] == [other_sugg.id]


async def test_from_suggestion_replaced_by_a_regeneration_makes_an_unlinked_cr(
    api: Api, stored: tuple[uuid.UUID, uuid.UUID, uuid.UUID], db: Sessions
) -> None:
    """The race: Home showed a suggestion, a run replaced it, then the CR was sent."""
    project, a, _ = stored
    async with db() as s:
        await suggestions.replace(  # inserts nothing: the IDs are never stored
            s,
            org_id=uuid.uuid4(),
            project_id=project,
            agent_run_id=uuid.uuid4(),
            snapshot={},
            new=[],
        )
        await s.commit()
    http = await client(api)
    sofia = await sign_in(http, "sofia")
    with captured() as lines:
        made = await http.post(
            f"/api/projects/{project}/crs",
            json={"text": "From an old suggestion", "from_suggestion": str(a)},
            headers=sofia,
        )
    assert made.status_code == 202
    async with db() as s:
        cr = await crs.get_cr(s, made.json()["id"])
    assert cr is not None
    assert cr.from_suggestion_id is None
    (line,) = [x for x in lines if x["event"] == "cr.received"]
    assert line["attrs"] == {"from_suggestion": "not_found"}


async def test_unauthenticated_get_returns_401(
    api: Api, stored: tuple[uuid.UUID, uuid.UUID, uuid.UUID]
) -> None:
    """Unauthenticated requests are rejected before project membership is checked."""
    project, _, _ = stored
    http = await client(api)
    r = await http.get(f"/api/projects/{project}/suggestions")
    assert r.status_code == 401
