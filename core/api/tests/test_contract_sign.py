"""ADR 0014 §4 against Postgres, through ``sign_contract``: a department any business
names signs end to end, a tagged person signs themselves and the contract closes, one
press counts for a department and its tagged person, and an assignee signs for the
department (``via: {department: "assignment"}``); a mixed press stores how each
department was signed for, a person-only press none, and a tagged person who left the
project can't sign."""

import uuid
from collections.abc import Sequence

import pytest
from httpx import AsyncClient

from core.api.tests.conftest import Api
from core.api.tests.test_crs import sign_in, start
from core.api.tests.test_simulation_api import _cr  # pyright: ignore[reportPrivateUsage]
from core.cr.tests.simulation_factory import FINGERPRINT, new_contract, new_simulation
from core.db.cr_rows import NewQuestion
from core.db.repos import contracts, crs, departments, profile, questions, simulations
from core.db.testing import Sessions, department_named

pytestmark = [pytest.mark.anyio, pytest.mark.integration]


def _sign(*departments: uuid.UUID) -> dict[str, object]:
    return {
        "version": 1,
        "fingerprint": FINGERPRINT,
        "departments": [str(d) for d in departments],
    }


async def _people(db: Sessions, org_id: uuid.UUID) -> dict[str, uuid.UUID]:
    async with db() as session:
        return {p.login: p.id for p in await profile.list_people(session, org_id)}


async def _signing(
    db: Sessions,
    project: str,
    signers: Sequence[uuid.UUID | str],
    people: Sequence[str] = (),
) -> tuple[uuid.UUID, str]:
    """A CR awaiting approvals with contract v1 in sign-off, its signers frozen: the
    departments given (or named, by a role), and ``people`` by login."""
    org_id, cr_id = await _cr(db, project)
    logins = await _people(db, org_id)
    async with db() as session:
        found = [
            d
            if isinstance(d, uuid.UUID)
            else await department_named(session, org_id, d)
            for d in signers
        ]
        sim = await simulations.create(session, org_id, cr_id, new_simulation())
        new = new_contract(sim.id).model_copy(
            update={
                "signer_departments": [d for d in found if d],
                "signer_people": [logins[p] for p in people],
            }
        )
        await contracts.create_version(session, org_id, cr_id, new)
        await crs.update_cr(session, cr_id, status="awaiting_approvals")
        await session.commit()
    return org_id, cr_id


async def _set_departments(
    http: AsyncClient, project: str, login: str, picks: list[tuple[uuid.UUID, bool]]
) -> None:
    ada = await sign_in(http, "ada")
    url = f"/api/projects/{project}/business-users"
    users = (await http.get(url, headers=ada)).json()
    row = next(u for u in users if u["login"] == login)
    body = {
        "departments": [{"department_id": str(d), "signs_off": s} for d, s in picks]
    }
    patched = await http.patch(f"{url}/{row['id']}", json=body, headers=ada)
    assert patched.status_code == 200, patched.text


async def _signed(db: Sessions, cr_id: str) -> list[dict[str, object]]:
    async with db() as session:
        events = await crs.list_events(session, cr_id)
    return [dict(e.data) for e in events if e.type == "contract_signed"]


async def test_a_custom_named_department_signs_end_to_end(
    api: Api, db: Sessions
) -> None:
    """No role map knows "Compensation": eligibility is ``may_sign``'s alone."""
    http, project = await start(api, db)
    async with db() as session:
        org = await profile.get_org(session)
        assert org is not None
        comp, _ = await departments.create_department(session, org.id, "Compensation")
        await session.commit()
    await _set_departments(http, project, "rui", [(comp.id, True)])
    _, cr_id = await _signing(db, project, [comp.id])
    rui = await sign_in(http, "rui")
    base = f"/api/crs/{cr_id}"
    shown = await http.get(f"{base}/contract", headers=rui)
    assert shown.status_code == 200, shown.text
    named = {"id": str(comp.id), "name": "Compensation"}
    assert shown.json()["can_sign"] == {"departments": [named], "as_person": False}
    assert [s["department"] for s in shown.json()["signers"]] == [named]
    cards = (await http.get(f"{base}/for-you", headers=rui)).json()["cards"]
    assert cards[0]["kind"] == "sign"
    assert cards[0]["departments"] == [named]
    signed = await http.post(
        f"{base}/contract/signatures", json=_sign(comp.id), headers=rui
    )
    assert signed.status_code == 200, signed.text
    assert (signed.json()["status"], signed.json()["waiting_on"]) == ("signed", [])
    assert [s["departments"] for s in signed.json()["signatures"]] == [[str(comp.id)]]
    assert (await http.get(base, headers=rui)).json()["status"] == "approved_for_dev"


