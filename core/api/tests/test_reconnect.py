"""Refresh on use, reconnect needed, the reconnect request and no token anywhere, through
the API (ADR 0003 §2, §3 and §8), against Postgres with the toy's rotating token
endpoint."""

from datetime import UTC, datetime
from importlib.metadata import EntryPoint
from typing import Any
from urllib.parse import parse_qs, urlsplit

import pytest
from httpx import AsyncClient, Response
from structlog.testing import capture_logs

from core.api.tests.conftest import Api, bearer
from core.db.repos import connections
from core.db.rows import NewTokens
from core.db.testing import Sessions

pytestmark = [pytest.mark.anyio, pytest.mark.integration]
ORG: dict[str, object] = {"slug": "kestrel", "name": "Kestrel Co"}
ALL: dict[str, object] = {"scope": {"all": True, "resources": []}, "enabled": True}


@pytest.fixture
def toy(toy_entry_point: EntryPoint, monkeypatch: pytest.MonkeyPatch) -> Any:
    monkeypatch.setenv("IQ_PLUGINS_ENABLED", "toy")
    monkeypatch.setenv("IQ_PLUGIN_TOY_API_KEY", "k-test")
    import iq_toy  # type: ignore[import-not-found]  # noqa: PLC0415 - installed above

    return iq_toy.TOKENS  # type: ignore[attr-defined]


class Project:
    def __init__(self, http: AsyncClient, ada: dict[str, str], pid: str) -> None:
        self.http, self.ada, self.pid = http, ada, pid

    async def connect(self, code: str = "code-ada") -> Response:
        path = f"/api/projects/{self.pid}/integrations/toy/connect"
        started = await self.http.post(path, headers=self.ada)
        url = urlsplit(str(started.json()["redirect_url"]))
        params = {"state": parse_qs(url.query)["state"][0], "code": code}
        return await self.http.get(
            "/api/integrations/toy/callback", params=params, headers=self.ada
        )

    async def row(self, user: dict[str, str] | None = None) -> dict[str, Any]:
        listed = f"/api/projects/{self.pid}/connections"
        (found,) = (await self.http.get(listed, headers=user or self.ada)).json()
        return dict(found)

    async def path(self) -> str:
        return f"/api/projects/{self.pid}/connections/{(await self.row())['id']}"


async def connected(api: Api, http: AsyncClient | None = None) -> Project:
    http = http or await api()
    ada = await bearer(http, "ada")
    await http.put("/api/org", json=ORG, headers=ada)
    made = await http.post("/api/projects", json={"name": "Comp"}, headers=ada)
    project = Project(http, ada, str(made.json()["id"]))
    await project.connect()
    return project


async def expire(db: Sessions, connection_id: str) -> None:
    """The stored access token is at its end."""
    async with db() as session:
        stored = await connections.read_tokens(session, connection_id)  # type: ignore[arg-type]
        assert stored is not None
        assert stored.access_token is not None
        now = NewTokens(
            access_token=stored.access_token,
            expires_at=datetime.now(UTC),
            refresh_token=None,
            refresh_expires_at=None,
        )
        await connections.store_tokens(session, connection_id, now)  # type: ignore[arg-type]
        await session.commit()


async def dead(p: Project, db: Sessions, toy: Any) -> str:
    """A connection whose refresh the system refuses: ``needs_reconnect``."""
    row = await p.row()
    await p.http.put(await p.path(), json=ALL, headers=p.ada)
    await expire(db, row["id"])
    toy.refuse = True
    refused = await p.http.post(f"{await p.path()}/refresh", headers=p.ada)
    assert refused.status_code == 409
    return str(row["id"])


async def test_a_connection_shows_when_it_was_made_and_its_tenant_to_admins(
    api: Api, toy: Any
) -> None:
    p = await connected(api)
    row = await p.row()
    assert datetime.fromisoformat(row["created_at"]) <= datetime.now(UTC)
    assert (row["tenant"], row["reconnect_request"]) == ("Toy Tenant", None)
    seen = await p.row(await bearer(p.http, "val"))
    assert (seen["tenant"], seen["account"]) == (None, None)


