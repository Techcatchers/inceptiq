"""Live mode's connect, refresh, health and resources against a synthetic Atlassian
(``fake.py``): no network, no real site, every token made up. Unit tests: no database;
core's token source is a stand-in."""

from urllib.parse import parse_qs, urlsplit

import httpx
import pytest
from iq_jira import oauth, plugin
from iq_jira.jira import JiraConfig, JiraCredentials
from pydantic import SecretStr

from inceptiq_sdk import AuthError, Connection, RateLimited
from plugins.jira.tests.fake import (
    ADMIN,
    CLIENT_ID,
    CLIENT_SECRET,
    CLOUD,
    SECOND,
    SITE_URL,
    FakeJira,
)

pytestmark = pytest.mark.anyio
CONFIG = JiraConfig(client_id=CLIENT_ID)
CREDENTIALS = JiraCredentials(client_secret=SecretStr(CLIENT_SECRET))
REDIRECT = "http://localhost:3000/api/integrations/jira/callback"
OLD_GRANT = {"read:jira-work", "offline_access"}
"""The scope set before ADR 0011 task 0's first live run added
``read:jira-user``: what a connection made then still holds."""
sdk_http = pytest.importorskip("inceptiq_sdk.http")


class Tokens:
    """Stands in for core's token source."""

    def __init__(self, jira: FakeJira) -> None:
        self._jira = jira
        self.current = self._issue()
        self.rejected: list[str] = []

    def _issue(self) -> SecretStr:
        return SecretStr(self._jira.issue().json()["access_token"])

    async def __call__(self, *, rejected: SecretStr | None = None) -> SecretStr:
        if rejected is not None:
            self.rejected.append(rejected.get_secret_value())
            self.current = self._issue()
        return self.current


async def connect(jira: FakeJira) -> tuple[Connection, Tokens]:
    tokens = Tokens(jira)
    connection = await plugin.connect(
        CONFIG.model_dump(), {"client_secret": SecretStr(CLIENT_SECRET)}, tokens=tokens
    )
    return connection, tokens


async def test_connect_starts_at_atlassians_consent_page() -> None:
    url = urlsplit(
        await plugin.begin_connect(
            CONFIG, CREDENTIALS, state="s-1", redirect_uri=REDIRECT
        )
    )
    assert (url.netloc, url.path) == ("auth.atlassian.com", "/authorize")
    assert parse_qs(url.query) == {
        "audience": ["api.atlassian.com"],
        "client_id": [CLIENT_ID],
        "scope": ["read:jira-work read:jira-user offline_access"],
        "redirect_uri": [REDIRECT],
        "state": ["s-1"],
        "response_type": ["code"],
        "prompt": ["consent"],
    }


async def test_finish_connect_names_the_user_and_every_granted_site(
    jira: FakeJira,
) -> None:
    jira.second_site = True
    result = await plugin.finish_connect(
        CONFIG, CREDENTIALS, params={"code": "code-ada"}, redirect_uri=REDIRECT
    )
    assert (result.external_id, result.account) == (ADMIN["accountId"], "Ada Admin")
    assert result.tenant == f"{SITE_URL}, https://kestrel-ops.atlassian.net"
    assert result.config == {}  # the site lives in each resource's ref
    assert result.scopes == ["offline_access", "read:jira-user", "read:jira-work"]
    assert result.tokens is not None  # an OAuth connect carries them
    assert result.tokens.refresh_token.get_secret_value().startswith("rt-jira-")
    assert ADMIN["emailAddress"] not in result.model_dump_json()
    (exchange,) = jira.token_calls("authorization_code")
    assert exchange["redirect_uri"] == REDIRECT
    with pytest.raises(AuthError, match="refused the code: 403"):
        await plugin.finish_connect(
            CONFIG, CREDENTIALS, params={"code": "nope"}, redirect_uri=REDIRECT
        )
    with pytest.raises(AuthError, match="no code"):
        await plugin.finish_connect(
            CONFIG, CREDENTIALS, params={}, redirect_uri=REDIRECT
        )


async def test_no_granted_site_refuses_the_connect(jira: FakeJira) -> None:
    jira.no_grant = True  # only the wiki site, which doesn't grant read:jira-work
    with pytest.raises(AuthError, match="isn't granted on any Jira site"):
        await plugin.finish_connect(
            CONFIG, CREDENTIALS, params={"code": "code-ada"}, redirect_uri=REDIRECT
        )