async def test_a_tagged_person_signs_after_their_department_and_it_closes(
    api: Api, db: Sessions
) -> None:
    http, project = await start(api, db)
    org_id, cr_id = await _signing(db, project, ["Finance"], people=["tomas"])
    async with db() as session:
        finance = await department_named(session, org_id, "Finance")
    assert finance is not None
    lena, tomas = await sign_in(http, "lena"), await sign_in(http, "tomas")
    url = f"/api/crs/{cr_id}/contract/signatures"
    first = await http.post(url, json=_sign(finance), headers=lena)
    assert first.status_code == 200, first.text
    people = await _people(db, org_id)
    assert first.json()["status"] == "in_sign_off"
    assert [
        (w["department"], w["person"]["id"]) for w in first.json()["waiting_on"]
    ] == [(None, str(people["tomas"]))]
    shown = (await http.get(f"/api/crs/{cr_id}/contract", headers=tomas)).json()
    assert shown["can_sign"] == {"departments": [], "as_person": True}
    cards = (await http.get(f"/api/crs/{cr_id}/for-you", headers=tomas)).json()
    assert (cards["cards"][0]["kind"], cards["cards"][0]["as_person"]) == ("sign", True)
    closed = await http.post(url, json=_sign(), headers=tomas)
    assert closed.status_code == 200, closed.text
    assert (closed.json()["status"], closed.json()["waiting_on"]) == ("signed", [])
    assert [
        (d["departments"], d["as_person"], d["via"]) for d in await _signed(db, cr_id)
    ] == [
        ([str(finance)], False, {str(finance): "sign_off"}),
        ([], True, {}),  # a person-only press
    ]
    cr = (await http.get(f"/api/crs/{cr_id}", headers=tomas)).json()
    assert cr["status"] == "approved_for_dev"


async def test_one_press_counts_for_the_department_and_the_person(
    api: Api, db: Sessions
) -> None:
    http, project = await start(api, db)
    org_id, cr_id = await _signing(db, project, ["Finance"], people=["tomas"])
    async with db() as session:
        finance = await department_named(session, org_id, "Finance")
    assert finance is not None
    tomas = await sign_in(http, "tomas")
    shown = (await http.get(f"/api/crs/{cr_id}/contract", headers=tomas)).json()
    assert shown["can_sign"] == {
        "departments": [{"id": str(finance), "name": "Finance"}],
        "as_person": True,
    }
    url = f"/api/crs/{cr_id}/contract/signatures"
    closed = await http.post(url, json=_sign(finance), headers=tomas)
    assert closed.status_code == 200, closed.text
    assert closed.json()["status"] == "signed"
    assert await _signed(db, cr_id) == [
        _sign(finance) | {"as_person": True, "via": {str(finance): "sign_off"}}
    ]


async def test_an_assignee_signs_for_the_department(api: Api, db: Sessions) -> None:
    """Rui is in Finance without signing off; assigned Finance's question, he signs for
    Finance, stored ``via: "assignment"``."""
    http, project = await start(api, db)
    org_id, cr_id = await _signing(db, project, ["Finance"])
    people = await _people(db, org_id)
    async with db() as session:
        finance = await department_named(session, org_id, "Finance")
        assert finance is not None
        await questions.add_question(
            session,
            org_id,
            cr_id,
            NewQuestion(
                seq=1,
                key="comp.cap",
                scope={},
                text="Is there a cap?",
                detector="vague",
                why="It changes the payout.",
                blocking=False,
                options=[{"id": "yes", "text": "Yes"}],
                department_id=finance,
                routed_to=[people["rui"]],
                routing_reason="Assigned",
                status="asked",
                assignee_id=people["rui"],
            ),
        )
        await session.commit()
    await _set_departments(http, project, "rui", [(finance, False)])
    rui = await sign_in(http, "rui")
    url = f"/api/crs/{cr_id}/contract/signatures"
    closed = await http.post(url, json=_sign(finance), headers=rui)
    assert closed.status_code == 200, closed.text
    assert [(s["via"], s["departments"]) for s in closed.json()["signatures"]] == [
        ({str(finance): "assignment"}, [str(finance)])
    ]
    assert closed.json()["status"] == "signed"


