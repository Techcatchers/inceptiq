"""The connect flow (ADR 0002 §4, ADR 0003 §2 to §4) against Postgres, with the toy
plugin: its connect flow opens no socket, and ``REACHABLE`` plays the system."""

import hashlib
import hmac
import uuid
from collections.abc import Mapping
from importlib.metadata import EntryPoint
from urllib.parse import parse_qs, urlsplit

import pytest
from httpx import AsyncClient, Response

from core.api.auth.tests.support import USERS, settings
from core.api.tests.conftest import Api, bearer
from core.integrations import Registry
from inceptiq_sdk import ConnectResult

pytestmark = [pytest.mark.anyio, pytest.mark.integration]
ORG = {"slug": "kestrel", "name": "Kestrel Co"}
BACK = "http://localhost:3000/integrations/"
type Exchanged = list[Mapping[str, str]]


@pytest.fixture
def exchanged(
    toy_entry_point: EntryPoint, monkeypatch: pytest.MonkeyPatch
) -> Exchanged:
    """Enable the toy, and record every params the plugin is asked to exchange."""
    calls: Exchanged = []
    honest = Registry.finish_connect

    async def spy(
        self: Registry, plugin_id: str, *, params: Mapping[str, str], redirect_uri: str
    ) -> ConnectResult | None:
        calls.append(dict(params) | {"redirect_uri": redirect_uri})
        return await honest(self, plugin_id, params=params, redirect_uri=redirect_uri)

    monkeypatch.setattr(Registry, "finish_connect", spy)
    monkeypatch.setenv("IQ_PLUGINS_ENABLED", "toy")
    monkeypatch.setenv("IQ_PLUGIN_TOY_API_KEY", "k-test")
    return calls


async def project(http: AsyncClient, ada: dict[str, str], slug: str) -> str:
    response = await http.post(
        "/api/projects", json={"name": slug.title()}, headers=ada
    )
    assert response.status_code in {200, 201}
    return str(response.json()["id"])


async def ready(api: Api) -> tuple[AsyncClient, dict[str, str], str]:
    http = await api()
    ada = await bearer(http, "ada")
    assert (await http.put("/api/org", json=ORG, headers=ada)).status_code == 200
    return http, ada, await project(http, ada, "comp")


async def start(
    http: AsyncClient, ada: dict[str, str], pid: str, **headers: str
) -> str:
    """Connect: returns the state the plugin's URL carries; the cookie is in the jar."""
    response = await http.post(
        f"/api/projects/{pid}/integrations/toy/connect", headers=ada | headers
    )
    assert response.status_code == 200
    url = urlsplit(str(response.json()["redirect_url"]))
    assert (url.netloc, url.path) == ("toy.example", "/authorize")
    return parse_qs(url.query)["state"][0]


async def callback_on(
    http: AsyncClient, ada: dict[str, str], headers: dict[str, str], **params: str
) -> Response:
    response = await http.get(
        "/api/integrations/toy/callback", params=params, headers=ada | headers
    )
    assert response.status_code == 302
    return response


async def callback(http: AsyncClient, ada: dict[str, str], **params: str) -> Response:
    return await callback_on(http, ada, {}, **params)


def error_of(response: Response, back: str = BACK) -> str | None:
    location = urlsplit(response.headers["location"])
    assert f"{location.scheme}://{location.netloc}{location.path}" == back
    return parse_qs(location.query).get("error", [None])[0]


async def accounts(http: AsyncClient, ada: dict[str, str], pid: str) -> list[str]:
    rows = (await http.get(f"/api/projects/{pid}/connections", headers=ada)).json()
    return sorted(f"{row['plugin_id']}:{row['account']}" for row in rows)


async def test_a_verified_connect_stores_the_projects_connection(
    api: Api, exchanged: Exchanged
) -> None:
    http, ada, pid = await ready(api)
    state = await start(http, ada, pid)
    assert http.cookies.get("iq_connect", path="/api/integrations")
    response = await callback(http, ada, state=state, code="code-ada")
    assert error_of(response) is None
    assert parse_qs(urlsplit(response.headers["location"]).query) == {
        "connect": ["toy"],
        "project": [pid],
    }
    assert 'iq_connect=""' in response.headers["set-cookie"]  # the nonce is spent
    assert len(exchanged) == 1
    (row,) = (await http.get(f"/api/projects/{pid}/connections", headers=ada)).json()
    assert (row["account"], row["created_by"], row["health"]) == (
        "ada@toy.example",
        "ada",
        "ok",
    )
    assert not {"config", "access_token", "refresh_token", "external_id"} & row.keys()
    assert "at-code-ada" not in str(row)


