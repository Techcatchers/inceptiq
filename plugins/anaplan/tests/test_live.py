"""Live mode against a synthetic Anaplan (``fake.py``): no network, no real tenant,
every token made up. Unit tests: no database; core's token source is a stand-in."""

from urllib.parse import parse_qs, urlsplit

import httpx
import pytest
from iq_anaplan import plugin
from iq_anaplan.anaplan import AnaplanConfig, AnaplanCredentials
from pydantic import SecretStr

from inceptiq_sdk import AuthError, Connection, RateLimited, Scope
from plugins.anaplan.tests.fake import (
    API_URL,
    APP_URL,
    CLIENT_ID,
    CLIENT_SECRET,
    CUSTOMER_ID,
    EMAIL,
    USER_ID,
    WORKSPACE_ID,
    FakeAnaplan,
)

pytestmark = pytest.mark.anyio
CONFIG = AnaplanConfig(app_url=APP_URL, api_url=API_URL, client_id=CLIENT_ID)
CREDENTIALS = AnaplanCredentials(client_secret=SecretStr(CLIENT_SECRET))
REDIRECT = "http://localhost:3000/api/integrations/anaplan/callback"


class Tokens:
    """Stands in for core's token source."""

    def __init__(self, anaplan: FakeAnaplan) -> None:
        self._anaplan = anaplan
        self.current = self._issue()
        self.rejected: list[str] = []

    def _issue(self) -> SecretStr:
        body = self._anaplan.issue().json()
        return SecretStr(body["access_token"])

    async def __call__(self, *, rejected: SecretStr | None = None) -> SecretStr:
        if rejected is not None:
            self.rejected.append(rejected.get_secret_value())
            self.current = self._issue()
        return self.current


async def connect(anaplan: FakeAnaplan) -> tuple[Connection, Tokens]:
    tokens = Tokens(anaplan)
    connection = await plugin.connect(
        CONFIG.model_dump(), {"client_secret": SecretStr(CLIENT_SECRET)}, tokens=tokens
    )
    return connection, tokens


async def test_connect_starts_at_the_regions_authorize_page() -> None:
    url = urlsplit(
        await plugin.begin_connect(
            CONFIG, CREDENTIALS, state="s-1", redirect_uri=REDIRECT
        )
    )
    assert (url.netloc, url.path) == ("us1a.app.anaplan.com", "/auth/authorize")
    assert parse_qs(url.query) == {
        "response_type": ["code"],
        "client_id": [CLIENT_ID],
        "redirect_uri": [REDIRECT],
        "scope": ["openid profile email offline_access"],
        "state": ["s-1"],
    }


async def test_finish_connect_is_the_authorizing_user_in_their_tenant(
    anaplan: FakeAnaplan,
) -> None:
    result = await plugin.finish_connect(
        CONFIG, CREDENTIALS, params={"code": "code-ada"}, redirect_uri=REDIRECT
    )
    assert (result.external_id, result.account) == (USER_ID, EMAIL)
    assert result.config == {"customer_id": CUSTOMER_ID}
    assert result.tokens is not None  # an OAuth connect carries them
    assert result.tokens.expires_in == 2100
    assert result.tokens.refresh_token is not None
    (exchange,) = anaplan.token_calls("authorization_code")
    assert exchange["redirect_uri"] == REDIRECT
    with pytest.raises(AuthError, match="refused the code"):
        await plugin.finish_connect(
            CONFIG, CREDENTIALS, params={"code": "nope"}, redirect_uri=REDIRECT
        )


async def test_a_refresh_rotates_or_keeps_and_a_refusal_is_an_auth_error(
    anaplan: FakeAnaplan,
) -> None:
    seed = anaplan.issue().json()["refresh_token"]
    rotated = await plugin.refresh_tokens(
        CONFIG, CREDENTIALS, refresh_token=SecretStr(seed)
    )
    assert rotated.refresh_token is not None
    with pytest.raises(AuthError, match="refused: 400"):  # single use
        await plugin.refresh_tokens(CONFIG, CREDENTIALS, refresh_token=SecretStr(seed))
    anaplan.rotating = False
    kept = await plugin.refresh_tokens(
        CONFIG, CREDENTIALS, refresh_token=rotated.refresh_token
    )
    assert kept.refresh_token is None  # non-rotatable: core keeps the stored one (A4)


async def test_a_rate_limited_refresh_isnt_a_reconnect(
    anaplan: FakeAnaplan, monkeypatch: pytest.MonkeyPatch
) -> None:
    def limited(request: httpx.Request) -> httpx.Response:
        return httpx.Response(429, headers={"Retry-After": "600"})

    monkeypatch.setattr(anaplan, "handle", limited)
    with pytest.raises(RateLimited):
        await plugin.refresh_tokens(CONFIG, CREDENTIALS, refresh_token=SecretStr("rt"))


async def test_health_resources_and_export_read_only_with_the_users_token(
    anaplan: FakeAnaplan,
) -> None:
    connection, _ = await connect(anaplan)
    assert (await connection.health()).ok
    refs = [resource.ref for resource in await connection.resources()]
    assert (
        len(refs) == 6
    )  # five IQ models and one that isn't ours, listed for the picker
    assert all(ref.startswith(f"{WORKSPACE_ID}/") for ref in refs)
    batch = await connection.export_config(Scope(resources=refs[:1]))
    assert batch.nodes[0].kind == "model"
    api = [r for r in anaplan.requests if r.url.host == "api.anaplan.com"]
    assert {r.method for r in api} == {"GET"}
    await connection.aclose()


async def test_a_401_asks_once_for_a_new_token(anaplan: FakeAnaplan) -> None:
    connection, tokens = await connect(anaplan)
    refused = tokens.current.get_secret_value()
    anaplan.access_tokens.discard(refused)
    assert (await connection.health()).ok
    assert tokens.rejected == [refused]
    await connection.aclose()
