"""An install-first connect (ADR 0003 §4) against Postgres, with the
toy declaring ``connect_starts_at_install``: connect, reconnect and connect again start
at the install page, and every return comes back through the callback, state first."""

import importlib
from urllib.parse import parse_qs, urlsplit

import pytest
from httpx import AsyncClient

from core.api.tests.conftest import Api
from core.api.tests.test_connect import (
    Exchanged,
    accounts,
    callback,
    error_of,
    exchanged,
    ready,
)

pytestmark = [pytest.mark.anyio, pytest.mark.integration]
__all__ = ["exchanged"]  # the fixture, shared


@pytest.fixture
def installs_first(exchanged: Exchanged, monkeypatch: pytest.MonkeyPatch) -> Exchanged:
    """The toy, declaring that its connect starts at the install page."""
    toy = importlib.import_module("iq_toy")  # the copy toy_entry_point made
    monkeypatch.setattr(toy.ToyPlugin, "connect_starts_at_install", True)
    return exchanged


async def start_at_install(http: AsyncClient, ada: dict[str, str], pid: str) -> str:
    response = await http.post(
        f"/api/projects/{pid}/integrations/toy/connect", headers=ada
    )
    assert response.status_code == 200
    url = urlsplit(str(response.json()["redirect_url"]))
    assert (url.netloc, url.path) == ("toy.example", "/install")
    cookie = http.cookies.get("iq_connect", path="/api/integrations")
    assert cookie is not None
    assert cookie.startswith(f"install.{pid}.")
    return parse_qs(url.query)["state"][0]


@pytest.mark.parametrize("setup_action", ["install", "update"])
async def test_an_install_first_connect_and_reconnect_store_through_the_callback(
    api: Api, installs_first: Exchanged, setup_action: str
) -> None:
    """Connect, reconnect and connect again all start at install; the return with a
    code and our state (after an install, or an update of an existing one) stores."""
    http, ada, pid = await ready(api)
    for code, account in (("code-ada", "ada"), ("code-bob", "bob")):
        state = await start_at_install(http, ada, pid)
        done = await callback(
            http, ada, state=state, code=code, setup_action=setup_action
        )
        assert error_of(done) is None
        assert await accounts(http, ada, pid) == [f"toy:{account}@toy.example"]
    assert len(installs_first) == 2


async def test_an_install_return_without_a_code_authorizes_once_then_stores(
    api: Api, installs_first: Exchanged
) -> None:
    """A Setup URL return carries our state and no code: one trip to authorize."""
    http, ada, pid = await ready(api)
    state = await start_at_install(http, ada, pid)
    hop = await callback(
        http, ada, state=state, setup_action="install", installation_id="1"
    )
    authorize = urlsplit(hop.headers["location"])
    assert (authorize.netloc, authorize.path) == ("toy.example", "/authorize")
    assert installs_first == []
    fresh = parse_qs(authorize.query)["state"][0]
    assert fresh != state
    assert error_of(await callback(http, ada, state=fresh, code="code-ada")) is None
    assert await accounts(http, ada, pid) == ["toy:ada@toy.example"]


async def test_an_update_return_that_dropped_state_reauthorizes_once_never_twice(
    api: Api, installs_first: Exchanged
) -> None:
    http, ada, pid = await ready(api)
    await start_at_install(http, ada, pid)
    update = {"setup_action": "update", "installation_id": "1", "code": "code-ada"}
    first = await callback(http, ada, **update)
    assert urlsplit(first.headers["location"]).path == "/authorize"
    assert installs_first == []  # the code was discarded
    second = await callback(http, ada, **update)  # the cookie is a verify one now
    assert parse_qs(urlsplit(second.headers["location"]).query)["updated"] == ["1"]
    assert (installs_first, await accounts(http, ada, pid)) == ([], [])


async def test_nothing_installed_after_an_install_first_connect_never_hops_again(
    api: Api, installs_first: Exchanged
) -> None:
    http, ada, pid = await ready(api)
    state = await start_at_install(http, ada, pid)
    done = await callback(http, ada, state=state, code="code-none")
    assert error_of(done) == "not_installed"
    assert await accounts(http, ada, pid) == []
