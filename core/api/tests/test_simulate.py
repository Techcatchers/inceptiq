"""Simulate's routes over the synthetic seed (ADR 0004 §6-§8), against Postgres: the
seed loads twice to the same rows, examples carry readings A-D to the cent, what-ifs
recompute, the owner approves the behaviour pinned to its fingerprint, and /expense is
404 when accessed from a different org (project isolation)."""

import uuid

import pytest
from httpx import AsyncClient

from core.api.auth.tests.support import settings
from core.api.tests.conftest import Api
from core.api.tests.test_crs import TEXT, plant, sign_in, start
from core.cr import approval
from core.cr.tests.simulation_factory import new_simulation
from core.db.repos import business_users, crs, examples, profile, simulations
from core.db.seed import SeedError, load
from core.db.testing import Sessions, grant, match
from synthetic import cr1042

pytestmark = [pytest.mark.anyio, pytest.mark.integration]
APPROVED = {
    "policy_by": "close",
    "amount": "amended",
    "credits": "applied_and_tagged",
    "threshold": "accelerator",
}


async def seeded(api: Api, db: Sessions) -> tuple[AsyncClient, str]:
    http, project = await start(api, db)
    data = cr1042.build()
    async with db() as session:
        assert await load(session, data, "comp") == 7  # pyright: ignore[reportArgumentType]
        assert await load(session, data, "comp") == 7  # pyright: ignore[reportArgumentType]
        with pytest.raises(SeedError, match="no project"):
            await load(session, data, "nowhere")  # pyright: ignore[reportArgumentType]
        seeded = await business_users.list_business_users(session, uuid.UUID(project))
        org = await profile.get_org(session)
        assert org is not None  # the glossary is this project's, never the org's
        assert (await profile.project_settings(session, uuid.UUID(project)))[
            "glossary"
        ] == cr1042.GLOSSARY
        assert "glossary" not in await profile.org_settings(session, org.id)
        await session.commit()
    logins = [u.login for u in seeded]  # the seed's seven once, beside start()'s three
    seed = ["cfo", "cio", "comp", "dev", "finance", "hrlegal", "salesops"]
    assert sorted(logins) == sorted([*seed, "lena", "rui", "tomas"])
    cfo = next(u for u in seeded if u.login == "cfo")
    assert (
        cfo.app_role,
        [(m.department.name, m.signs_off) for m in cfo.departments],
    ) == (
        None,
        [("Finance", True)],
    )
    return http, project


async def simulated(db: Sessions, cr_id: str, fingerprint: str) -> str:
    """PROTOLAB's ``ok`` run at ``fingerprint``, with no guess open, and the CR in
    business review: what a seeded CR's contract is built from."""
    async with db() as session:
        cr = await crs.get_cr(session, cr_id)
        assert cr is not None
        row = await simulations.create(
            session, cr.org_id, cr_id, new_simulation(fingerprint, guessed=[])
        )
        await crs.update_cr(session, cr_id, status="in_business_review")
        await session.commit()
    return row.id


async def test_examples_and_what_ifs(api: Api, db: Sessions) -> None:
    http, project = await seeded(api, db)
    sofia = await sign_in(http, "sofia")
    listed = (await http.get(f"/api/projects/{project}/examples", headers=sofia)).json()
    assert [e["id"] for e in listed] == [
        "DL-4471",
        "DL-4502",
        "DL-4520",
        "BD-100",
        "BD-101",
        "EX-1",
        "EX-2",
    ]
    paid = {r["id"]: r["payout"]["payout_cents"] for e in listed for r in e["readings"]}
    assert paid == {"A": 2_400_000, "B": 1_800_000, "C": 2_000_000, "D": 1_800_000}
    url = f"/api/projects/{project}/simulations"
    at_110 = APPROVED | {"threshold_bp": 11_000}
    runs = [
        {"example_id": "BD-101", "rules": APPROVED},
        {"example_id": "BD-101", "rules": at_110},
    ]
    ran = await http.post(url, json={"runs": runs}, headers=sofia)
    assert ran.status_code == 200, ran.text
    assert [r["payout"]["payout_cents"] for r in ran.json()["results"]] == [
        2_030_000,
        2_020_000,
    ]
    unknown = await http.post(
        url, json={"runs": [{"example_id": "X", "rules": APPROVED}]}, headers=sofia
    )
    assert unknown.status_code == 422
    viewer = await sign_in(http, "val")
    assert (
        await http.post(url, json={"runs": runs}, headers=viewer)
    ).status_code == 200  # the what-if changes nothing, so viewers may run it