async def _ask(
    db: Sessions, org_id: uuid.UUID, cr_id: str, department: uuid.UUID, login: str
) -> None:
    """One question of ``department`` on the CR, assigned to ``login``."""
    who = (await _people(db, org_id))[login]
    async with db() as session:
        await questions.add_question(
            session,
            org_id,
            cr_id,
            NewQuestion(
                seq=1,
                key="code.author_membership.kai",
                scope={},
                text="Is kai ours?",
                detector="vague",
                why="It decides who owns the file.",
                blocking=False,
                options=[{"id": "yes", "text": "Yes"}],
                department_id=department,
                routed_to=[who],
                routing_reason="Assigned",
                status="asked",
                assignee_id=who,
            ),
        )
        await session.commit()


async def test_a_mixed_press_stores_how_each_department_was_signed(
    api: Api, db: Sessions
) -> None:
    """Rui signs off for Finance and, assigned Engineering's question, signs for it."""
    http, project = await start(api, db)
    org_id, cr_id = await _signing(db, project, ["Finance", "Engineering"])
    async with db() as session:
        finance = await department_named(session, org_id, "Finance")
        engineering = await department_named(session, org_id, "Engineering")
    assert finance is not None
    assert engineering is not None
    await _set_departments(
        http, project, "rui", [(finance, True), (engineering, False)]
    )
    await _ask(db, org_id, cr_id, engineering, "rui")
    rui = await sign_in(http, "rui")
    url = f"/api/crs/{cr_id}/contract/signatures"
    closed = await http.post(url, json=_sign(finance, engineering), headers=rui)
    assert closed.status_code == 200, closed.text
    how = {str(finance): "sign_off", str(engineering): "assignment"}
    assert [s["via"] for s in closed.json()["signatures"]] == [how]
    assert [d["via"] for d in await _signed(db, cr_id)] == [how]
    assert closed.json()["status"] == "signed"


async def test_a_tagged_person_who_left_the_project_cant_sign(
    api: Api, db: Sessions
) -> None:
    http, project = await start(api, db)
    _, cr_id = await _signing(db, project, [], people=["tomas"])
    ada = await sign_in(http, "ada")
    url = f"/api/projects/{project}/business-users"
    users = (await http.get(url, headers=ada)).json()
    tomas_row = next(u for u in users if u["login"] == "tomas")
    gone = await http.delete(f"{url}/{tomas_row['id']}", headers=ada)
    assert gone.status_code == 204, gone.text
    tomas = await sign_in(http, "tomas")
    signs = f"/api/crs/{cr_id}/contract/signatures"
    refused = await http.post(signs, json=_sign(), headers=tomas)
    assert refused.status_code == 409, refused.text  # it closed when he left
    shown = (await http.get(f"/api/crs/{cr_id}/contract", headers=ada)).json()
    assert (shown["status"], shown["waiting_on"]) == ("signed", [])
    assert [(s["person"]["display_name"], s["lapsed"]) for s in shown["signers"]] == [
        ("tomas", True)
    ]


async def test_an_assignee_who_moved_department_cant_sign_for_the_old_one(
    api: Api, db: Sessions
) -> None:
    """Rui was assigned Finance's question, then moved to sign off for Engineering only:
    he signs for Engineering by sign-off, and Finance refuses him."""
    http, project = await start(api, db)
    org_id, cr_id = await _signing(db, project, ["Finance", "Engineering"])
    async with db() as session:
        finance = await department_named(session, org_id, "Finance")
        engineering = await department_named(session, org_id, "Engineering")
    assert finance is not None
    assert engineering is not None
    await _set_departments(http, project, "rui", [(finance, False)])
    await _ask(db, org_id, cr_id, finance, "rui")
    await _set_departments(http, project, "rui", [(engineering, True)])
    rui = await sign_in(http, "rui")
    shown = (await http.get(f"/api/crs/{cr_id}/contract", headers=rui)).json()
    assert shown["can_sign"] == {
        "departments": [{"id": str(engineering), "name": "Engineering"}],
        "as_person": False,
    }
    url = f"/api/crs/{cr_id}/contract/signatures"
    refused = await http.post(url, json=_sign(finance), headers=rui)
    assert refused.status_code == 403, refused.text
    signed = await http.post(url, json=_sign(engineering), headers=rui)
    assert signed.status_code == 200, signed.text
    assert [s["via"] for s in signed.json()["signatures"]] == [
        {str(engineering): "sign_off"}
    ]
