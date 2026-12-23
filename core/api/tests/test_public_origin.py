"""Where the browser reaches the app (ADR 0003, local tunnels): ``IQ_PUBLIC_URL`` when
set; in development without it, the request's own origin from ``X-Forwarded-*`` or
``Host``; outside development, never the headers. Seen through the callback's redirect,
which needs no database when the plugin isn't enabled."""

from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager

import pytest
from asgi_lifespan import LifespanManager
from httpx import ASGITransport, AsyncClient

from core.api.auth.tests.support import USERS, settings
from core.api.main import create_app

pytestmark = pytest.mark.anyio
TUNNEL = "web-abc.tunnel.example"
CALLBACK = "/api/integrations/crm/callback"


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


@asynccontextmanager
async def client(**auth: object) -> AsyncGenerator[AsyncClient]:
    app = create_app(settings(**auth))
    async with (
        LifespanManager(app) as manager,
        AsyncClient(
            transport=ASGITransport(app=manager.app), base_url="http://api.local"
        ) as http,
    ):
        yield http


async def back_to(http: AsyncClient, headers: dict[str, str]) -> str:
    response = await http.get(CALLBACK, headers=headers)
    assert response.status_code == 302
    return response.headers["location"].partition("/integrations/")[0]


@pytest.fixture
def no_public_url(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("IQ_PUBLIC_URL", raising=False)
    monkeypatch.setenv("IQ_PLUGINS_ENABLED", "")


async def test_development_takes_the_origin_from_the_request(
    no_public_url: None,
) -> None:
    async with client() as http:
        forwarded = {"X-Forwarded-Proto": "https, http", "X-Forwarded-Host": TUNNEL}
        assert await back_to(http, forwarded) == f"https://{TUNNEL}"
        assert (
            await back_to(http, {"Host": "localhost:3000"}) == "http://localhost:3000"
        )
        for bad in ("evil.example/path", "user@evil.example", "evil.example:99999", ""):
            response = await http.get(
                CALLBACK, headers={"X-Forwarded-Host": bad} if bad else {"Host": ""}
            )
            assert response.status_code == 400, bad


async def test_a_set_public_url_wins_over_the_headers(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("IQ_PUBLIC_URL", "http://localhost:3000")
    async with client() as http:
        headers = {"X-Forwarded-Proto": "https", "X-Forwarded-Host": TUNNEL}
        assert await back_to(http, headers) == "http://localhost:3000"


NOT_LOCAL = ["production", "dev", "demo"]
"""GCP runs ``dev`` and ``demo``: neither is local."""


@pytest.mark.parametrize("environment", NOT_LOCAL)
async def test_off_a_local_machine_the_headers_are_never_trusted(
    monkeypatch: pytest.MonkeyPatch, environment: str
) -> None:
    monkeypatch.setenv("IQ_PUBLIC_URL", "https://app.example.com")
    async with client(environment=environment, ui_auth_users_json=USERS) as http:
        login = {"username": "ada", "password": USERS["ada"]["password"]}
        token = (await http.post("/api/auth/login", json=login)).json()["token"]
        headers = {
            "Authorization": f"Bearer {token}",
            "X-Forwarded-Proto": "http",
            "X-Forwarded-Host": "evil.example",
        }
        assert await back_to(http, headers) == "https://app.example.com"


@pytest.mark.parametrize("environment", NOT_LOCAL)
async def test_off_a_local_machine_boot_fails_without_a_public_url(
    no_public_url: None, environment: str
) -> None:
    app = create_app(settings(environment=environment, ui_auth_users_json=USERS))
    with pytest.raises(
        ValueError, match="IQ_PUBLIC_URL is required outside local development"
    ):
        async with LifespanManager(app):
            pass  # pragma: no cover