async def test_the_grant_covers_myself_which_the_work_scope_alone_doesnt(
    jira: FakeJira,
) -> None:
    """ADR 0011 task 0's first live run stopped here: ``myself`` is the one
    call that needs ``read:jira-user``, and the grant didn't ask for it."""
    assert "read:jira-user" in oauth.SCOPES
    jira.granted = OLD_GRANT
    with pytest.raises(AuthError, match="myself was refused: 401"):
        await plugin.finish_connect(
            CONFIG, CREDENTIALS, params={"code": "code-ada"}, redirect_uri=REDIRECT
        )
    jira.granted = set(oauth.SCOPES)
    result = await plugin.finish_connect(
        CONFIG, CREDENTIALS, params={"code": "code-ada"}, redirect_uri=REDIRECT
    )
    assert result.external_id == ADMIN["accountId"]


async def test_a_connection_made_under_the_old_grant_fails_its_health_check(
    jira: FakeJira,
) -> None:
    """A refresh returns the scopes the user granted, never new ones, so a connection
    made before this change can't read ``myself``: health refuses and core stores the
    connection as failed, which an admin clears by reconnecting. Its issue reads
    (``read:jira-work``) would still work, so only health catches it."""
    connection, tokens = await connect(jira)
    jira.granted = OLD_GRANT
    with pytest.raises(AuthError, match="myself was refused: 401"):
        await connection.health()
    assert tokens.rejected  # a fresh token first: the scope, not the token, is missing
    assert (await connection.resources())[0].ref.endswith("/REQ")  # reads still work
    await connection.aclose()


async def test_every_refresh_rotates_and_the_old_token_is_refused(
    jira: FakeJira,
) -> None:
    seed = jira.issue().json()["refresh_token"]
    rotated = await plugin.refresh_tokens(
        CONFIG, CREDENTIALS, refresh_token=SecretStr(seed)
    )
    assert rotated.refresh_token is not None
    assert rotated.refresh_token.get_secret_value() != seed
    with pytest.raises(AuthError, match="refused the refresh: 403"):
        await plugin.refresh_tokens(CONFIG, CREDENTIALS, refresh_token=SecretStr(seed))
    assert len(jira.token_calls("refresh_token")) == 2  # one attempt each, no retry


async def test_a_rate_limited_refresh_isnt_a_reconnect(
    jira: FakeJira, monkeypatch: pytest.MonkeyPatch
) -> None:
    def limited(request: httpx.Request) -> httpx.Response:
        return httpx.Response(429, headers={"Retry-After": "600"})

    monkeypatch.setattr(jira, "handle", limited)
    with pytest.raises(RateLimited):
        await plugin.refresh_tokens(CONFIG, CREDENTIALS, refresh_token=SecretStr("rt"))


async def test_health_and_resources_group_projects_by_site(jira: FakeJira) -> None:
    jira.second_site = True
    connection, _ = await connect(jira)
    assert (await connection.health()).ok
    found = await connection.resources()
    assert [r.ref for r in found] == [
        f"{CLOUD}/REQ",
        f"{CLOUD}/DISP",
        f"{SECOND}/REQ",  # the same key on another site: the sync refuses a clash
        f"{SECOND}/DISP",
    ]
    assert found[0].attrs == {
        "site_name": "kestrel-sandbox",
        "site_url": SITE_URL,
        "project_name": "Change Requests",
    }
    assert {r.method for r in jira.requests} == {"GET"}
    await connection.aclose()


async def test_health_fails_when_no_site_grants_us(jira: FakeJira) -> None:
    connection, _ = await connect(jira)
    jira.no_grant = True
    health = await connection.health()
    assert (health.ok, health.detail) == (
        False,
        "INCEPTIQ isn't granted on any Jira site",
    )


async def test_a_401_asks_once_for_a_new_token(jira: FakeJira) -> None:
    connection, tokens = await connect(jira)
    refused = tokens.current.get_secret_value()
    jira.access_tokens.discard(refused)
    assert (await connection.health()).ok
    assert tokens.rejected == [refused]


async def test_a_429_waits_for_retry_after_then_past_its_retries_is_rate_limited(
    jira: FakeJira, monkeypatch: pytest.MonkeyPatch
) -> None:
    waits: list[float] = []

    async def sleep(seconds: float) -> None:
        waits.append(seconds)

    monkeypatch.setattr(sdk_http, "_sleep", sleep)
    connection, _ = await connect(jira)
    jira.limited = 1
    assert (await connection.health()).ok
    assert waits == [1.0]
    jira.limited = 10
    with pytest.raises(RateLimited):
        await connection.health()
