"""The CR loop's routes (ADR 0004 §5, §7), against Postgres: create, read every tab,
answer, dispute and resolve, and the move to ``ready_to_explore``. LOGIQ's stage is
stood in for by ``plant``, which writes what the stage would."""

import uuid
from collections.abc import Mapping, Sequence

import pytest
from httpx import AsyncClient
from pydantic import JsonValue

from core.api.auth.tests.support import settings
from core.api.cr_create import NOT_CONNECTED
from core.api.tests.conftest import Api
from core.cr.bundle import LOGIQ
from core.cr.loop import move
from core.db.cr_rows import NewQuestion
from core.db.repos import business_users, connections, crs, questions
from core.db.testing import Sessions, connect, department_named

pytestmark = [pytest.mark.anyio, pytest.mark.integration]
USERS = {
    "ada": {"password": "a-pw", "role": "admin"},
    "sofia": {"password": "s-pw", "role": "editor"},
    "lena": {"password": "l-pw", "role": "editor"},
    "tomas": {"password": "t-pw", "role": "editor"},
    "rui": {"password": "r-pw", "role": "editor"},
    "val": {"password": "v-pw", "role": "viewer"},
}
SIGNS_OFF = {"lena": ["Finance"], "tomas": ["Finance"], "rui": ["Finance"]}
"""The project's business users and the departments each signs off for."""
TEXT = "Pay 8% commission on closed deals, net of customer credits, from next quarter."
OPTIONS: list[JsonValue] = [
    {"id": "close", "text": "The close date", "rules": {"policy_by": "close"}},
    {"id": "booking", "text": "The booking date", "rules": {"policy_by": "booking"}},
]


async def sign_in(http: AsyncClient, user: str) -> dict[str, str]:
    response = await http.post(
        "/api/auth/login", json={"username": user, "password": USERS[user]["password"]}
    )
    assert response.status_code == 200
    return {"Authorization": f"Bearer {response.json()['token']}"}


async def grant_roles(
    http: AsyncClient,
    admin: dict[str, str],
    project: str,
    users: Mapping[str, Sequence[str]] = SIGNS_OFF,
) -> None:
    """Each user as the project's business user, signing off for the named
    departments (ADR 0014)."""
    for login, names in users.items():
        picks: list[dict[str, object]] = []
        for name in sorted(names):
            made = await http.post(
                "/api/departments", json={"name": name}, headers=admin
            )
            body = made.json()
            picks.append(
                {
                    "department_id": body.get("id") or body["department_id"],
                    "signs_off": True,
                }
            )
        if picks:
            url = f"/api/projects/{project}/business-users"
            added = await http.post(
                url, json={"login": login, "departments": picks}, headers=admin
            )
            assert added.status_code == 201, added.text


async def start(
    api: Api, db: Sessions, *, connected: bool = True
) -> tuple[AsyncClient, str]:
    """The org, a project with its business users and, unless not ``connected``, a
    connection: a CR needs one."""
    http = await api(settings(ui_auth_users_json=USERS))
    ada = await sign_in(http, "ada")
    org: dict[str, object] = {"slug": "kestrel", "name": "Kestrel"}
    assert (await http.put("/api/org", json=org, headers=ada)).status_code == 200
    made = await http.post("/api/projects", json={"name": "Comp"}, headers=ada)
    project = made.json()["id"]
    await grant_roles(http, ada, project)
    if connected:
        async with db() as session:
            await connect(session, uuid.UUID(project))
            await session.commit()
    return http, project


async def plant(db: Sessions, cr_id: str, keys: list[tuple[str, str]]) -> list[str]:
    """What LOGIQ's stage writes: questions routed to the role's holders, asked, and the
    CR through ``needs_clarification`` to ``awaiting_answers``."""
    async with db() as session:
        cr = await crs.get_cr(session, cr_id)
        assert cr is not None
        people = await business_users.list_members(session, cr.org_id, cr.project_id)
        ids: list[str] = []
        for seq, (key, role) in enumerate(keys, 1):
            department = await department_named(session, cr.org_id, role)
            holders = [p.id for p in people if department in p.signs_off]
            question = await questions.add_question(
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
                    department_id=department,
                    routed_to=holders,
                    routing_reason=f"{key} is {role}'s",
                    status="asked",
                ),
            )
            ids.append(question.id)
        cr = await move(session, cr, "understanding", actor=LOGIQ)
        cr = await move(session, cr, "needs_clarification", actor=LOGIQ)
        await move(session, cr, "awaiting_answers", actor=LOGIQ)
        await session.commit()
    return ids


