"""ADR 0012 §8.1, §8.3, §8.6 against Postgres: the last signature closes sign-off through
``sign_contract`` (``approved_for_dev``, the version signed, the final risk, conformance
frozen once), a second ``close_signing`` changes nothing, For you shows each person's
Sign, contract and waiting cards, People says "Signs contract v1", a rule the requester
stated holds the close until its department approves it, and then ``settle`` closes,
and ``loop.reopen`` waits for answers again from business review or from ready to
explore."""

import uuid

import pytest
from httpx import AsyncClient

from core.api.tests.conftest import Api
from core.api.tests.test_approval_flow import _finance, awaiting  # pyright: ignore[reportPrivateUsage]
from core.api.tests.test_crs import sign_in, start
from core.api.tests.test_simulation_api import _cr  # pyright: ignore[reportPrivateUsage]
from core.cr import loop
from core.cr.bundle import LOGIQ
from core.cr.tests.simulation_factory import FINGERPRINT, new_contract, new_simulation
from core.db.cr_rows import NewQuestion
from core.db.repos import contracts, crs, profile, questions, simulations
from core.db.testing import Sessions, department_named, with_signers
from core.logging import captured

pytestmark = [pytest.mark.anyio, pytest.mark.integration]


def _sign(*departments: uuid.UUID, fingerprint: str = FINGERPRINT) -> dict[str, object]:
    return {
        "version": 1,
        "fingerprint": fingerprint,
        "departments": [str(d) for d in departments],
    }


async def test_the_last_signature_closes_sign_off(api: Api, db: Sessions) -> None:
    """Finance's one signature closes it: any one of its sign-off people (ADR 0014 §4)."""
    http, project = await start(api, db)
    org_id, cr_id = await awaiting(db, project)
    finance = await _finance(db, org_id)
    named = {"id": str(finance), "name": "Finance"}
    sofia, lena = await sign_in(http, "sofia"), await sign_in(http, "lena")
    tomas = await sign_in(http, "tomas")
    base = f"/api/crs/{cr_id}"
    url = f"{base}/contract/signatures"
    lena_sign = (await http.get(f"{base}/for-you", headers=lena)).json()["cards"]
    assert lena_sign[0] == {
        "kind": "sign",
        "version": 1,
        "fingerprint": FINGERPRINT,
        "departments": [named],
        "as_person": False,
    }
    cards = (await http.get(f"{base}/for-you", headers=sofia)).json()["cards"]
    waiting = next(c for c in cards if c["kind"] == "waiting")
    assert [
        (
            u["department"],
            u["person"],
            u["version"],
            sorted(p["display_name"] for p in u["people"]),
        )
        for u in waiting["unsigned"]
    ] == [(named, None, 1, ["lena", "rui", "tomas"])]
    tomas_cards = (await http.get(f"{base}/for-you", headers=tomas)).json()["cards"]
    assert tomas_cards[0]["kind"] == "sign"
    cr = (await http.get(base, headers=tomas)).json()
    assert cr["counts"]["needs_you"] == 0  # not until the Sign card is drawn
    people = (await http.get(f"{base}/people", headers=sofia)).json()
    signs = {
        p["department"]["name"]: p["signs_contract"] for p in people if p["department"]
    }
    assert signs["Finance"] == 1
    closed = await http.post(url, json=_sign(finance), headers=lena)
    assert closed.status_code == 200, closed.text
    body = closed.json()
    assert (body["status"], body["waiting_on"]) == ("signed", [])
    assert body["conformance_at"] is not None
    assert (await http.get(base, headers=sofia)).json()["status"] == "approved_for_dev"
    async with db() as session:
        risk = await crs.latest_risk(session, cr_id)
        locked = await crs.get_cr(session, cr_id, for_update=True)
        assert locked is not None
        before = len(await crs.list_events(session, cr_id))
        again = await loop.close_signing(session, locked)  # a second close
        after = len(await crs.list_events(session, cr_id))
        await session.commit()
    assert risk is not None
    assert risk.phase == "final"
    assert (again.status, after) == ("approved_for_dev", before)
    late = await http.post(url, json=_sign(finance), headers=tomas)
    assert late.status_code == 409  # signed: no longer in sign-off
    cards = (await http.get(f"{base}/for-you", headers=sofia)).json()["cards"]
    assert [c["kind"] for c in cards if c["kind"] in {"waiting", "sign"}] == []
    assert next(c for c in cards if c["kind"] == "contract")["status"] == "signed"