async def test_the_owner_approves_the_behaviour(api: Api, db: Sessions) -> None:
    http, project = await seeded(api, db)
    sofia, lena = await sign_in(http, "sofia"), await sign_in(http, "lena")
    made = await http.post(
        f"/api/projects/{project}/crs", json={"text": TEXT}, headers=sofia
    )
    cr_id = made.json()["id"]
    (d1,) = await plant(db, cr_id, [("comp.policy.by", "Finance")])
    for tab in ("behaviour", "expense"):
        assert (
            await http.get(f"/api/crs/{cr_id}/{tab}", headers=sofia)
        ).status_code == 404
    await http.post(
        f"/api/questions/{d1}/answers", json={"option_id": "close"}, headers=lena
    )
    behaviour = (await http.get(f"/api/crs/{cr_id}/behaviour", headers=sofia)).json()
    assert behaviour["example_id"] == "DL-4471"
    assert behaviour["payout"]["payout_cents"] == 2_400_000  # reading A at close
    assert [d["label"] for d in behaviour["decisions"]] == ["D1"]
    card = await http.get(f"/api/crs/{cr_id}/expense", headers=sofia)
    assert card.status_code == 200, card.text
    assert [line["example_id"] for line in card.json()["lines"]] == [
        "DL-4471",
        "DL-4502",
        "DL-4520",
    ]
    totals = ("today_cents", "behaviour_cents", "delta_cents")
    assert [card.json()[k] for k in totals] == [7_200_000, 7_200_000, 0]  # D1 is A
    await _expense_is_finances(http, db, cr_id, sofia, lena)
    approve = f"/api/crs/{cr_id}/behaviour/approval"
    fingerprint = {"fingerprint": behaviour["fingerprint"]}
    assert (await http.post(approve, json=fingerprint, headers=lena)).status_code == 403
    stale = await http.post(approve, json={"fingerprint": "0" * 64}, headers=sofia)
    assert stale.status_code == 409
    early = await http.post(approve, json=fingerprint, headers=sofia)
    assert (early.status_code, early.json()["detail"]) == (
        409,
        "PROTOLAB is still simulating",  # the contract is built from its run
    )
    await simulated(db, cr_id, behaviour["fingerprint"])
    approved = await http.post(approve, json=fingerprint, headers=sofia)
    assert approved.status_code == 200, approved.text
    assert approved.json()["approval"]["by"]["display_name"] == "sofia"
    again = await http.post(approve, json=fingerprint, headers=sofia)
    assert again.json()["approval"]["at"] == approved.json()["approval"]["at"]
    cr = (await http.get(f"/api/crs/{cr_id}", headers=sofia)).json()
    assert cr["behaviour_approval"]["fingerprint"] == behaviour["fingerprint"]
    assert cr["status"] == "awaiting_approvals"  # the seeded path builds its contract
    assert cr["contract_version"] == 1
    cards = (await http.get(f"/api/crs/{cr_id}/for-you", headers=lena)).json()["cards"]
    assert [c["kind"] for c in cards][:1] == ["sign"]  # Lena signs for Finance
    question = next(c for c in cards if "question" in c)
    consequence = question["question"]["options"][0]["consequence"]
    assert consequence is None  # planted options carry no engine figure
    async with db() as session:
        rows = await examples.list_examples(session, uuid.UUID(project))
    assert len(rows) == 7


async def _expense_is_finances(
    http: AsyncClient,
    db: Sessions,
    cr_id: str,
    sofia: dict[str, str],
    lena: dict[str, str],
) -> None:
    """The card is the requester's and the financial-reporting department's:
    before the area matched, Lena (Finance) sees no card; once it
    matched Finance she does, and Val, in Sales Ops, never."""

    async def sees(who: dict[str, str]) -> tuple[bool, int]:
        cr = (await http.get(f"/api/crs/{cr_id}", headers=who)).json()
        got = await http.get(f"/api/crs/{cr_id}/expense", headers=who)
        return cr["sees_expense"], got.status_code

    assert await sees(sofia) == (True, 200)
    assert await sees(lena) == (False, 404)
    async with db() as session:
        cr = await crs.get_cr(session, cr_id)
        assert cr is not None
        await grant(session, cr.org_id, cr.project_id, "val", ["Sales Ops"])
        await match(
            session, cr.org_id, cr.project_id, {"risk.financial_reporting": "Finance"}
        )
        await session.commit()
    assert await sees(lena) == (True, 200)
    assert await sees(await sign_in(http, "val")) == (False, 404)


async def test_expense_is_404_from_a_different_org(api: Api, db: Sessions) -> None:
    """Project isolation (ADR 0008 §2): a user in org B can't access /expense for a CR
    that belongs to org A. CurrentCr checks org_id before the route runs."""
    http, project = await seeded(api, db)
    sofia = await sign_in(http, "sofia")
    made = await http.post(
        f"/api/projects/{project}/crs", json={"text": TEXT}, headers=sofia
    )
    cr_id = made.json()["id"]
    # Build a second client for a fresh org "acme"
    acme_users = {"ada2": {"password": "a2-pw", "role": "admin"}}
    http2 = await api(settings(ui_auth_users_json=acme_users))
    login = await http2.post(
        "/api/auth/login", json={"username": "ada2", "password": "a2-pw"}
    )
    assert login.status_code == 200
    ada2_headers = {"Authorization": f"Bearer {login.json()['token']}"}
    await http2.put(
        "/api/org",
        json={"name": "Acme"},
        headers=ada2_headers,
    )
    # ada2 is in org "acme"; the CR belongs to org "kestrel"
    response = await http2.get(f"/api/crs/{cr_id}/expense", headers=ada2_headers)
    assert response.status_code == 404


async def test_an_other_answer_cant_be_approved(api: Api, db: Sessions) -> None:
    http, project = await seeded(api, db)
    sofia, lena = await sign_in(http, "sofia"), await sign_in(http, "lena")
    made = await http.post(
        f"/api/projects/{project}/crs", json={"text": TEXT}, headers=sofia
    )
    cr_id = made.json()["id"]
    (d1,) = await plant(db, cr_id, [("comp.policy.by", "Finance")])
    words = {"other_text": "The later of booking and close"}
    await http.post(f"/api/questions/{d1}/answers", json=words, headers=lena)
    behaviour = (await http.get(f"/api/crs/{cr_id}/behaviour", headers=sofia)).json()
    assert (behaviour["unpriced"], behaviour["payout"]) == (["D1"], None)
    approve = f"/api/crs/{cr_id}/behaviour/approval"
    refused = await http.post(
        approve, json={"fingerprint": behaviour["fingerprint"]}, headers=sofia
    )
    assert refused.status_code == 409
    assert refused.json()["detail"] == approval.RETIRED  # the seeded path is retired
