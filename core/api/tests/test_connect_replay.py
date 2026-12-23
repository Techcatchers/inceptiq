"""Replayed cookie: once the cookie is spent its nonce is exhausted because the
system's code is single-use.  After a successful exchange, restoring the cookie and
re-submitting the same callback returns ``error=unverified`` and stores nothing new
(ADR 0002 §4).

Requires Postgres (``pytest.mark.integration``).
"""

from collections.abc import Mapping
from importlib.metadata import EntryPoint
from urllib.parse import parse_qs, urlsplit

import pytest
from httpx import AsyncClient, Response

from core.api.tests.conftest import Api, bearer
from core.integrations import Registry
from inceptiq_sdk import AuthError, ConnectResult

pytestmark = [pytest.mark.anyio, pytest.mark.integration]

ORG = {"slug": "kestrel", "name": "Kestrel Co"}
BACK = "http://localhost:3000/integrations/"


def _exchanged_spy(monkeypatch: pytest.MonkeyPatch) -> list[dict[str, str]]:
    """Record every params dict passed to Registry.finish_connect and honour the
    toy plugin's one-time code semantics: the second call with the same code
    raises AuthError, as a real system would."""
    calls: list[dict[str, str]] = []
    honest = Registry.finish_connect

    async def spy(
        self: Registry,
        plugin_id: str,
        *,
        params: Mapping[str, str],
        redirect_uri: str,
    ) -> ConnectResult | None:
        snapshot = dict(params)
        calls.append(snapshot)
        if calls.count(snapshot) > 1:
            raise AuthError("code already used")
        return await honest(self, plugin_id, params=params, redirect_uri=redirect_uri)

    monkeypatch.setattr(Registry, "finish_connect", spy)
    monkeypatch.setenv("IQ_PLUGINS_ENABLED", '["toy"]')
    monkeypatch.setenv("IQ_PLUGIN_TOY_API_KEY", "k-test")
    return calls


def _error_of(response: Response) -> str | None:
    location = urlsplit(response.headers["location"])
    assert f"{location.scheme}://{location.netloc}{location.path}" == BACK
    return parse_qs(location.query).get("error", [None])[0]


async def _ready(api: Api) -> tuple[AsyncClient, dict[str, str], str]:
    http = await api()
    ada = await bearer(http, "ada")
    assert (await http.put("/api/org", json=ORG, headers=ada)).status_code == 200
    created = await http.post("/api/projects", json={"name": "Comp"}, headers=ada)
    return http, ada, str(created.json()["id"])


async def _start(http: AsyncClient, ada: dict[str, str], pid: str) -> tuple[str, str]:
    """Connect: returns (state, raw cookie value) and sets the cookie jar."""
    response = await http.post(
        f"/api/projects/{pid}/integrations/toy/connect", headers=ada
    )
    assert response.status_code == 200
    url = urlsplit(str(response.json()["redirect_url"]))
    state = parse_qs(url.query)["state"][0]
    nonce_cookie = http.cookies.get("iq_connect", path="/api/integrations") or ""
    return state, nonce_cookie


async def test_a_replayed_cookie_returns_unverified_on_second_call(
    api: Api,
    toy_entry_point: EntryPoint,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """After a successful exchange the code is consumed.  Restoring the original
    nonce cookie and replaying the same callback must return error=unverified,
    never error=state (which would mean the state check failed — a weaker result).
    """
    calls = _exchanged_spy(monkeypatch)
    http, ada, pid = await _ready(api)
    state, saved_cookie = await _start(http, ada, pid)

    # First call — succeeds.
    first = await http.get(
        "/api/integrations/toy/callback",
        params={
            "state": state,
            "code": "code-ada",
        },
        headers=ada,
    )
    assert first.status_code == 302
    assert _error_of(first) is None, f"first callback failed: {_error_of(first)}"

    # The cookie must be cleared after a successful exchange.
    assert http.cookies.get("iq_connect", path="/api/integrations") in (None, "")

    # Replay: restore the nonce cookie and use the same state+code.
    http.cookies.set("iq_connect", saved_cookie, path="/api/integrations")
    second = await http.get(
        "/api/integrations/toy/callback",
        params={
            "state": state,
            "code": "code-ada",
        },
        headers=ada,
    )
    assert second.status_code == 302
    # The exhausted code means finish_connect raises AuthError → error=unverified.
    # Must NOT be None (meaning it stored something) or "state" (meaning the state
    # check didn't even try the exchange).
    second_error = _error_of(second)
    assert second_error == "unverified", (
        f"Expected error=unverified on replay, got error={second_error!r}. "
        "If this is 'state', the nonce was invalidated server-side before "
        "the code could be attempted — which would also be acceptable "
        "but is not the current design."
    )
    # Both attempts went through the spy; the second raised AuthError.
    assert len(calls) == 2


async def test_code_is_not_in_the_redirect_url_after_a_successful_callback(
    api: Api,
    toy_entry_point: EntryPoint,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """ADR 0002 §5: the OAuth code must never appear in the redirect URL the
    callback issues, so it can't be logged by a reverse proxy or end up in
    browser history."""
    _exchanged_spy(monkeypatch)
    http, ada, pid = await _ready(api)
    state, _ = await _start(http, ada, pid)
    code = "code-ada"
    response = await http.get(
        "/api/integrations/toy/callback",
        params={
            "state": state,
            "code": code,
        },
        headers=ada,
    )
    assert response.status_code == 302
    location = response.headers["location"]
    assert _error_of(response) is None
    assert code not in location, (
        f"OAuth code leaked into the redirect URL: {location!r}"
    )