async def test_an_expired_token_is_refreshed_before_the_call(
    api: Api, db: Sessions, toy: Any
) -> None:
    p = await connected(api)
    await expire(db, (await p.row())["id"])
    response = await p.http.post(f"{await p.path()}/refresh", headers=p.ada)
    assert (response.status_code, response.json()["health"]) == (200, "ok")
    assert len(toy.refreshed_with) == 1


async def test_a_refused_refresh_is_409_reconnect_needed_until_a_reconnect(
    api: Api, db: Sessions, toy: Any
) -> None:
    p = await connected(api)
    await dead(p, db, toy)
    again = await p.http.post(f"{await p.path()}/refresh", headers=p.ada)
    assert (again.status_code, again.json()["type"]) == (409, "reconnect_needed")
    assert again.headers["content-type"] == "application/problem+json"
    assert len(toy.refreshed_with) == 1  # the second calls nothing, never retries
    assert (await p.row(await bearer(p.http, "eli")))["health"] == "needs_reconnect"
    toy.refuse = False
    await p.connect("code-bob")
    after = await p.row()
    assert (after["health"], after["account"], after["scope"]["all"]) == (
        "ok",
        "bob@toy.example",
        True,  # the scope is kept
    )
    assert (
        await p.http.post(f"{await p.path()}/refresh", headers=p.ada)
    ).status_code == 200


async def test_anyone_in_the_project_may_ask_an_admin_to_reconnect(
    api: Api, db: Sessions, toy: Any
) -> None:
    p = await connected(api)
    healthy = await p.http.post(f"{await p.path()}/reconnect-request", headers=p.ada)
    assert healthy.status_code == 409
    await dead(p, db, toy)
    request = f"{await p.path()}/reconnect-request"
    with capture_logs() as logged:
        for user in ("val", "val", "eli"):  # a viewer may ask; asking again updates
            response = await p.http.post(request, headers=await bearer(p.http, user))
            assert response.status_code == 204
    asked = (await p.row(await bearer(p.http, "val")))["reconnect_request"]
    assert asked["by"] == "eli"
    assert datetime.fromisoformat(asked["at"]) <= datetime.now(UTC)
    events = [line for line in logged if line["event"] == "plugin.reconnect_requested"]
    assert [e["outcome"] for e in events] == ["ok"] * 3
    toy.refuse = False
    await p.connect()
    assert (await p.row())["reconnect_request"] is None  # a reconnect clears it


async def test_a_reconnect_request_through_another_project_is_404(
    api: Api, db: Sessions, toy: Any
) -> None:
    p = await connected(api)
    cid = await dead(p, db, toy)
    made = await p.http.post("/api/projects", json={"name": "Pay"}, headers=p.ada)
    other = f"/api/projects/{made.json()['id']}/connections/{cid}/reconnect-request"
    assert (await p.http.post(other, headers=p.ada)).status_code == 404
    assert (await p.row())["reconnect_request"] is None


async def test_no_token_or_secret_in_any_response_or_log_line(
    api: Api, db: Sessions, toy: Any
) -> None:
    responses: list[Response] = []
    http = await api()  # its lifespan configures logging: capture after it
    with capture_logs() as logged:
        p = await connected(api, http)
        row = await p.row()
        await expire(db, row["id"])
        responses.append(await p.http.post(f"{await p.path()}/refresh", headers=p.ada))
        toy.refuse = True
        await expire(db, row["id"])
        responses.append(await p.http.post(f"{await p.path()}/refresh", headers=p.ada))
        responses.append(
            await p.http.get(f"/api/projects/{p.pid}/connections", headers=p.ada)
        )
    secrets = (
        toy.access | toy.refresh | set(toy.refreshed_with) | {"k-test", "code-ada"}
    )
    text = str(logged) + "".join(r.text + str(r.headers) for r in responses)
    assert sorted(secret for secret in secrets if secret in text) == []
    assert {"plugin.connected", "plugin.token_refreshed", "plugin.health"} <= {
        line["event"] for line in logged
    }
