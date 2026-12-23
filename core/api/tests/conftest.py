"""Fixtures shared by core/api/tests."""

from collections.abc import AsyncGenerator, AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager

import pytest
from asgi_lifespan import LifespanManager
from httpx import ASGITransport, AsyncClient

from core.api.auth.config import AuthSettings
from core.api.auth.tests.support import USERS, settings
from core.api.main import create_app
from core.cr import prototype
from core.db import Session, get_session
from core.db.testing import Sessions
from core.integrations import service, tickets, tokens

# Re-export the toy plugin fixtures so the boot tests can use them. core.api sits above
# core.integrations in the layers contract, so this direction is allowed.
from core.integrations.conftest import (
    anyio_backend,
    edit_toy,
    toy_entry_point,
)

__all__ = ["anyio_backend", "edit_toy", "toy_entry_point"]

type Api = Callable[..., Awaitable[AsyncClient]]


@pytest.fixture
async def api(db: Sessions, monkeypatch: pytest.MonkeyPatch) -> AsyncIterator[Api]:
    """Build the app with built-in auth (``USERS``) on the test's rolled-back
    transaction. Each request gets its own session, so a route that forgets to commit
    loses its writes, as it would in production; the token refresh's own sessions use
    it too, as do a credentials connection's reads of its secrets and file, and the
    ticket ``resolve``'s and PROTOLAB's ``enqueue_if_needed``'s reads (their own
    ``session_scope``, else the process's engine: a developer's database). Build after
    setting the env."""
    running: list[tuple[LifespanManager, AsyncClient]] = []
    monkeypatch.setattr(tokens, "new_session", db)
    monkeypatch.setattr(service, "new_session", db)  # a credentials row's secrets

    async def session() -> AsyncGenerator[Session]:
        async with db() as opened:
            yield opened

    for module in (tickets, prototype):
        monkeypatch.setattr(module, "session_scope", asynccontextmanager(session))

    async def build(auth: AuthSettings | None = None) -> AsyncClient:
        app = create_app(auth or settings(ui_auth_users_json=USERS))
        app.dependency_overrides[get_session] = session
        manager = await LifespanManager(app).__aenter__()
        http = AsyncClient(
            transport=ASGITransport(app=manager.app), base_url="http://test"
        )
        running.append((manager, http))
        return http

    yield build
    for manager, http in running:
        await http.aclose()
        await manager.__aexit__(None, None, None)


async def bearer(http: AsyncClient, user: str) -> dict[str, str]:
    """Sign ``user`` in and return the SPA's header."""
    password = USERS[user]["password"]
    response = await http.post(
        "/api/auth/login", json={"username": user, "password": password}
    )
    assert response.status_code == 200
    return {"Authorization": f"Bearer {response.json()['token']}"}
