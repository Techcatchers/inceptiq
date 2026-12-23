"""ADR 0012 §8.3, §9 and ADR 0014 §4 against Postgres: signing a contract (409 for a
version or fingerprint that isn't current or a request not awaiting approvals; 403 for
someone who isn't a business user of the contract's project, a department that isn't
theirs or has signed, or nothing to sign; one ``contract_signed`` event by
``person:<id>``), and Run checks (409 until the contract is signed and the CR approved
for development, then conformance from stored data)."""

import uuid
from collections.abc import Sequence

import pytest

from core.api.tests.conftest import Api
from core.api.tests.test_crs import sign_in, start
from core.api.tests.test_simulation_api import _cr  # pyright: ignore[reportPrivateUsage]
from core.cr.tests.simulation_factory import FINGERPRINT, new_contract, new_simulation
from core.db.repos import contracts, crs, profile, simulations
from core.db.testing import Sessions, department_named, with_signers

pytestmark = [pytest.mark.anyio, pytest.mark.integration]


def _sign(
    *departments: uuid.UUID, version: int = 1, fingerprint: str = FINGERPRINT
) -> dict[str, object]:
    return {
        "version": version,
        "fingerprint": fingerprint,
        "departments": [str(d) for d in departments],
    }


async def _contract(
    db: Sessions, org_id: uuid.UUID, cr_id: str, people: Sequence[str] = ()
) -> uuid.UUID:
    """Contract v1 with Finance and ``people`` its frozen signers; returns Finance."""
    async with db() as session:
        sim = await simulations.create(session, org_id, cr_id, new_simulation())
        logins = {p.login: p.id for p in await profile.list_people(session, org_id)}
        new = await with_signers(
            session, org_id, new_contract(sim.id), people=[logins[p] for p in people]
        )
        await contracts.create_version(session, org_id, cr_id, new)
        await session.commit()
    return new.signer_departments[0]


async def test_signing_and_its_refusals(api: Api, db: Sessions) -> None:
    http, project = await start(api, db)
    org_id, cr_id = await _cr(db, project)
    sofia, lena = await sign_in(http, "sofia"), await sign_in(http, "lena")
    tomas = await sign_in(http, "tomas")
    url = f"/api/crs/{cr_id}/contract/signatures"
    async with db() as session:
        engineering = await department_named(session, org_id, "Engineering")
        await session.commit()
    assert engineering is not None
    assert (await http.post(url, json=_sign(), headers=lena)).status_code == 404
    finance = await _contract(db, org_id, cr_id, people=["rui"])
    early = await http.post(url, json=_sign(finance), headers=lena)
    assert early.status_code == 409  # in business review, not awaiting approvals
    async with db() as session:
        await crs.update_cr(session, cr_id, status="awaiting_approvals")
        await session.commit()
    refusals = [
        (sofia, _sign(finance), 403),  # not a business user of the project
        (lena, _sign(engineering), 403),  # not her department
        (lena, _sign(finance, engineering), 403),  # one listed isn't hers
        (lena, _sign(), 403),  # nothing to sign: she isn't tagged
        (lena, _sign(finance, version=2), 409),
        (lena, _sign(finance, fingerprint="1" * 64), 409),
    ]
    for who, body, status in refusals:
        got = await http.post(url, json=body, headers=who)
        assert got.status_code == status, (body, got.text)
    old = {"version": 1, "fingerprint": FINGERPRINT, "role": "comp-owner"}
    assert (await http.post(url, json=old, headers=lena)).status_code == 422
    before = await http.get(f"/api/crs/{cr_id}/contract", headers=lena)
    assert before.json()["can_sign"] == {
        "departments": [{"id": str(finance), "name": "Finance"}],
        "as_person": False,
    }
    signed = await http.post(url, json=_sign(finance), headers=lena)
    assert signed.status_code == 200, signed.text
    body = signed.json()
    async with db() as session:
        people = {p.login: p.id for p in await profile.list_people(session, org_id)}
    assert [
        (s["person_id"], s["departments"], s["as_person"], s["via"])
        for s in body["signatures"]
    ] == [(str(people["lena"]), [str(finance)], False, {str(finance): "sign_off"})]
    assert body["can_sign"] is None
    assert [(w["department"], w["person"]["id"]) for w in body["waiting_on"]] == [
        (None, str(people["rui"]))
    ]  # Finance signed once; Rui was tagged
    again = await http.post(url, json=_sign(finance), headers=tomas)
    assert again.status_code == 403  # Finance has signed
    async with db() as session:
        events = await crs.list_events(session, cr_id)
        await crs.update_cr(session, cr_id, fingerprint="2" * 64)  # a decision moved
        await session.commit()
    marks = [(e.actor, e.data) for e in events if e.type == "contract_signed"]
    assert marks == [
        (
            f"person:{people['lena']}",
            _sign(finance) | {"as_person": False, "via": {str(finance): "sign_off"}},
        )
    ]
    rui = await sign_in(http, "rui")
    stale = await http.post(url, json=_sign(), headers=rui)
    assert stale.status_code == 409