async def test_a_reconnect_overwrites_the_grant_and_keeps_the_scope(
    api: Api, exchanged: Exchanged
) -> None:
    http, ada, pid = await ready(api)
    await callback(http, ada, state=await start(http, ada, pid), code="code-ada")
    (row,) = (await http.get(f"/api/projects/{pid}/connections", headers=ada)).json()
    scope: dict[str, object] = {
        "scope": {"all": True, "resources": []},
        "enabled": True,
    }
    put = await http.put(
        f"/api/projects/{pid}/connections/{row['id']}", json=scope, headers=ada
    )
    assert put.status_code == 200
    await callback(http, ada, state=await start(http, ada, pid), code="code-bob")
    (again,) = (await http.get(f"/api/projects/{pid}/connections", headers=ada)).json()
    assert again["id"] == row["id"]
    assert again["account"] == "bob@toy.example"
    stored_scope: dict[str, object] = {
        "all": True,
        "resources": [],
        "intake": None,
        "marks": [],
    }
    assert (again["scope"], again["enabled"]) == (stored_scope, True)


async def test_each_project_connects_on_its_own(api: Api, exchanged: Exchanged) -> None:
    http, ada, comp = await ready(api)
    other = await project(http, ada, "payroll")
    await callback(http, ada, state=await start(http, ada, comp), code="code-ada")
    assert await accounts(http, ada, comp) == ["toy:ada@toy.example"]
    assert await accounts(http, ada, other) == []
    await callback(http, ada, state=await start(http, ada, other), code="code-bob")
    assert await accounts(http, ada, comp) == ["toy:ada@toy.example"]
    assert await accounts(http, ada, other) == ["toy:bob@toy.example"]


async def test_another_projects_state_exchanges_nothing(
    api: Api, exchanged: Exchanged
) -> None:
    """The state names its project: one minted for project B can't land a grant in
    project A, whose connect set the cookie."""
    http, ada, comp = await ready(api)
    other = await project(http, ada, "payroll")
    for_other = await start(http, ada, other)
    await start(http, ada, comp)  # the cookie is now comp's
    assert (
        error_of(await callback(http, ada, state=for_other, code="code-ada")) == "state"
    )
    assert exchanged == []
    assert await accounts(http, ada, comp) == await accounts(http, ada, other) == []


@pytest.mark.parametrize(
    "params",
    [
        {"state": "forged", "code": "code-ada"},
        {"code": "code-ada"},
        {"state": "forged", "code": "code-ada", "installation_id": "inst-1"},
    ],
)
async def test_a_forged_or_missing_state_exchanges_and_stores_nothing(
    api: Api, exchanged: Exchanged, params: dict[str, str]
) -> None:
    http, ada, pid = await ready(api)
    await start(http, ada, pid)
    assert error_of(await callback(http, ada, **params)) == "state"
    assert (exchanged, await accounts(http, ada, pid)) == ([], [])


async def test_without_the_cookie_nothing_is_exchanged(
    api: Api, exchanged: Exchanged
) -> None:
    http, ada, pid = await ready(api)
    state = await start(http, ada, pid)
    http.cookies.clear()
    response = await callback(
        http, ada, state=state, code="code-ada", setup_action="install"
    )
    assert error_of(response) == "state"
    assert (exchanged, await accounts(http, ada, pid)) == ([], [])


async def test_another_admins_state_is_refused(api: Api, exchanged: Exchanged) -> None:
    """The state is bound to the admin who started the flow, so a callback carrying
    it (and its cookie) in someone else's session exchanges nothing."""
    bea = {"password": "b-pw", "role": "admin"}
    http = await api(settings(ui_auth_users_json=USERS | {"bea": bea}))
    ada = await bearer(http, "ada")
    await http.put("/api/org", json=ORG, headers=ada)
    pid = await project(http, ada, "comp")
    login = await http.post(
        "/api/auth/login", json={"username": "bea", "password": "b-pw"}
    )
    state = await start(http, {"Authorization": f"Bearer {login.json()['token']}"}, pid)
    response = await callback(http, ada, state=state, code="code-ada")
    assert error_of(response) == "state"
    assert (exchanged, await accounts(http, ada, pid)) == ([], [])


