"""A project's connections: refresh, scope, delete, roles and isolation (ADR 0002 §6
and §9, ADR 0003 §2) against Postgres, with the toy connected through the real flow."""

from importlib.metadata import EntryPoint
from typing import cast
from urllib.parse import parse_qs, urlsplit

import pytest
from httpx import AsyncClient

from core.api.tests.conftest import Api, bearer
from inceptiq_sdk import AuthError, Connection, Health, Mode, Resource

pytestmark = [pytest.mark.anyio, pytest.mark.integration]
ORG: dict[str, object] = {"slug": "kestrel", "name": "Kestrel Co"}
ALL: dict[str, object] = {"scope": {"all": True, "resources": []}, "enabled": True}


class Setup:
    def __init__(self, http: AsyncClient, ada: dict[str, str], pid: str, cid: str):
        self.http, self.ada, self.pid, self.cid = http, ada, pid, cid

    @property
    def row(self) -> str:
        return f"/api/projects/{self.pid}/connections/{self.cid}"


@pytest.fixture
def toy(
    toy_entry_point: EntryPoint, monkeypatch: pytest.MonkeyPatch
) -> type[Connection]:
    monkeypatch.setenv("IQ_PLUGINS_ENABLED", "toy")
    monkeypatch.setenv("IQ_PLUGIN_TOY_API_KEY", "k-test")
    import iq_toy  # type: ignore[import-not-found]  # noqa: PLC0415 - installed by the fixture

    return cast("type[Connection]", iq_toy.ToyConnection)  # type: ignore[attr-defined]


async def new_project(http: AsyncClient, ada: dict[str, str], slug: str) -> str:
    response = await http.post(
        "/api/projects", json={"name": slug.title()}, headers=ada
    )
    return str(response.json()["id"])


async def connect(http: AsyncClient, ada: dict[str, str], pid: str) -> str:
    started = await http.post(
        f"/api/projects/{pid}/integrations/toy/connect", headers=ada
    )
    state = parse_qs(urlsplit(str(started.json()["redirect_url"])).query)["state"][0]
    params = {"state": state, "code": "code-ada"}
    await http.get("/api/integrations/toy/callback", params=params, headers=ada)
    (row,) = (await http.get(f"/api/projects/{pid}/connections", headers=ada)).json()
    return str(row["id"])


async def setup(api: Api) -> Setup:
    http = await api()
    ada = await bearer(http, "ada")
    await http.put("/api/org", json=ORG, headers=ada)
    pid = await new_project(http, ada, "comp")
    return Setup(http, ada, pid, await connect(http, ada, pid))


async def test_refresh_stores_health_and_the_grant(
    api: Api, toy: type[Connection]
) -> None:
    s = await setup(api)
    response = await s.http.post(f"{s.row}/refresh", headers=s.ada)
    assert response.status_code == 200
    row = response.json()
    assert (row["health"], row["health_detail"]) == ("ok", "recorded payloads")
    assert [r["ref"] for r in row["resources"]] == ["AC-1", "AC-2"]
    assert row["checked_at"] == row["resources_at"]


@pytest.mark.parametrize(
    ("health", "detail"),
    [
        (Health(ok=False, mode=Mode.LIVE, detail="suspended"), "suspended"),
        (AuthError("401 for token tok_secret"), "the system refused our credentials"),
    ],
)
async def test_a_failed_check_is_stored_and_keeps_the_last_grant(
    api: Api,
    toy: type[Connection],
    monkeypatch: pytest.MonkeyPatch,
    health: Health | Exception,
    detail: str,
) -> None:
    s = await setup(api)
    await s.http.post(f"{s.row}/refresh", headers=s.ada)

    async def check(self: Connection) -> Health:
        if isinstance(health, Exception):
            raise health
        return health

    monkeypatch.setattr(toy, "health", check)
    row = (await s.http.post(f"{s.row}/refresh", headers=s.ada)).json()
    assert (row["health"], row["health_detail"]) == ("failed", detail)
    assert "tok_secret" not in str(row)
    assert [r["ref"] for r in row["resources"]] == ["AC-1", "AC-2"]