async def test_a_signer_of_another_project_cant_sign(api: Api, db: Sessions) -> None:
    """Lena signs off for Finance in the first project only (ADR 0014 §4)."""
    http, _ = await start(api, db)
    ada, lena = await sign_in(http, "ada"), await sign_in(http, "lena")
    other = await http.post("/api/projects", json={"name": "Other"}, headers=ada)
    org_id, cr_id = await _cr(db, other.json()["id"])
    finance = await _contract(db, org_id, cr_id)
    async with db() as session:
        await crs.update_cr(session, cr_id, status="awaiting_approvals")
        await session.commit()
    url = f"/api/crs/{cr_id}/contract/signatures"
    refused = await http.post(url, json=_sign(finance), headers=lena)
    assert refused.status_code == 403, refused.text
    shown = (await http.get(f"/api/crs/{cr_id}/contract", headers=lena)).json()
    assert shown["can_sign"] is None


async def test_run_checks_waits_for_the_signed_contract(api: Api, db: Sessions) -> None:
    http, project = await start(api, db)
    org_id, cr_id = await _cr(db, project)
    sofia = await sign_in(http, "sofia")
    url = f"/api/crs/{cr_id}/contract/conformance"
    assert (await http.post(url, headers=sofia)).status_code == 404
    await _contract(db, org_id, cr_id)
    early = await http.post(url, headers=sofia)
    assert early.status_code == 409
    async with db() as session:
        await contracts.mark_signed(session, cr_id, 1)
        await crs.update_cr(session, cr_id, status="approved_for_dev")
        await session.commit()
    checked = await http.post(url, headers=sofia)
    assert checked.status_code == 200, checked.text
    body = checked.json()
    assert body["conformance_at"] is not None
    assert {(c["scenario"], c["status"]) for c in body["conformance"]["cells"]} >= {
        ("S1", "fail"),
        ("S3", "not_run"),
    }
    assert body["systems"][0]["conformance"] == {"pass": 0, "fail": 2, "not_run": 1}
    timeline = await http.get(f"/api/crs/{cr_id}/timeline", headers=sofia)
    assert "conformance_run" in [e["type"] for e in timeline.json()]


async def test_the_pinned_simulation_reads_by_id(api: Api, db: Sessions) -> None:
    http, project = await start(api, db)
    org_id, cr_id = await _cr(db, project)
    _, other_cr = await _cr(db, project)
    sofia = await sign_in(http, "sofia")
    async with db() as session:
        pinned = await simulations.create(session, org_id, cr_id, new_simulation())
        await simulations.create(session, org_id, cr_id, new_simulation())  # newer
        theirs = await simulations.create(session, org_id, other_cr, new_simulation())
        await session.commit()
    base = f"/api/crs/{cr_id}/simulation"
    newest = await http.get(base, headers=sofia)
    assert newest.json()["id"] != pinned.id
    got = await http.get(base, params={"simulation_id": pinned.id}, headers=sofia)
    assert (got.status_code, got.json()["id"]) == (200, pinned.id)
    foreign = await http.get(base, params={"simulation_id": theirs.id}, headers=sofia)
    assert foreign.status_code == 404