async def test_a_refused_code_is_unverified(api: Api, exchanged: Exchanged) -> None:
    http, ada, pid = await ready(api)
    state = await start(http, ada, pid)
    assert error_of(await callback(http, ada, state=state, code="nope")) == "unverified"
    assert len(exchanged) == 1
    assert await accounts(http, ada, pid) == []


async def test_nothing_installed_hops_to_install_once_then_stores(
    api: Api, exchanged: Exchanged
) -> None:
    http, ada, pid = await ready(api)
    state = await start(http, ada, pid)
    hop = await callback(http, ada, state=state, code="code-none")
    install = urlsplit(hop.headers["location"])
    assert (install.netloc, install.path) == ("toy.example", "/install")
    assert await accounts(http, ada, pid) == []
    fresh = parse_qs(install.query)["state"][0]
    assert fresh != state
    # Back from the install with a new code: stored.
    done = await callback(
        http, ada, state=fresh, code="code-ada", setup_action="install"
    )
    assert error_of(done) is None
    assert await accounts(http, ada, pid) == ["toy:ada@toy.example"]


async def test_still_nothing_installed_after_the_hop_is_not_installed(
    api: Api, exchanged: Exchanged
) -> None:
    http, ada, pid = await ready(api)
    hop = await callback(http, ada, state=await start(http, ada, pid), code="code-none")
    fresh = parse_qs(urlsplit(hop.headers["location"]).query)["state"][0]
    again = await callback(http, ada, state=fresh, code="code-none")
    assert error_of(again) == "not_installed"  # never a second hop


async def test_an_install_return_without_state_reauthorizes_once_never_twice(
    api: Api, exchanged: Exchanged
) -> None:
    http, ada, pid = await ready(api)
    hop = await callback(http, ada, state=await start(http, ada, pid), code="code-none")
    assert urlsplit(hop.headers["location"]).path == "/install"
    exchanged.clear()
    install_return = {
        "code": "code-ada",
        "installation_id": "1",
        "setup_action": "install",
    }
    first = await callback(http, ada, **install_return)  # the system dropped our state
    authorize = urlsplit(first.headers["location"])
    assert (authorize.netloc, authorize.path) == ("toy.example", "/authorize")
    assert exchanged == []  # the code was discarded
    second = await callback(http, ada, **install_return)  # still no state
    assert error_of(second) == "state"
    assert (exchanged, await accounts(http, ada, pid)) == ([], [])


async def test_the_reauthorization_returns_with_our_state_and_stores(
    api: Api, exchanged: Exchanged
) -> None:
    http, ada, pid = await ready(api)
    hop = await callback(http, ada, state=await start(http, ada, pid), code="code-none")
    assert urlsplit(hop.headers["location"]).path == "/install"
    first = await callback(http, ada, code="code-ada", setup_action="install")
    state = parse_qs(urlsplit(first.headers["location"]).query)["state"][0]
    stored = await callback(http, ada, state=state, code="code-ada")
    assert error_of(stored) is None
    assert await accounts(http, ada, pid) == ["toy:ada@toy.example"]


@pytest.mark.parametrize(
    ("params", "error"),
    [
        ({"error": "access_denied"}, "denied"),
        ({"setup_action": "request", "installation_id": "1"}, "pending"),
    ],
)
async def test_a_refusal_or_a_pending_approval_says_so(
    api: Api, exchanged: Exchanged, params: dict[str, str], error: str
) -> None:
    http, ada, pid = await ready(api)
    state = await start(http, ada, pid)
    assert error_of(await callback(http, ada, state=state, **params)) == error
    assert exchanged == []


async def test_connect_needs_a_project_and_an_enabled_plugin(
    api: Api, exchanged: Exchanged
) -> None:
    http = await api()
    ada = await bearer(http, "ada")
    nowhere = f"/api/projects/{uuid.uuid7()}/integrations/toy/connect"
    assert (await http.post(nowhere, headers=ada)).status_code == 404  # no org yet
    await http.put("/api/org", json=ORG, headers=ada)
    assert (await http.post(nowhere, headers=ada)).status_code == 404  # no project
    pid = await project(http, ada, "comp")
    response = await http.post(
        f"/api/projects/{pid}/integrations/nope/connect", headers=ada
    )
    assert response.status_code == 404
    assert response.headers["content-type"] == "application/problem+json"
    listed = {
        i["manifest"]["id"]: i
        for i in (await http.get("/api/integrations", headers=ada)).json()
    }
    assert listed["toy"]["enabled"] is True
    assert listed["toy"]["sign_in"] is True