async def test_close_signing_waits_outside_sign_off(api: Api, db: Sessions) -> None:
    _, project = await start(api, db)
    _, cr_id = await awaiting(db, project)
    async with db() as session:
        await crs.update_cr(session, cr_id, status="in_business_review")
        cr = await crs.get_cr(session, cr_id, for_update=True)
        assert cr is not None
        assert (await loop.close_signing(session, cr)).status == "in_business_review"
        cr = await crs.update_cr(session, cr_id, status="awaiting_approvals")
        assert (await loop.close_signing(session, cr)).status == "awaiting_approvals"
        assert await crs.list_events(session, cr_id) == []  # nobody signed yet


@pytest.mark.parametrize(
    ("start_at", "moves"),
    [
        ("in_business_review", ["needs_clarification", "awaiting_answers"]),
        ("ready_to_explore", ["awaiting_answers"]),
    ],
)
async def test_reopen_waits_for_answers_again(
    api: Api, db: Sessions, start_at: str, moves: list[str]
) -> None:
    _, project = await start(api, db)
    _, cr_id = await _cr(db, project)
    async with db() as session:
        cr = await crs.update_cr(session, cr_id, status=start_at)
        cr = await loop.reopen(session, cr, actor=LOGIQ, reason="D1 is disputed")
        events = await crs.list_events(session, cr_id)
    assert cr.status == "awaiting_answers"
    assert [(e.to_status, e.reason) for e in events] == [
        (m, "D1 is disputed") for m in moves
    ]


async def _stated_then_signed(
    api: Api, db: Sessions
) -> tuple[AsyncClient, str, str, dict[str, str]]:
    """The requester states Finance's rule (``stated``), the contract is built at that
    fingerprint with Finance its signer, and Finance signs it. Returns the client, the
    CR, the question and Lena's headers (she signs off for Finance)."""
    http, project = await start(api, db)
    org_id, cr_id = await _cr(db, project)
    sofia, lena = await sign_in(http, "sofia"), await sign_in(http, "lena")
    async with db() as session:
        people = {p.login: p.id for p in await profile.list_people(session, org_id)}
        question = await questions.add_question(
            session,
            org_id,
            cr_id,
            NewQuestion(
                seq=1,
                key="rules.credits",
                scope={},
                text="Are credits netted?",
                detector="vague",
                why="It changes the payout.",
                blocking=False,
                options=[{"id": "net", "text": "Net them"}],
                department_id=await department_named(session, org_id, "Finance"),
                routed_to=[people["lena"]],
                routing_reason="Finance decides",
                status="asked",
            ),
        )
        await session.commit()
    answer = f"/api/questions/{question.id}/answers"
    stated = await http.post(answer, json={"option_id": "net"}, headers=sofia)
    assert (stated.status_code, stated.json()["status"]) == (200, "stated")
    fp = (await http.get(f"/api/crs/{cr_id}", headers=sofia)).json()["fingerprint"]
    async with db() as session:
        sim = await simulations.create(
            session, org_id, cr_id, new_simulation(fp, guessed=[])
        )
        new = await with_signers(session, org_id, new_contract(sim.id, fp))
        await contracts.create_version(session, org_id, cr_id, new)
        await crs.update_cr(session, cr_id, status="awaiting_approvals")
        await session.commit()
    url = f"/api/crs/{cr_id}/contract/signatures"
    body = _sign(await _finance(db, org_id), fingerprint=fp)
    with captured() as lines:
        signed = await http.post(url, json=body, headers=lena)
    assert signed.status_code == 200, signed.text
    waiting = [ln["attrs"] for ln in lines if ln["event"] == "contract.waiting"]
    assert waiting == [{"waiting": 1}]  # the stated rule alone holds it
    return http, cr_id, question.id, lena


async def test_a_stated_rule_alone_holds_the_close(api: Api, db: Sessions) -> None:
    http, cr_id, _, lena = await _stated_then_signed(api, db)
    contract = (await http.get(f"/api/crs/{cr_id}/contract", headers=lena)).json()
    assert (contract["status"], contract["signatures"] != []) == ("in_sign_off", True)
    assert [w["label"] for w in contract["waiting_on"]] == ["D1"]
    cr = (await http.get(f"/api/crs/{cr_id}", headers=lena)).json()
    assert cr["status"] == "awaiting_approvals"


async def test_the_departments_approval_closes_after_every_signature(
    api: Api, db: Sessions
) -> None:
    http, cr_id, qid, lena = await _stated_then_signed(api, db)
    approved = await http.post(
        f"/api/questions/{qid}/answers", json={"option_id": "net"}, headers=lena
    )
    assert (approved.status_code, approved.json()["status"]) == (200, "confirmed")
    cr = (await http.get(f"/api/crs/{cr_id}", headers=lena)).json()
    assert (cr["status"], cr["contract_version"]) == ("approved_for_dev", 1)
    contract = (await http.get(f"/api/crs/{cr_id}/contract", headers=lena)).json()
    assert (contract["status"], contract["waiting_on"]) == ("signed", [])
    assert contract["conformance_at"] is not None