async def test_a_scope_picks_from_the_grant_and_shrinking_access_narrows_nothing(
    api: Api, toy: type[Connection], monkeypatch: pytest.MonkeyPatch
) -> None:
    s = await setup(api)
    await s.http.post(f"{s.row}/refresh", headers=s.ada)
    for refs in (["AC-9"], ["AC-1", "AC-1"]):
        body = {"scope": {"all": False, "resources": refs}, "enabled": True}
        response = await s.http.put(s.row, json=body, headers=s.ada)
        assert response.status_code == 422
        assert response.headers["content-type"] == "application/problem+json"

    body = {"scope": {"all": False, "resources": ["AC-1", "AC-2"]}, "enabled": True}
    stored = (await s.http.put(s.row, json=body, headers=s.ada)).json()
    assert (stored["missing"], stored["plugin_version"], stored["sync"]) == (
        [],
        "0.1.0",
        {},
    )

    async def only_ac2(self: Connection) -> list[Resource]:
        return [Resource(ref="AC-2", name="Account Two")]

    monkeypatch.setattr(toy, "resources", only_ac2)
    await s.http.post(f"{s.row}/refresh", headers=s.ada)
    (after,) = (
        await s.http.get(f"/api/projects/{s.pid}/connections", headers=s.ada)
    ).json()
    assert after["missing"] == ["AC-1"]
    assert after["scope"]["resources"] == ["AC-1", "AC-2"]  # nothing deleted
    assert (await s.http.put(s.row, json=ALL, headers=s.ada)).json()["missing"] == []


async def test_deleting_a_connection_deletes_our_row_only(
    api: Api, toy: type[Connection]
) -> None:
    s = await setup(api)
    assert (await s.http.delete(s.row, headers=s.ada)).status_code == 204
    listed = await s.http.get(f"/api/projects/{s.pid}/connections", headers=s.ada)
    assert listed.json() == []
    assert (await s.http.delete(s.row, headers=s.ada)).status_code == 404


@pytest.mark.parametrize("user", ["eli", "val"])
async def test_non_admins_get_403_on_every_admin_route_and_never_see_the_grant(
    api: Api, toy: type[Connection], user: str
) -> None:
    s = await setup(api)
    await s.http.post(f"{s.row}/refresh", headers=s.ada)
    other = await bearer(s.http, user)
    admin_routes: list[tuple[str, str, dict[str, object] | None]] = [
        ("POST", f"/api/projects/{s.pid}/integrations/toy/connect", None),
        ("GET", "/api/integrations/toy/callback?code=c&state=s", None),
        ("POST", f"{s.row}/refresh", None),
        ("DELETE", s.row, None),
        ("PUT", s.row, ALL),
    ]
    for method, path, body in admin_routes:
        response = await s.http.request(method, path, json=body, headers=other)
        assert response.status_code == 403, (method, path)
    (seen,) = (
        await s.http.get(f"/api/projects/{s.pid}/connections", headers=other)
    ).json()
    # nothing in scope yet: a non-admin sees none of the grant
    assert (seen["resources"], seen["account"], seen["health"]) == ([], None, "ok")
    (full,) = (
        await s.http.get(f"/api/projects/{s.pid}/connections", headers=s.ada)
    ).json()
    assert [r["ref"] for r in full["resources"]] == ["AC-1", "AC-2"]
    assert full["account"] == "ada@toy.example"


async def test_a_disabled_plugin_cant_be_refreshed_or_switched_on(
    api: Api, toy: type[Connection], monkeypatch: pytest.MonkeyPatch
) -> None:
    s = await setup(api)
    monkeypatch.setenv("IQ_PLUGINS_ENABLED", "")
    http = await api()
    ada = await bearer(http, "ada")
    assert (await http.post(f"{s.row}/refresh", headers=ada)).status_code == 409
    assert (await http.put(s.row, json=ALL, headers=ada)).status_code == 409


async def test_project_as_connection_cant_be_reached_through_project_b(
    api: Api, toy: type[Connection]
) -> None:
    """Rows are only loaded through their project (ADR 0003 §2)."""
    s = await setup(api)
    other = await new_project(s.http, s.ada, "payroll")
    through_b = f"/api/projects/{other}/connections/{s.cid}"
    for method, path, body in [
        ("POST", f"{through_b}/refresh", None),
        ("PUT", through_b, ALL),
        ("DELETE", through_b, None),
    ]:
        response = await s.http.request(method, path, json=body, headers=s.ada)
        assert response.status_code == 404, (method, path)
    listed = await s.http.get(f"/api/projects/{other}/connections", headers=s.ada)
    assert listed.json() == []
    (still,) = (
        await s.http.get(f"/api/projects/{s.pid}/connections", headers=s.ada)
    ).json()
    assert (still["id"], still["enabled"]) == (s.cid, False)


async def test_unknown_projects_and_connections_are_404(
    api: Api, toy: type[Connection]
) -> None:
    s = await setup(api)
    nobody = "00000000-0000-7000-8000-000000000000"
    for method, path in [
        ("GET", f"/api/projects/{nobody}/connections"),
        ("POST", f"/api/projects/{nobody}/connections/{s.cid}/refresh"),
        ("POST", f"/api/projects/{s.pid}/connections/{nobody}/refresh"),
        ("POST", f"/api/projects/{nobody}/integrations/toy/connect"),
    ]:
        assert (await s.http.request(method, path, headers=s.ada)).status_code == 404