async def test_editors_and_viewers_cant_connect(api: Api, exchanged: Exchanged) -> None:
    http, _, pid = await ready(api)
    for user in ("eli", "val"):
        other = await bearer(http, user)
        url = f"/api/projects/{pid}/integrations/toy/connect"
        assert (await http.post(url, headers=other)).status_code == 403
        callback_url = "/api/integrations/toy/callback"
        assert (await http.get(callback_url, headers=other)).status_code == 403


async def test_a_planted_cookie_cant_forge_a_state(
    api: Api, exchanged: Exchanged
) -> None:
    """An attacker who plants ``install.<project>.<their nonce>`` (cookie tossing, or
    plain HTTP) knows the nonce, but not the server key the state is made with."""
    http, ada, pid = await ready(api)
    nonce = "attacker-chosen-nonce"
    http.cookies.set("iq_connect", f"install.{pid}.{nonce}", path="/api/integrations")
    message = f"install:{nonce}:ada:toy:{pid}:http://localhost:3000".encode()
    with_nonce = hmac.new(nonce.encode(), message, hashlib.sha256).hexdigest()
    assert (
        error_of(await callback(http, ada, state=with_nonce, code="code-ada"))
        == "state"
    )
    # On an install return, the forged state earns only a re-authorization of the
    # victim's own account, and the attacker's code is discarded.
    reverify = await callback(
        http, ada, state=with_nonce, code="code-ada", setup_action="install"
    )
    assert urlsplit(reverify.headers["location"]).path == "/authorize"
    assert (exchanged, await accounts(http, ada, pid)) == ([], [])


async def test_an_access_change_made_on_the_system_exchanges_nothing(
    api: Api, exchanged: Exchanged
) -> None:
    """ "Change repo access" on the system may come back here with no cookie."""
    http, ada, pid = await ready(api)
    response = await callback(
        http, ada, setup_action="update", installation_id="1", code="code-ada"
    )
    assert error_of(response) is None
    assert parse_qs(urlsplit(response.headers["location"]).query) == {
        "connect": ["toy"],
        "updated": ["1"],
    }
    assert (exchanged, await accounts(http, ada, pid)) == ([], [])


async def test_the_callback_uses_the_origin_the_connect_started_from(
    api: Api, exchanged: Exchanged, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Development without ``IQ_PUBLIC_URL``: a tunnel's origin comes from the request,
    and a callback on another origin than its connect is never exchanged."""
    monkeypatch.delenv("IQ_PUBLIC_URL")
    http, ada, pid = await ready(api)
    tunnel = {"X-Forwarded-Proto": "https", "X-Forwarded-Host": "a.tunnel.example"}
    other = {"X-Forwarded-Proto": "https", "X-Forwarded-Host": "b.tunnel.example"}
    connect = await http.post(
        f"/api/projects/{pid}/integrations/toy/connect", headers=ada | tunnel
    )
    query = parse_qs(urlsplit(str(connect.json()["redirect_url"])).query)
    assert query["redirect_uri"] == [
        "https://a.tunnel.example/api/integrations/toy/callback"
    ]
    (state,) = query["state"]
    elsewhere = await callback_on(http, ada, other, state=state, code="code-ada")
    assert error_of(elsewhere, "https://b.tunnel.example/integrations/") == "state"
    assert exchanged == []
    await start(http, ada, pid, **tunnel)  # a fresh cookie and state
    connect = await http.post(
        f"/api/projects/{pid}/integrations/toy/connect", headers=ada | tunnel
    )
    (state,) = parse_qs(urlsplit(str(connect.json()["redirect_url"])).query)["state"]
    done = await callback_on(http, ada, tunnel, state=state, code="code-ada")
    assert error_of(done, "https://a.tunnel.example/integrations/") is None
    (call,) = exchanged
    assert (
        call["redirect_uri"] == "https://a.tunnel.example/api/integrations/toy/callback"
    )
