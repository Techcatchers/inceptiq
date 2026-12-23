"""No signing while archived, against Postgres: ``sign_contract`` is
409 "This request is archived", nobody is offered Sign (``can_sign``, the Sign card),
the signatures given stand, and sign-off resumes on Unarchive; a version left with
nothing to wait on (its tagged signer left meanwhile) closes then."""

import pytest

from core.api.tests.conftest import Api
from core.api.tests.test_archive_route import (
    _ids,  # pyright: ignore[reportPrivateUsage]
)
from core.api.tests.test_contract_sign import (
    _sign,  # pyright: ignore[reportPrivateUsage]
    _signed,  # pyright: ignore[reportPrivateUsage]
    _signing,  # pyright: ignore[reportPrivateUsage]
)
from core.api.tests.test_crs import sign_in, start
from core.db.testing import Sessions, department_named

pytestmark = [pytest.mark.anyio, pytest.mark.integration]


async def test_nobody_signs_an_archived_cr_and_sign_off_resumes(
    api: Api, db: Sessions
) -> None:
    http, project = await start(api, db)
    org_id, cr_id = await _signing(db, project, ["Finance"], people=["tomas"])
    async with db() as session:
        finance = await department_named(session, org_id, "Finance")
    assert finance is not None
    sofia, lena = await sign_in(http, "sofia"), await sign_in(http, "lena")
    tomas = await sign_in(http, "tomas")
    base, url = f"/api/crs/{cr_id}", f"/api/crs/{cr_id}/contract/signatures"
    first = await http.post(url, json=_sign(finance), headers=lena)
    assert first.status_code == 200, first.text
    archived = await http.post(f"{base}/archive", headers=sofia)
    assert archived.status_code == 200, archived.text
    assert archived.json()["status"] == "awaiting_approvals"  # not finalized
    shown = (await http.get(f"{base}/contract", headers=tomas)).json()
    assert shown["can_sign"] is None
    cards = (await http.get(f"{base}/for-you", headers=tomas)).json()["cards"]
    assert "sign" not in {c["kind"] for c in cards}
    refused = await http.post(url, json=_sign(), headers=tomas)
    assert refused.status_code == 409
    assert refused.json()["detail"] == "This request is archived"
    assert len(await _signed(db, cr_id)) == 1  # Finance's signature stands
    back = await http.post(f"{base}/unarchive", headers=sofia)
    assert back.status_code == 200, back.text
    assert back.json()["status"] == "awaiting_approvals"  # still waiting on Tomas
    shown = (await http.get(f"{base}/contract", headers=tomas)).json()
    assert shown["can_sign"] == {"departments": [], "as_person": True}
    closed = await http.post(url, json=_sign(), headers=tomas)
    assert closed.status_code == 200, closed.text
    assert (await http.get(base, headers=tomas)).json()["status"] == "approved_for_dev"


async def test_a_version_with_nothing_left_to_wait_on_closes_on_unarchive(
    api: Api, db: Sessions
) -> None:
    http, project = await start(api, db)
    _, cr_id = await _signing(db, project, [], people=["tomas"])
    sofia, ada = await sign_in(http, "sofia"), await sign_in(http, "ada")
    base = f"/api/crs/{cr_id}"
    assert (await http.post(f"{base}/archive", headers=sofia)).status_code == 200
    url = f"/api/projects/{project}/business-users"
    users = (await http.get(url, headers=ada)).json()
    tomas_row = next(u for u in users if u["login"] == "tomas")
    gone = await http.delete(f"{url}/{tomas_row['id']}", headers=ada)
    assert gone.status_code == 204, gone.text
    held = (await http.get(base, headers=sofia)).json()
    assert held["status"] == "awaiting_approvals"  # archived: sign-off doesn't close
    back = await http.post(f"{base}/unarchive", headers=sofia)
    assert back.status_code == 200, back.text
    assert back.json()["status"] == "approved_for_dev"
    assert await _ids(http, project, "completed", sofia) == [cr_id]