async def test_create_is_idempotent_and_listed(api: Api, db: Sessions) -> None:
    http, project = await start(api, db)
    sofia = await sign_in(http, "sofia")
    url = f"/api/projects/{project}/crs"
    first = await http.post(
        url, json={"text": TEXT}, headers=sofia | {"Idempotency-Key": "k1"}
    )
    again = await http.post(
        url, json={"text": TEXT}, headers=sofia | {"Idempotency-Key": "k1"}
    )
    assert first.status_code == again.status_code == 202
    assert first.json() == again.json()
    assert first.json()["status"] == "received"
    listed = (await http.get(url, headers=sofia)).json()["rows"]
    assert [c["id"] for c in listed] == [first.json()["id"]]
    assert listed[0]["title"] == TEXT.rstrip(".")
    viewer = await sign_in(http, "val")
    assert (
        await http.post(url, json={"text": TEXT}, headers=viewer)
    ).status_code == 403
    nowhere = f"/api/projects/{uuid.uuid4()}/crs"
    assert (
        await http.post(nowhere, json={"text": TEXT}, headers=sofia)
    ).status_code == 404


async def test_create_needs_a_connection(api: Api, db: Sessions) -> None:
    """No connection, nothing for LOGIQ to read: 409 and no CR.
    Any connection lets it through, one that needs a reconnect too."""
    http, project = await start(api, db, connected=False)
    sofia = await sign_in(http, "sofia")
    url = f"/api/projects/{project}/crs"
    refused = await http.post(url, json={"text": TEXT}, headers=sofia)
    assert refused.status_code == 409
    assert refused.json()["detail"] == NOT_CONNECTED
    assert (await http.get(url, headers=sofia)).json()["rows"] == []
    async with db() as session:
        row = await connect(session, uuid.UUID(project))
        await connections.mark_needs_reconnect(session, row.id, "expired")
        await session.commit()
    keyed = sofia | {"Idempotency-Key": "k-1"}
    made = await http.post(url, json={"text": TEXT}, headers=keyed)
    assert made.status_code == 202
    async with db() as session:  # disconnected since: a replay still finds its CR
        await connections.delete_connection(session, uuid.UUID(project), row.id)
        await session.commit()
    again = await http.post(url, json={"text": TEXT}, headers=keyed)
    assert (again.status_code, again.json()["id"]) == (202, made.json()["id"])
    new = await http.post(url, json={"text": TEXT + " Also EMEA."}, headers=sofia)
    assert new.status_code == 409
    assert [c["id"] for c in (await http.get(url, headers=sofia)).json()["rows"]] == [
        made.json()["id"]
    ]


async def _inbox_by_project(
    http: AsyncClient, who: Mapping[str, str], first: str
) -> None:
    """The bell's: one project's questions only."""
    inbox = (await http.get("/api/inbox", headers=who)).json()
    assert inbox[0]["question"]["id"] == first
    project_id = inbox[0]["project_id"]
    mine = await http.get(f"/api/inbox?project_id={project_id}", headers=who)
    assert [i["question"]["id"] for i in mine.json()] == [
        i["question"]["id"] for i in inbox
    ]
    other = await http.get(f"/api/inbox?project_id={uuid.uuid4()}", headers=who)
    assert other.json() == []


