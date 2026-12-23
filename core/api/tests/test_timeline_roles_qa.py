"""QA for the Timeline's steps and call popup, per role, against Postgres:
admin, editor, viewer and a business user who is a viewer and signs off.
Only an admin gets models, calls and spend; the popup is 200 for an admin, 403 for
anyone else, 404 for another CR's call, a project's call with no CR, or an id that
isn't one. No query parameter turns a figure on, and no stored secret leaks."""

import uuid
from datetime import UTC, datetime, timedelta

import pytest
from httpx import AsyncClient
from pydantic import JsonValue, SecretStr

from core.api.auth.tests.support import settings
from core.api.tests.conftest import Api
from core.api.tests.test_crs import TEXT, USERS, grant_roles
from core.api.tests.test_timeline_steps import spend
from core.db.cr_rows import RunResult
from core.db.repos import connections, crs, explorations
from core.db.rows import NewTokens
from core.db.testing import Sessions, connect

pytestmark = [pytest.mark.anyio, pytest.mark.integration]
ROLES = USERS | {"bea": {"password": "b-pw", "role": "viewer"}}
"""``bea``: a viewer who signs off for Finance (a business user)."""
SECRET = "SECRET-TOKEN-CANARY-9f2c"
SPEND_KEYS = (
    "cost_microusd",
    "total_microusd",
    "microusd",
    "tokens_in",
    "calls_detail",
)


async def _sign_in(http: AsyncClient, user: str) -> dict[str, str]:
    body = {"username": user, "password": ROLES[user]["password"]}
    response = await http.post("/api/auth/login", json=body)
    assert response.status_code == 200
    return {"Authorization": f"Bearer {response.json()['token']}"}


async def _world(api: Api, db: Sessions) -> tuple[AsyncClient, str, str]:
    http = await api(settings(ui_auth_users_json=ROLES))
    ada = await _sign_in(http, "ada")
    org = {"slug": "kestrel", "name": "Kestrel"}
    assert (await http.put("/api/org", json=org, headers=ada)).status_code == 200
    project = (await http.post("/api/projects", json={"name": "C"}, headers=ada)).json()
    await grant_roles(
        http, ada, project["id"], {"lena": ["Finance"], "bea": ["Finance"]}
    )
    async with db() as session:
        made = await connect(session, uuid.UUID(project["id"]))
        tokens = NewTokens(
            access_token=SecretStr(SECRET),
            expires_at=datetime.now(UTC) + timedelta(hours=1),
            refresh_token=SecretStr(SECRET + "-refresh"),
            refresh_expires_at=None,
        )
        await connections.store_tokens(session, made.id, tokens)
        await session.commit()
    sofia = await _sign_in(http, "sofia")
    made = await http.post(
        f"/api/projects/{project['id']}/crs", json={"text": TEXT}, headers=sofia
    )
    assert made.status_code == 202, made.text
    return http, project["id"], made.json()["id"]


def _no_spend(value: JsonValue) -> None:
    """No figure of spend anywhere in a non-admin's response."""
    if isinstance(value, dict):
        for key, inner in value.items():
            if key in {*SPEND_KEYS, "models", "note"}:
                assert inner is None, (key, inner)
            _no_spend(inner)
    elif isinstance(value, list):
        for inner in value:
            _no_spend(inner)


async def test_every_role_reads_steps_and_only_an_admin_gets_spend(
    api: Api, db: Sessions
) -> None:
    http, _, cr_id = await _world(api, db)
    ids = await spend(db, cr_id)
    url = f"/api/crs/{cr_id}/timeline/steps"
    heads = {u: await _sign_in(http, u) for u in ("ada", "sofia", "val", "bea")}
    admin = (await http.get(url, headers=heads["ada"])).json()
    assert admin["totals"]["microusd"] > 0
    for user in ("sofia", "val", "bea"):
        for query in ("", "?admin=true", "?role=admin", "?include=models,calls"):
            got = await http.get(url + query, headers=heads[user])
            assert got.status_code == 200, (user, query)
            body = got.json()
            _no_spend(body)
            assert [s["label"] for s in body["steps"]] == [
                s["label"] for s in admin["steps"]
            ]
            # a step's ``id`` is its first call's: opaque, and the popup 403s
    # the admin sees the call IDs; no one else sees them anywhere on the CR
    assert str(ids[0]) in (await http.get(url, headers=heads["ada"])).text
    for user in ("sofia", "val", "bea"):
        for path in ("", "/timeline", "/impact", "/simulation"):
            seen = await http.get(f"/api/crs/{cr_id}{path}", headers=heads[user])
            assert str(ids[0]) not in seen.text, (user, path)
    # the old costs route is gone, for everyone
    old = await http.get(f"/api/crs/{cr_id}/timeline/costs", headers=heads["ada"])
    assert old.status_code in (404, 405)


async def test_the_popup_is_an_admins_and_this_crs_alone(
    api: Api, db: Sessions
) -> None:
    http, project, cr_id = await _world(api, db)
    ids = await spend(db, cr_id)
    sofia = await _sign_in(http, "sofia")
    other = await http.post(
        f"/api/projects/{project}/crs",
        json={"text": "Pay a 2% spiff on renewals."},
        headers=sofia,
    )
    other_id = other.json()["id"]
    others = await spend(db, other_id)
    async with db() as session:
        cr = await crs.get_cr(session, cr_id)
        assert cr is not None
        matcher = await explorations.record_run(  # the project's, no CR
            session,
            org_id=cr.org_id,
            cr_id=None,
            project_id=cr.project_id,
            agent=crs.MATCHER,
            version="0.1.0",
            model="fast",
            started_at=datetime.now(UTC) - timedelta(seconds=5),
            result=RunResult(outcome="ok", purpose="match"),
        )
        await session.commit()
    heads = {u: await _sign_in(http, u) for u in ("ada", "sofia", "val", "bea")}
    base = f"/api/crs/{cr_id}/timeline/calls"
    for n, call in enumerate(ids):
        ok = await http.get(f"{base}/{call}", headers=heads["ada"])
        assert ok.status_code == 200, (n, ok.text)
        assert SECRET not in ok.text
        for user in ("sofia", "val", "bea"):
            for query in ("", "?admin=true"):
                refused = await http.get(f"{base}/{call}{query}", headers=heads[user])
                assert refused.status_code == 403, (user, query)
                assert "cost" not in refused.text
    for stray in (others[0], matcher.id, uuid.uuid4()):
        assert (
            await http.get(f"{base}/{stray}", headers=heads["ada"])
        ).status_code == 404
    # another CR's call, through that CR, still opens: the 404 is per CR
    there = f"/api/crs/{other_id}/timeline/calls/{others[0]}"
    assert (await http.get(there, headers=heads["ada"])).status_code == 200
    for bad in ("not-a-uuid", "1", "%00", "..%2F..%2Fsteps"):
        got = await http.get(f"{base}/{bad}", headers=heads["ada"])
        assert got.status_code in (404, 422), (bad, got.status_code)
    # a non-admin's 403 never depends on the call existing (no probing for IDs)
    for stray in (others[0], uuid.uuid4()):
        assert (
            await http.get(f"{base}/{stray}", headers=heads["val"])
        ).status_code == 403
    missing = await http.get(
        f"/api/crs/CR-9999/timeline/calls/{ids[0]}", headers=heads["ada"]
    )
    assert missing.status_code == 404
