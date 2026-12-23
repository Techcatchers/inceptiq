"""QA additions for ADR 0011 §1, §4: a refused refresh asks to reconnect, only admins
change the intake rule, dry-run it or map a reporter, and the source can't send a
non-GET."""

import uuid

import pytest
from iq_jira.source import LiveSource

from core.api.tests.conftest import Api, bearer
from core.db.testing import Sessions
from plugins.jira.tests.fake import FakeJira
from plugins.jira.tests.test_routes import REQ, connected, expire

pytestmark = [pytest.mark.anyio, pytest.mark.integration]


async def test_a_refused_refresh_is_reconnect_needed(
    api: Api, db: Sessions, jira: FakeJira
) -> None:
    http, ada, pid, cid = await connected(api)
    await expire(db, cid)
    jira.refuse_refresh = True
    refused = await http.post(
        f"/api/projects/{pid}/connections/{cid}/refresh", headers=ada
    )
    assert (refused.status_code, refused.json()["type"]) == (409, "reconnect_needed")
    (row,) = (await http.get(f"/api/projects/{pid}/connections", headers=ada)).json()
    assert row["health"] == "needs_reconnect"


async def test_editors_and_viewers_cant_save_the_rule_dry_run_it_or_map_people(
    api: Api, jira: FakeJira
) -> None:
    http, ada, pid, cid = await connected(api)
    url = f"/api/projects/{pid}/connections/{cid}"
    rule = {"resources": [REQ], "intake": {"filter": "labels = intake"}}
    for user in ("eli", "val"):
        who = await bearer(http, user)
        for extra in ({}, {"dry_run": True}):
            sent = {"scope": rule, "enabled": True, **extra}
            assert (await http.put(url, json=sent, headers=who)).status_code == 403
        patched = await http.patch(
            f"/api/people/{uuid.uuid4()}", json={"display_name": "x"}, headers=who
        )
        assert patched.status_code == 403
    (row,) = (await http.get(f"/api/projects/{pid}/connections", headers=ada)).json()
    assert row["scope"]["intake"] is None  # nothing stored


def test_the_live_source_can_only_get() -> None:
    sends = {n for n in dir(LiveSource) if n in {"post", "put", "patch", "delete"}}
    assert sends == set()
