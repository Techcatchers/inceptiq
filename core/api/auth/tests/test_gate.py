import time
from collections.abc import AsyncIterator, Awaitable, Callable

import pytest
from asgi_lifespan import LifespanManager
from fastapi import Depends, FastAPI, Request
from httpx import ASGITransport, AsyncClient

from core.api.auth.config import AuthSettings, VendorAuthConfig
from core.api.auth.deps import assert_can_delete, require_admin
from core.api.auth.gate import mutation_forbidden
from core.api.auth.tests.support import USERS, VENDOR, jwt, settings
from core.api.auth.tokens import sign_token
from core.api.auth.vendor import VendorAuth
from core.api.main import create_app
from core.http import HttpError, HttpResult

pytestmark = pytest.mark.anyio
type Client = Callable[..., Awaitable[AsyncClient]]


def add_probe_routes(app: FastAPI) -> None:
    @app.get("/api/things")
    async def read() -> dict[str, str]:
        return {"ok": "read"}

    @app.post("/api/things")
    async def write() -> dict[str, str]:
        return {"ok": "write"}

    @app.delete("/api/things/{owner}")
    async def delete(owner: str, request: Request) -> dict[str, str]:
        assert_can_delete(request, owner)
        return {"ok": "deleted"}

    @app.put("/api/settings", dependencies=[Depends(require_admin)])
    async def admin_only() -> dict[str, str]:
        return {"ok": "admin"}


@pytest.fixture
async def client() -> AsyncIterator[Client]:
    stack: list[tuple[LifespanManager, AsyncClient]] = []

    async def build(
        auth: AuthSettings, vendor: VendorAuth | None = None
    ) -> AsyncClient:
        app = create_app(auth, vendor)
        add_probe_routes(app)
        manager = await LifespanManager(app).__aenter__()
        http = AsyncClient(
            transport=ASGITransport(app=manager.app), base_url="http://test"
        )
        stack.append((manager, http))
        return http

    yield build
    for manager, http in stack:
        await http.aclose()
        await manager.__aexit__(None, None, None)


async def sign_in(http: AsyncClient, user: str) -> dict[str, str]:
    response = await http.post(
        "/api/auth/login", json={"username": user, "password": USERS[user]["password"]}
    )
    assert response.status_code == 200
    return {"Authorization": f"Bearer {response.json()['token']}"}


async def test_auth_off_leaves_everything_open(client: Client) -> None:
    http = await client(settings())
    assert (await http.get("/api/auth/status")).json()["enabled"] is False
    assert (await http.post("/api/things")).status_code == 200
    assert (await http.put("/api/settings")).status_code == 200


async def test_login_sets_the_cookie_and_status_echoes_the_identity(
    client: Client,
) -> None:
    http = await client(settings(ui_auth_users_json=USERS))
    login = await http.post(
        "/api/auth/login", json={"username": "eli", "password": "e-pw"}
    )
    assert login.json()["role"] == "editor"
    assert "iq_auth_token" in login.headers["set-cookie"]
    assert "httponly" in login.headers["set-cookie"].lower()
    status = (await http.get("/api/auth/status")).json()  # the cookie alone is enough
    assert status["authenticated"] is True
    assert (status["user"], status["role"]) == ("eli", "editor")
    assert "stakeholderRoles" not in status  # identity and the app role only


async def test_wrong_password_and_signed_out_status(client: Client) -> None:
    http = await client(settings(ui_auth_users_json=USERS))
    bad = await http.post(
        "/api/auth/login", json={"username": "eli", "password": "nope"}
    )
    assert bad.status_code == 401
    status = await http.get("/api/auth/status")
    assert status.status_code == 200
    assert status.json()["authenticated"] is False