async def test_answers_confirm_dispute_resolve_and_move_on(
    api: Api, db: Sessions
) -> None:
    http, project = await start(api, db)
    sofia, lena = await sign_in(http, "sofia"), await sign_in(http, "lena")
    tomas, rui = await sign_in(http, "tomas"), await sign_in(http, "rui")
    cr_id = (
        await http.post(
            f"/api/projects/{project}/crs", json={"text": TEXT}, headers=sofia
        )
    ).json()["id"]
    d1, d2 = await plant(
        db,
        cr_id,
        [("comp.policy.by", "Finance"), ("finance.credits.net", "Finance")],
    )

    for_lena = (await http.get(f"/api/crs/{cr_id}/for-you", headers=lena)).json()
    assert for_lena["acting_as"] == "Finance"
    # Lena signs off for Finance, so she holds both its questions
    assert [c["kind"] for c in for_lena["cards"]] == ["question", "question"]
    await _inbox_by_project(http, lena, d1)
    owner_view = (await http.get(f"/api/crs/{cr_id}/for-you", headers=sofia)).json()
    assert owner_view["cards"][0]["kind"] == "waiting"
    assert owner_view["cards"][0]["answered"] == 0

    url = f"/api/questions/{d1}/answers"
    ada = await sign_in(http, "ada")  # in no department, so not routed
    assert (
        await http.post(url, json={"option_id": "close"}, headers=ada)
    ).status_code == 403
    assert (await http.post(url, json={}, headers=lena)).status_code == 422
    assert (
        await http.post(url, json={"option_id": "nope"}, headers=lena)
    ).status_code == 422
    answered = await http.post(url, json={"option_id": "close"}, headers=lena)
    assert answered.status_code == 200, answered.text
    body = answered.json()
    assert (body["status"], body["decision"]["value"]) == (
        "confirmed",
        "The close date",
    )
    assert body["my_answer"]["option_id"] == "close"

    d2_url = f"/api/questions/{d2}/answers"
    await http.post(d2_url, json={"option_id": "close"}, headers=tomas)
    disputed = await http.post(d2_url, json={"option_id": "booking"}, headers=rui)
    assert disputed.json()["status"] == "disputed"
    assert len(disputed.json()["answers"]) == 2
    resolve = f"/api/questions/{d2}/resolution"
    assert (
        await http.post(resolve, json={"option_id": "close"}, headers=lena)
    ).status_code == 403
    settled = await http.post(resolve, json={"option_id": "booking"}, headers=sofia)
    assert settled.json()["status"] == "confirmed"

    cr = (await http.get(f"/api/crs/{cr_id}", headers=sofia)).json()
    assert cr["status"] == "ready_to_explore"
    assert (cr["counts"]["questions"], cr["counts"]["answered"]) == (2, 2)
    assert cr["card_version"] >= 2
    assert cr["unavailable"]["impact"] == "not_explored"
    assert cr["run"]["stage"] == "understand"
    impact = (await http.get(f"/api/crs/{cr_id}/impact", headers=sofia)).json()
    assert (impact["state"], impact["reading"]) == ("not_started", "not_run")
    timeline = (await http.get(f"/api/crs/{cr_id}/timeline", headers=sofia)).json()
    moves = [
        e["to_status"] for e in reversed(timeline) if e["type"] == "status_changed"
    ]
    assert moves[-3:] == ["ready_to_explore", "awaiting_answers", "ready_to_explore"]
    reopened = next(e for e in timeline if e["to_status"] == "awaiting_answers")
    assert reopened["reason"] == "D2 is disputed"
    ready = next(e for e in timeline if e["to_status"] == "ready_to_explore")
    assert ready["reason"] is None  # the explore stage is queued now (ADR 0007 §2)
    assert ready["actor"]["kind"] == "person"  # the answer that settled it
    conversation = (
        await http.get(f"/api/crs/{cr_id}/conversation", headers=sofia)
    ).json()
    assert conversation[0]["text"] == TEXT
    assert any(entry["answers"] for entry in conversation)


