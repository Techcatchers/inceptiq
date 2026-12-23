"""``post_cr_message`` (ADR 0008 §1), against Postgres: the owner's reply while the CR
waits on answers reopens it with LOGIQ's run open; anyone else's is only stored."""

import pytest

from core.api.tests.conftest import Api
from core.api.tests.test_crs import TEXT, plant, sign_in, start
from core.db.testing import Sessions

pytestmark = [pytest.mark.anyio, pytest.mark.integration]


async def test_only_the_owners_reply_reopens(api: Api, db: Sessions) -> None:
    http, project = await start(api, db)
    sofia, lena = await sign_in(http, "sofia"), await sign_in(http, "lena")
    made = await http.post(
        f"/api/projects/{project}/crs", json={"text": TEXT}, headers=sofia
    )
    cr_id = made.json()["id"]
    await plant(db, cr_id, [("comp.policy.by", "Finance")])
    url = f"/api/crs/{cr_id}/messages"
    other = await http.post(url, json={"text": "Close date, I think"}, headers=lena)
    assert other.status_code == 201
    cr = (await http.get(f"/api/crs/{cr_id}", headers=sofia)).json()
    assert cr["status"] == "awaiting_answers"
    mine = await http.post(url, json={"text": "Use the close date"}, headers=sofia)
    assert mine.status_code == 201
    assert mine.json()["text"] == "Use the close date"
    cr = (await http.get(f"/api/crs/{cr_id}", headers=sofia)).json()
    assert (cr["status"], cr["run"]["stage"], cr["run"]["state"]) == (
        "reopened",
        "understand",
        "running",
    )
    again = await http.post(url, json={"text": "And amended"}, headers=sofia)
    assert again.status_code == 201  # reopened: stored, read by the same run
    timeline = (await http.get(f"/api/crs/{cr_id}/timeline", headers=sofia)).json()
    reopened = [e for e in timeline if e.get("to_status") == "reopened"]
    assert len(reopened) == 1
