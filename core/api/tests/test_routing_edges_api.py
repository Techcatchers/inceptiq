"""ADR 0010's route edges with ADR 0014's departments and people, against
Postgres: exactly three mentions, a requester who signs off for the department, Ask
after a stated answer, and no reply text in a log."""

import pytest

from core.api.tests.conftest import Api
from core.api.tests.test_crs import sign_in, start
from core.api.tests.test_routing_api import department, new_cr, proposed
from core.db.repos import questions
from core.db.testing import Sessions
from core.logging import captured

pytestmark = [pytest.mark.anyio, pytest.mark.integration]
SECRET = "ZZ-REPLY-MARKER-77"


async def test_exactly_three_mentions_are_accepted_and_hold_their_questions(
    api: Api, db: Sessions
) -> None:
    http, project = await start(api, db)
    sofia = await sign_in(http, "sofia")
    cr_id = await new_cr(http, project, sofia)
    d1 = await proposed(db, cr_id, "comp.policy.by", "Finance")
    finance = await department(http, sofia, "Finance")
    users = (
        await http.get(f"/api/projects/{project}/business-users", headers=sofia)
    ).json()
    ids = {u["login"]: u["person"]["id"] for u in users}
    three = [
        {"department_id": finance},
        {"person_id": ids["tomas"]},
        {"person_id": ids["rui"]},
    ]
    sent = await http.post(
        f"/api/crs/{cr_id}/messages",
        json={"text": "Over to you", "mentions": three},
        headers=sofia,
    )
    assert sent.status_code == 201, sent.text
    got = [
        (
            m["department"] and m["department"]["name"],
            m["person"] and m["person"]["id"],
            m["asked"],
        )
        for m in sent.json()["mentions"]
    ]
    assert got == [
        ("Finance", None, ["D1"]),
        (None, ids["tomas"], []),  # D1 was asked of Finance already
        (None, ids["rui"], []),
    ]
    async with db() as session:
        row = await questions.get_question(session, d1)
    assert row is not None
    assert row.status == "asked"


async def test_a_requester_who_signs_off_answers_it_themselves(
    api: Api, db: Sessions
) -> None:
    http, project = await start(api, db)
    lena = await sign_in(http, "lena")  # signs off for Finance
    made = await http.post(
        f"/api/projects/{project}/crs", json={"text": "Pay 8%"}, headers=lena
    )
    d1 = await proposed(db, made.json()["id"], "comp.policy.by", "Finance")
    finance = await department(http, lena, "Finance")
    sent = await http.post(
        f"/api/questions/{d1}/department",
        json={"department_id": finance},
        headers=lena,
    )
    assert sent.status_code == 422


async def test_ask_after_the_requester_stated_is_409_and_no_log_has_reply_text(
    api: Api, db: Sessions
) -> None:
    http, project = await start(api, db)
    sofia = await sign_in(http, "sofia")
    cr_id = await new_cr(http, project, sofia)
    finance = {"department_id": await department(http, sofia, "Finance")}
    d1 = await proposed(db, cr_id, "comp.policy.by", "Finance")
    with captured() as logs:
        stated = await http.post(
            f"/api/questions/{d1}/answers",
            json={"other_text": SECRET},
            headers=sofia,
        )
        await http.post(
            f"/api/crs/{cr_id}/messages",
            json={"text": SECRET, "mentions": [finance]},
            headers=sofia,
        )
    assert stated.json()["status"] == "stated"
    assert logs
    assert SECRET not in str(logs)
    ask = await http.post(
        f"/api/questions/{d1}/department", json=finance, headers=sofia
    )
    assert ask.status_code == 409
