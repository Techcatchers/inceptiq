"""Anaplan through the API (ADR 0003 §5): the same routes and token refresh as every
plugin, with no core code of its own. Postgres and the synthetic Anaplan."""

from datetime import UTC, datetime
from urllib.parse import parse_qs, urlsplit

import pytest
from httpx import AsyncClient

from core.api.tests.conftest import Api, bearer
from core.db.repos import connections
from core.db.rows import NewTokens
from core.db.testing import Sessions
from plugins.anaplan.tests.fake import CLIENT_SECRET, CUSTOMER_ID, EMAIL, FakeAnaplan

pytestmark = [pytest.mark.anyio, pytest.mark.integration]
ORG = {"slug": "kestrel", "name": "Kestrel Co"}


async def connected(api: Api) -> tuple[AsyncClient, dict[str, str], str, str]:
    http = await api()
    ada = await bearer(http, "ada")
    await http.put("/api/org", json=ORG, headers=ada)
    created = await http.post("/api/projects", json={"name": "Comp"}, headers=ada)
    pid = str(created.json()["id"])
    started = await http.post(
        f"/api/projects/{pid}/integrations/anaplan/connect", headers=ada
    )
    state = parse_qs(urlsplit(str(started.json()["redirect_url"])).query)["state"][0]
    params = {"state": state, "code": "code-ada"}
    done = await http.get(
        "/api/integrations/anaplan/callback", params=params, headers=ada
    )
    assert "error" not in done.headers["location"]
    (row,) = (await http.get(f"/api/projects/{pid}/connections", headers=ada)).json()
    return http, ada, pid, str(row["id"])


async def expire(db: Sessions, connection_id: str) -> None:
    async with db() as session:
        stored = await connections.read_tokens(session, connection_id)  # type: ignore[arg-type]
        assert stored is not None
        assert stored.access_token is not None
        fresh = NewTokens(
            access_token=stored.access_token,
            expires_at=datetime.now(UTC),
            refresh_token=None,
            refresh_expires_at=None,
        )
        await connections.store_tokens(session, connection_id, fresh)  # type: ignore[arg-type]
        await session.commit()


async def test_connect_refresh_on_use_and_reconnect_needed(
    api: Api, db: Sessions, anaplan: FakeAnaplan
) -> None:
    http, ada, pid, cid = await connected(api)
    (row,) = (await http.get(f"/api/projects/{pid}/connections", headers=ada)).json()
    assert (row["account"], row["health"]) == (EMAIL, "ok")
    refresh = f"/api/projects/{pid}/connections/{cid}/refresh"
    await expire(db, cid)
    body = (await http.post(refresh, headers=ada)).json()
    assert (body["health"], len(body["resources"])) == ("ok", 6)
    assert len(anaplan.refreshed_with) == 1
    await expire(db, cid)
    anaplan.refuse_refresh = True
    refused = await http.post(refresh, headers=ada)
    assert (refused.status_code, refused.json()["type"]) == (409, "reconnect_needed")
    text = refused.text + str(body) + str(row)
    for secret in anaplan.access_tokens | anaplan.refresh_tokens | {CLIENT_SECRET}:
        assert secret not in text
    assert row["tenant"] == CUSTOMER_ID  # shown to admins, from users/me