async def test_roles_gate_reads_writes_deletes_and_admin_routes(client: Client) -> None:
    http = await client(settings(ui_auth_users_json=USERS))
    assert (await http.get("/api/things")).status_code == 401
    viewer, editor, admin = [await sign_in(http, u) for u in ("val", "eli", "ada")]
    http.cookies.clear()  # check the bearer header path on its own
    assert (await http.get("/api/things", headers=viewer)).status_code == 200
    assert (await http.post("/api/things", headers=viewer)).status_code == 403
    assert (await http.post("/api/things", headers=editor)).status_code == 200
    assert (await http.delete("/api/things/eli", headers=editor)).status_code == 200
    assert (await http.delete("/api/things/ada", headers=editor)).status_code == 403
    assert (await http.delete("/api/things/eli", headers=admin)).status_code == 200
    assert (await http.put("/api/settings", headers=editor)).status_code == 403
    assert (await http.put("/api/settings", headers=admin)).status_code == 200


async def test_sliding_session_and_expiry(client: Client) -> None:
    auth = settings(ui_auth_users_json=USERS)
    http = await client(auth)
    near_end = sign_token(
        user="eli", role="editor", ttl_seconds=10, secret=auth.token_secret
    )
    slid = await http.get(
        "/api/things", headers={"Authorization": f"Bearer {near_end}"}
    )
    assert slid.headers["X-Auth-Token"] != near_end
    fresh = sign_token(
        user="eli", role="editor", ttl_seconds=1800, secret=auth.token_secret
    )
    assert (
        "X-Auth-Token"
        not in (
            await http.get("/api/things", headers={"Authorization": f"Bearer {fresh}"})
        ).headers
    )
    expired = sign_token(
        user="eli", role="editor", ttl_seconds=-1, secret=auth.token_secret
    )
    assert (
        await http.get("/api/things", headers={"Authorization": f"Bearer {expired}"})
    ).status_code == 401


async def test_logout_expires_the_cookie(client: Client) -> None:
    http = await client(settings(ui_auth_users_json=USERS))
    await sign_in(http, "eli")
    out = await http.post("/api/auth/logout")
    assert out.status_code == 204
    assert (
        'iq_auth_token=""' in out.headers["set-cookie"]
        or "Max-Age=0" in out.headers["set-cookie"]
    )
    http.cookies.clear()
    assert (await http.get("/api/auth/status")).json()["authenticated"] is False


def vendor_session(groups: list[str]) -> HttpResult:
    token = jwt({"groups": groups, "exp": time.time() + 60})
    return HttpResult(
        200, {"session": {"accessToken": token, "user": {"email": "sam@acme.test"}}}
    )


def fake_vendor(*results: HttpResult | Exception) -> VendorAuth:
    queue = list(results)

    async def send(method: str, url: str, headers: dict[str, str]) -> HttpResult:
        result = queue.pop(0)
        if isinstance(result, Exception):
            raise result
        return result

    return VendorAuth(VendorAuthConfig.model_validate(VENDOR), send)


async def test_vendor_admin_reads_and_viewer_cannot_write(client: Client) -> None:
    admin = await client(
        settings(custom_auth=VENDOR), fake_vendor(vendor_session(["iq-admins"]))
    )
    assert (
        await admin.get("/api/things", headers={"Cookie": "s=a"})
    ).status_code == 200
    viewer = await client(
        settings(custom_auth=VENDOR), fake_vendor(vendor_session(["iq-viewers"]))
    )
    assert (
        await viewer.post("/api/things", headers={"Cookie": "s=v"})
    ).status_code == 403


async def test_vendor_session_without_a_mapped_group_is_403(client: Client) -> None:
    http = await client(
        settings(custom_auth=VENDOR), fake_vendor(vendor_session(["other"]))
    )
    assert (await http.get("/api/things", headers={"Cookie": "s=x"})).status_code == 403


async def test_vendor_unauth_returns_401_with_the_login_url(client: Client) -> None:
    refresh_without_cookie = HttpResult(200, {})
    http = await client(
        settings(custom_auth=VENDOR),
        fake_vendor(HttpResult(401, {}), refresh_without_cookie),
    )
    response = await http.get("/api/things", headers={"Cookie": "s=old"})
    assert (response.status_code, response.json()["loginUrl"]) == (401, "/sso/login")


