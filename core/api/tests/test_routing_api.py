"""Requester-first routing's routes (ADR 0010 §5, ADR 0014 §5, §6), against Postgres:
the departments picked at creation, ``ask_department``, the requester's stated answer,
and a reply's @mentions."""

import uuid

import pytest
from httpx import AsyncClient

from core.api.tests.conftest import Api
from core.api.tests.test_crs import OPTIONS, TEXT, sign_in, start
from core.db.cr_rows import NewQuestion
from core.db.repos import crs, profile, questions
from core.db.testing import Sessions, department_named

pytestmark = [pytest.mark.anyio, pytest.mark.integration]


async def proposed(db: Sessions, cr_id: str, key: str, role: str) -> str:
    """What LOGIQ's stage writes on a default CR: a rule question proposed to the
    requester."""
    async with db() as session:
        cr = await crs.get_cr(session, cr_id)
        assert cr is not None
        seq = len(await questions.list_questions(session, cr_id)) + 1
        row = await questions.add_question(
            session,
            cr.org_id,
            cr_id,
            NewQuestion(
                seq=seq,
                key=key,
                scope={},
                text=f"Question on {key}?",
                detector="vague",
                why="It changes the payout.",
                blocking=True,
                options=OPTIONS,
                department_id=await department_named(session, cr.org_id, role),
                routed_to=[cr.owner_id],
                routing_reason=f"{key} is {role}'s: proposed to the requester",
                status="proposed",
            ),
        )
        await session.commit()
        return row.id


async def holders(db: Sessions, cr_id: str, logins: set[str]) -> set[uuid.UUID]:
    async with db() as session:
        cr = await crs.get_cr(session, cr_id)
        assert cr is not None
        people = await profile.list_people(session, cr.org_id)
    return {p.id for p in people if p.login in logins}


async def department(http: AsyncClient, who: dict[str, str], name: str) -> str:
    """A department's ID, as the pickers read it."""
    listed = (await http.get("/api/departments", headers=who)).json()
    return next(d["id"] for d in listed if d["name"] == name)


async def new_cr(http: AsyncClient, project: str, who: dict[str, str]) -> str:
    finance = await department(http, who, "Finance")
    made = await http.post(
        f"/api/projects/{project}/crs",
        json={"text": TEXT, "auto_route_departments": [finance, finance]},
        headers=who,
    )
    assert made.status_code == 202
    return made.json()["id"]


async def test_the_departments_picked_are_kept_and_checked(
    api: Api, db: Sessions
) -> None:
    http, project = await start(api, db)
    sofia = await sign_in(http, "sofia")
    cr_id = await new_cr(http, project, sofia)
    cr = (await http.get(f"/api/crs/{cr_id}", headers=sofia)).json()
    finance = await department(http, sofia, "Finance")
    assert (cr["auto_route_departments"], cr["unapproved"]) == (
        [{"id": finance, "name": "Finance"}],  # once
        [],
    )
    for bad in (["everyone"], [str(uuid.uuid4())]):
        sent = await http.post(
            f"/api/projects/{project}/crs",
            json={"text": "Another", "auto_route_departments": bad},
            headers=sofia,
        )
        assert sent.status_code == 422


async def test_ask_a_department_then_the_requester_states_and_it_is_refused(
    api: Api, db: Sessions
) -> None:
    http, project = await start(api, db)
    sofia, lena = await sign_in(http, "sofia"), await sign_in(http, "lena")
    cr_id = await new_cr(http, project, sofia)
    finance: dict[str, object] = {
        "department_id": await department(http, sofia, "Finance")
    }
    d1 = await proposed(db, cr_id, "comp.policy.by", "Finance")
    d2 = await proposed(db, cr_id, "crm.deal.amount", "Sales Ops")
    url = f"/api/questions/{d1}/department"
    assert (await http.post(url, json=finance, headers=lena)).status_code == 403
    sales: dict[str, object] = {
        "department_id": await department(http, sofia, "Sales Ops")
    }
    bad: list[dict[str, object]] = [
        {},
        finance | {"person_id": str(uuid.uuid4())},
        {"department_id": str(uuid.uuid4())},
        sales,  # the org's, but nobody in this project is in it
    ]
    for body in bad:
        sent = await http.post(url, json=body, headers=sofia)
        assert sent.status_code == 422, body
    asked = await http.post(url, json=finance, headers=sofia)
    assert asked.status_code == 200
    out = asked.json()
    assert (out["status"], out["department"]["name"]) == ("asked", "Finance")
    finance_people = await holders(db, cr_id, {"lena", "tomas", "rui"})
    assert {uuid.UUID(p["id"]) for p in out["routed_to"]} == finance_people
    timeline = (await http.get(f"/api/crs/{cr_id}/timeline", headers=sofia)).json()
    assert (timeline[0]["type"], timeline[0]["department"]["name"]) == (
        "department_asked",
        "Finance",
    )
    mine = await http.post(
        f"/api/questions/{d2}/answers", json={"option_id": "close"}, headers=sofia
    )
    assert mine.status_code == 200
    assert (mine.json()["status"], mine.json()["decision"]["awaiting"]["name"]) == (
        "stated",
        "Sales Ops",
    )
    cr = (await http.get(f"/api/crs/{cr_id}", headers=sofia)).json()
    assert [(u["label"], u["department"]["name"]) for u in cr["unapproved"]] == [
        ("D2", "Sales Ops")
    ]
    await http.post(
        f"/api/questions/{d1}/answers", json={"option_id": "close"}, headers=lena
    )
    again = await http.post(url, json=finance, headers=sofia)
    assert again.status_code == 409  # Finance decided it


async def test_only_the_owners_reply_mentions_and_the_text_is_never_scanned(
    api: Api, db: Sessions
) -> None:
    http, project = await start(api, db)
    sofia, lena = await sign_in(http, "sofia"), await sign_in(http, "lena")
    cr_id = await new_cr(http, project, sofia)
    finance = await department(http, sofia, "Finance")
    d1 = await proposed(db, cr_id, "finance.credits.reduce_basis", "Finance")
    url = f"/api/crs/{cr_id}/messages"
    body = {"text": "Over to Finance", "mentions": [{"department_id": finance}]}
    assert (await http.post(url, json=body, headers=lena)).status_code == 403
    four: list[dict[str, str]] = [{"person_id": str(uuid.uuid4())} for _ in range(4)]
    twice = [{"department_id": finance}, {"department_id": finance}]
    unknown = [{"department_id": str(uuid.uuid4())}]
    nothing: list[dict[str, str]] = [{}]
    for bad in (four, twice, nothing, unknown):
        sent = await http.post(url, json={"text": "x", "mentions": bad}, headers=sofia)
        assert sent.status_code == 422, bad
    typed = await http.post(url, json={"text": "@Finance please"}, headers=sofia)
    assert typed.json()["mentions"] == []
    sent = await http.post(url, json=body, headers=sofia)
    assert sent.status_code == 201
    assert sent.json()["mentions"] == [
        {
            "department": {"id": finance, "name": "Finance"},
            "person": None,
            "roles": [],
            "asked": ["D1"],
        }
    ]
    async with db() as session:
        row = await questions.get_question(session, d1)
    assert row is not None
    assert row.status == "asked"
    assert set(row.routed_to) == await holders(db, cr_id, {"lena", "tomas", "rui"})
