"""The composer's @mentioned people, against Postgres: kept on the
CR, refused when they aren't the project's, tagged, and handed their department's rule
question, which they may answer."""

import uuid

import pytest
from httpx import AsyncClient

from core.api.tests.conftest import Api
from core.api.tests.test_crs import OPTIONS, TEXT, sign_in, start
from core.api.tests.test_routing_api import holders
from core.cr import asking
from core.cr.bundle import load
from core.cr.involved import tagged
from core.db.people_rows import AreaPick
from core.db.repos import areas, crs, questions
from core.db.testing import Sessions, department_named
from core.logging import captured

pytestmark = [pytest.mark.anyio, pytest.mark.integration]
RULE = asking.Draft(
    key="comp.policy.by",
    scope={},
    text="The close date, or the booking date?",
    detector="vague",
    why="It changes the payout.",
    blocking=True,
    options=OPTIONS,
    needs_authority=True,
)


async def person_id(
    http: AsyncClient, project: str, who: dict[str, str], login: str
) -> str:
    listed = await http.get(f"/api/projects/{project}/business-users", headers=who)
    return next(u["person"]["id"] for u in listed.json() if u["login"] == login)


async def test_a_mentioned_person_is_kept_tagged_and_asked_their_rule(
    api: Api, db: Sessions
) -> None:
    http, project = await start(api, db)
    sofia, tomas = await sign_in(http, "sofia"), await sign_in(http, "tomas")
    tomas_id = await person_id(http, project, sofia, "tomas")
    with captured() as logs:
        made = await http.post(
            f"/api/projects/{project}/crs",
            json={"text": TEXT, "auto_route_people": [tomas_id, tomas_id]},
            headers=sofia,
        )
    said = [line["attrs"] for line in logs if line["event"] == "cr.person_mentioned"]
    assert said == [{"asked": 0, "people": 1}]  # counts only
    assert made.status_code == 202
    cr_id = made.json()["id"]
    async with db() as session:
        cr = await crs.get_cr(session, cr_id)
        assert cr is not None
        finance = await department_named(session, cr.org_id, "Finance")
        names = areas.names_hash(
            c.name for c in await areas.candidates(session, cr.project_id)
        )
        pick = AreaPick(
            area="comp.policy",
            names_hash=names,
            verdict="department",
            department_id=finance,
        )
        await areas.put(session, cr.project_id, pick, None)
        asked = await asking.ask(session, cr, [RULE])
        await session.commit()
        (question,) = await questions.list_questions(session, cr_id)
        assert tagged(await load(session, cr)) == [uuid.UUID(tomas_id)]
    assert asked == [question.id]
    assert (question.status, question.routed_to, question.department_id) == (
        "asked",
        [uuid.UUID(tomas_id)],  # Tomas alone, not Finance's other sign-off people
        finance,
    )
    assert (
        question.routing_reason
        == "comp.policy.by goes to tomas, mentioned in the request"  # display name: login
    )
    got = (await http.get(f"/api/crs/{cr_id}", headers=sofia)).json()
    assert [p["id"] for p in got["auto_route_people"]] == [tomas_id]  # once
    answered = await http.post(
        f"/api/questions/{question.id}/answers",
        json={"option_id": "close"},
        headers=tomas,
    )
    assert answered.status_code == 200
    async with db() as session:
        decided = await questions.get_question(session, question.id)
    assert decided is not None
    assert decided.status == "confirmed"  # Tomas's answer decides for Finance
    assert decided.decision_id is not None


async def test_someone_not_the_projects_is_refused_and_the_requester_ignored(
    api: Api, db: Sessions
) -> None:
    http, project = await start(api, db)
    sofia = await sign_in(http, "sofia")
    await sign_in(http, "val")  # signed in, but not one of the project's people
    first = await http.post(
        f"/api/projects/{project}/crs", json={"text": TEXT}, headers=sofia
    )
    found = await holders(db, first.json()["id"], {"sofia", "val"})
    async with db() as session:
        cr = await crs.get_cr(session, first.json()["id"])
        assert cr is not None
        me = str(cr.owner_id)
    (val,) = (str(p) for p in found - {uuid.UUID(me)})
    for bad in ([val], [str(uuid.uuid4())], ["everyone"]):
        sent = await http.post(
            f"/api/projects/{project}/crs",
            json={"text": "Another", "auto_route_people": bad},
            headers=sofia,
        )
        assert sent.status_code == 422
    mine = await http.post(
        f"/api/projects/{project}/crs",
        json={"text": "Mine", "auto_route_people": [me]},
        headers=sofia,
    )
    assert mine.status_code == 202
    got = (await http.get(f"/api/crs/{mine.json()['id']}", headers=sofia)).json()
    assert got["auto_route_people"] == []  # her own mention is ignored


async def test_the_cap_counts_departments_and_people_but_not_the_requester(
    api: Api, db: Sessions
) -> None:
    http, project = await start(api, db)
    sofia = await sign_in(http, "sofia")
    three = [await person_id(http, project, sofia, u) for u in ("lena", "tomas", "rui")]
    finance = (await http.get("/api/departments", headers=sofia)).json()[0]["id"]
    over = await http.post(
        f"/api/projects/{project}/crs",
        json={
            "text": TEXT,
            "auto_route_departments": [finance],
            "auto_route_people": three,
        },
        headers=sofia,
    )
    assert over.status_code == 422
    first = await http.post(
        f"/api/projects/{project}/crs", json={"text": "First"}, headers=sofia
    )
    async with db() as session:
        cr = await crs.get_cr(session, first.json()["id"])
        assert cr is not None
    with_me = [*three, str(cr.owner_id)]
    made = await http.post(
        f"/api/projects/{project}/crs",
        json={"text": "Three and me", "auto_route_people": with_me},
        headers=sofia,
    )
    assert made.status_code == 202
    got = (await http.get(f"/api/crs/{made.json()['id']}", headers=sofia)).json()
    assert sorted(p["id"] for p in got["auto_route_people"]) == sorted(three)