async def test_vendor_upstream_down_is_503_not_a_logout(client: Client) -> None:
    http = await client(settings(custom_auth=VENDOR), fake_vendor(HttpError("down")))
    assert (await http.get("/api/things", headers={"Cookie": "s=1"})).status_code == 503


async def test_vendor_refresh_relays_the_rotated_cookie(client: Client) -> None:
    vendor = fake_vendor(
        HttpResult(401, {}),
        HttpResult(200, {}, ["s=new; Path=/; HttpOnly"]),
        vendor_session(["iq-editors"]),
    )
    http = await client(settings(custom_auth=VENDOR), vendor)
    response = await http.post("/api/things", headers={"Cookie": "s=old"})
    assert response.status_code == 200
    assert "s=new" in response.headers["set-cookie"]


async def test_vendor_status_reports_mode_and_role_only(
    client: Client,
) -> None:
    http = await client(
        settings(custom_auth=VENDOR),
        fake_vendor(vendor_session(["iq-editors", "finance"])),
    )
    status = (await http.get("/api/auth/status", headers={"Cookie": "s=1"})).json()
    assert (status["mode"], status["authenticated"], status["role"]) == (
        "custom",
        True,
        "editor",
    )
    assert "stakeholderRoles" not in status  # groupStakeholderMap is unread
    assert (status["loginUrl"], status["logoutUrl"]) == ("/sso/login", "/sso/logout")


async def test_vendor_status_roleless_is_authenticated_without_a_role(
    client: Client,
) -> None:
    http = await client(
        settings(custom_auth=VENDOR), fake_vendor(vendor_session(["other"]))
    )
    status = (await http.get("/api/auth/status", headers={"Cookie": "s=1"})).json()
    assert (status["authenticated"], status["role"]) == (True, None)


def test_a_viewer_may_post_what_the_business_authorizes_and_nothing_else() -> None:
    """The user: a viewer who signs off, is assigned or is tagged answers,
    assigns and signs; the handler checks that authority. Everything else stays
    read-only for a viewer."""
    allowed = [
        "/api/questions/Q-1042-01/answers",
        "/api/questions/Q-1042-01/assign",
        "/api/questions/Q-1042-01/department",
        "/api/questions/Q-1042-01/resolution",
        "/api/crs/CR-1042/contract/signatures",
        "/api/crs/CR-1042/messages",
    ]
    assert [mutation_forbidden("POST", "viewer", p) for p in allowed] == [False] * 6
    refused = [
        ("POST", "/api/projects/p/crs"),
        ("PUT", "/api/org"),
        ("PATCH", "/api/crs/CR-1042"),
        ("POST", "/api/crs/CR-1042/behaviour/approval"),
        ("POST", "/api/crs/CR-1042/contract/conformance"),
        ("POST", "/api/questions/Q-1042-01/answers/x"),
        ("PATCH", "/api/questions/Q-1042-01/answers"),
    ]
    assert all(mutation_forbidden(m, "viewer", p) for m, p in refused)
    assert mutation_forbidden("POST", None, allowed[0])  # no role, no write


def test_a_viewer_may_post_their_own_notices_state_and_nothing_wider() -> None:
    """ADR 0015 §13: seen, dismiss and restore are POSTs open to any role (the handler
    checks the notice is the caller's); the gate stays POST only."""
    allowed = [
        "/api/notices/seen",
        "/api/notices/42/dismiss",
        "/api/notices/42/restore",
    ]
    assert [mutation_forbidden("POST", "viewer", p) for p in allowed] == [False] * 3
    refused = [
        ("DELETE", "/api/notices/42/dismiss"),
        ("POST", "/api/notices/x/dismiss"),
        ("POST", "/api/notices/42/dismiss/x"),
        ("POST", "/api/notices"),
    ]
    assert all(mutation_forbidden(m, "viewer", p) for m, p in refused)