async def test_a_changed_answer_supersedes_and_changes_the_fingerprint(
    api: Api, db: Sessions
) -> None:
    http, project = await start(api, db)
    sofia, lena = await sign_in(http, "sofia"), await sign_in(http, "lena")
    made = await http.post(
        f"/api/projects/{project}/crs", json={"text": TEXT}, headers=sofia
    )
    cr_id = made.json()["id"]
    (d1,) = await plant(db, cr_id, [("comp.policy.by", "Finance")])
    url = f"/api/questions/{d1}/answers"
    first = (await http.post(url, json={"option_id": "close"}, headers=lena)).json()
    before = (await http.get(f"/api/crs/{cr_id}", headers=sofia)).json()
    second = (await http.post(url, json={"option_id": "booking"}, headers=lena)).json()
    after = (await http.get(f"/api/crs/{cr_id}", headers=sofia)).json()
    assert first["decision"]["id"] != second["decision"]["id"]
    assert before["fingerprint"] != after["fingerprint"]
    assert after["card_version"] == before["card_version"] + 1
    assert second["my_answer"]["card_version"] == before["card_version"]


async def test_reminders_reroutes_messages_and_bad_ids(api: Api, db: Sessions) -> None:
    http, project = await start(api, db)
    sofia, lena = await sign_in(http, "sofia"), await sign_in(http, "lena")
    made = await http.post(
        f"/api/projects/{project}/crs", json={"text": TEXT}, headers=sofia
    )
    cr_id = made.json()["id"]
    (d1,) = await plant(db, cr_id, [("comp.policy.by", "Finance")])
    remind = f"/api/questions/{d1}/reminders"
    assert (await http.post(remind, headers=sofia)).status_code == 204
    reroute = f"/api/questions/{d1}/reroute-suggestions"
    assert (
        await http.post(reroute, json={"text": "Ask Finance"}, headers=lena)
    ).status_code == 204
    said = await http.post(  # not the owner's: stored and shown, nothing re-reads
        f"/api/crs/{cr_id}/messages", json={"text": "Also Q3"}, headers=lena
    )
    assert said.status_code == 201
    assert said.json()["text"] == "Also Q3"
    kinds = [
        e["type"]
        for e in (await http.get(f"/api/crs/{cr_id}/timeline", headers=sofia)).json()
    ]
    assert kinds[:3] == ["message", "reroute_suggested", "reminded"]
    await http.post(
        f"/api/questions/{d1}/answers", json={"option_id": "close"}, headers=lena
    )
    assert (await http.post(remind, headers=sofia)).status_code == 409
    assert (await http.get("/api/crs/1042", headers=sofia)).status_code == 422
    assert (await http.get("/api/crs/CR-9999", headers=sofia)).status_code == 404
    assert (
        await http.post("/api/questions/Q-9999-01/reminders", headers=sofia)
    ).status_code == 404
    assert (await http.get(f"/api/crs/{cr_id}/risk", headers=sofia)).status_code in {
        200,
        404,
    }
    people = (await http.get(f"/api/crs/{cr_id}/people", headers=sofia)).json()
    assert people[0]["raci"] == "accountable"


async def test_replays_reroutes_and_who_may_note(api: Api, db: Sessions) -> None:
    http, project = await start(api, db)
    sofia, lena = await sign_in(http, "sofia"), await sign_in(http, "lena")
    url = f"/api/projects/{project}/crs"
    key = sofia | {"Idempotency-Key": "k-2"}
    made = await http.post(url, json={"text": TEXT}, headers=key)
    other = await http.post(url, json={"text": "Something else"}, headers=key)
    assert other.status_code == 422
    cr_id = made.json()["id"]
    (d1,) = await plant(db, cr_id, [("comp.policy.by", "Finance")])
    reroute = f"/api/crs/{cr_id}/reroute"
    assert (await http.post(reroute, headers=lena)).status_code == 403
    rerouted = await http.post(reroute, headers=sofia)
    assert (rerouted.status_code, rerouted.json()["id"]) == (200, cr_id)
    not_mine = f"/api/questions/{d1}/reroute-suggestions"
    assert (
        await http.post(not_mine, json={"text": "x"}, headers=sofia)
    ).status_code == 403
    remind = f"/api/questions/{d1}/reminders"
    assert (await http.post(remind, headers=lena)).status_code == 403
