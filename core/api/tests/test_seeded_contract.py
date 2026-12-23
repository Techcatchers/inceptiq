"""The seeded path builds its contract, against Postgres: a CR on a
project with examples (CR-1042's seed) approves the engine's behaviour, gets contract
v1 from PROTOLAB's run at that fingerprint, waits in sign-off, and its signers sign it
to ``approved_for_dev``."""

import pytest

from core.api.tests.conftest import Api
from core.api.tests.test_crs import TEXT, plant, sign_in
from core.api.tests.test_simulate import seeded, simulated
from core.cr.tests.simulation_factory import new_simulation
from core.db.repos import crs, simulations
from core.db.testing import Sessions

pytestmark = [pytest.mark.anyio, pytest.mark.integration]


async def test_a_seeded_cr_reaches_sign_off_and_is_signed(
    api: Api, db: Sessions
) -> None:
    http, project = await seeded(api, db)
    sofia, lena = await sign_in(http, "sofia"), await sign_in(http, "lena")
    made = await http.post(
        f"/api/projects/{project}/crs", json={"text": TEXT}, headers=sofia
    )
    cr_id = made.json()["id"]
    (d1,) = await plant(db, cr_id, [("comp.policy.by", "Finance")])
    answer = {"option_id": "close"}
    await http.post(f"/api/questions/{d1}/answers", json=answer, headers=lena)
    base = f"/api/crs/{cr_id}"
    behaviour = (await http.get(f"{base}/behaviour", headers=sofia)).json()
    assert behaviour["kind"] == "engine"  # the seeded engine path
    pin = {"fingerprint": behaviour["fingerprint"]}
    async with db() as session:
        found = await crs.get_cr(session, cr_id)
        assert found is not None
        empty = new_simulation(behaviour["fingerprint"], outcome="no_logic")
        await simulations.create(session, found.org_id, cr_id, empty)
        await session.commit()
    nothing = await http.post(f"{base}/behaviour/approval", json=pin, headers=sofia)
    assert (nothing.status_code, nothing.json()["detail"]) == (
        409,
        "PROTOLAB has no results to build the contract from",
    )
    sim = await simulated(db, cr_id, behaviour["fingerprint"])
    approved = await http.post(f"{base}/behaviour/approval", json=pin, headers=sofia)
    assert approved.status_code == 200, approved.text
    cr = (await http.get(base, headers=sofia)).json()
    assert (cr["status"], cr["contract_version"]) == ("awaiting_approvals", 1)
    timeline = (await http.get(f"{base}/timeline", headers=sofia)).json()
    assert "contract_built" in {e["type"] for e in timeline}
    shown = (await http.get(f"{base}/contract", headers=lena)).json()
    assert (shown["version"], shown["simulation_id"]) == (1, sim)
    can = shown["can_sign"]
    assert [d["name"] for d in can["departments"]] == ["Finance"]
    sign = {
        "version": 1,
        "fingerprint": behaviour["fingerprint"],
        "departments": [d["id"] for d in can["departments"]],
    }
    signed = await http.post(f"{base}/contract/signatures", json=sign, headers=lena)
    assert signed.status_code == 200, signed.text
    assert signed.json()["waiting_on"] == []
    assert (await http.get(base, headers=sofia)).json()["status"] == "approved_for_dev"
