"""Live mode against a synthetic GitHub (``fake.py``): org ``kestrel-co``, no network,
no real app, every token made up. Unit tests: no database; core's token source is a
stand-in that hands out the fake's tokens."""

import base64
from urllib.parse import parse_qs, urlsplit

import httpx
import pytest
from iq_github import plugin
from iq_github.github import GithubConfig, GithubCredentials
from pydantic import SecretStr

from inceptiq_sdk import (
    AuthError,
    Connection,
    ModeNotSupported,
    Scope,
    UpstreamError,
)
from plugins.github.tests.fake import (
    APP_SLUG,
    CLIENT_ID,
    CLIENT_SECRET,
    HEAD_SHA,
    USER,
    FakeGithub,
)

pytestmark = pytest.mark.anyio
CONFIG = GithubConfig(app_slug=APP_SLUG, client_id=CLIENT_ID)
CREDENTIALS = GithubCredentials(client_secret=SecretStr(CLIENT_SECRET))
REDIRECT = "http://localhost:3000/api/integrations/github/callback"


class Tokens:
    """Stands in for core's token source: the current token, and a new one from the
    fake when told the last was rejected."""

    def __init__(self, github: FakeGithub) -> None:
        self._github = github
        self.current = SecretStr(str(github.issue()["access_token"]))
        self.rejected: list[str] = []

    async def __call__(self, *, rejected: SecretStr | None = None) -> SecretStr:
        if rejected is not None:
            self.rejected.append(rejected.get_secret_value())
            self.current = SecretStr(str(self._github.issue()["access_token"]))
        return self.current


async def connect(github: FakeGithub) -> tuple[Connection, Tokens]:
    tokens = Tokens(github)
    connection = await plugin.connect(
        {"app_slug": APP_SLUG, "client_id": CLIENT_ID},
        {"client_secret": SecretStr(CLIENT_SECRET)},
        tokens=tokens,
    )
    return connection, tokens


async def finish(github: FakeGithub, **params: str):
    return await plugin.finish_connect(
        CONFIG,
        CREDENTIALS,
        params={"code": "code-ada", **params},
        redirect_uri=REDIRECT,
    )


async def test_connect_starts_at_install_and_authorizes_when_core_asks() -> None:
    """Every connect starts at the install page, where the user picks repos; core asks
    for authorize only after an install return that carried no code."""
    assert plugin.connect_starts_at_install is True
    authorize = urlsplit(
        await plugin.begin_connect(
            CONFIG, CREDENTIALS, state="s-1", redirect_uri=REDIRECT
        )
    )
    assert (authorize.netloc, authorize.path) == (
        "github.com",
        "/login/oauth/authorize",
    )
    assert parse_qs(authorize.query) == {
        "client_id": [CLIENT_ID],
        "redirect_uri": [REDIRECT],
        "state": ["s-1"],
    }
    install = await plugin.begin_connect(
        CONFIG, CREDENTIALS, state="s-2", redirect_uri=REDIRECT, install=True
    )
    assert install == f"https://github.com/apps/{APP_SLUG}/installations/new?state=s-2"


async def test_finish_connect_exchanges_once_and_returns_the_users_grant(
    github: FakeGithub,
) -> None:
    result = await finish(github, installation_id="81234567")
    assert result is not None
    assert (result.external_id, result.account) == (str(USER["id"]), USER["login"])
    assert result.config == {}
    assert (
        result.tenant == "kestrel-co, kestrel-labs"
    )  # every account it is installed on
    assert result.scopes == ["contents:read", "metadata:read"]
    assert result.manage_url == f"https://github.com/apps/{APP_SLUG}/installations/new"
    assert result.tokens is not None  # an OAuth connect carries them
    assert result.tokens.expires_in == 28800
    assert result.tokens.refresh_expires_in == 15897600
    assert result.tokens.refresh_token is not None
    (exchange,) = github.token_calls()
    assert exchange["redirect_uri"] == REDIRECT
    with pytest.raises(AuthError, match="refused the authorization code"):
        await finish(github)  # the code is spent; the exchange is tried once
    assert len(github.token_calls()) == 2


async def test_a_suspended_installation_is_not_named_as_the_tenant(
    github: FakeGithub,
) -> None:
    github.installations[1] = {
        **github.installations[1],
        "suspended_at": "2026-11-01T00:00:00Z",
    }
    result = await finish(github, installation_id="81234567")
    assert result is not None
    assert result.tenant == "kestrel-co"


async def test_nothing_installed_is_none_so_core_sends_the_user_to_install(
    github: FakeGithub,
) -> None:
    github.installations = []
    assert await finish(github) is None


async def test_a_spoofed_installation_id_is_refused(github: FakeGithub) -> None:
    with pytest.raises(AuthError, match="isn't one this user can reach"):
        await finish(github, installation_id="99999999")


async def test_a_token_that_never_expires_is_refused(github: FakeGithub) -> None:
    """The app has "Expire user authorization tokens" off (G1): we don't store it."""
    github.send_refresh_token = False
    with pytest.raises(AuthError, match="no refresh token"):
        await finish(github)


async def test_a_refresh_rotates_and_a_dead_refresh_token_is_an_auth_error(
    github: FakeGithub,
) -> None:
    first = github.issue()
    fresh = await plugin.refresh_tokens(
        CONFIG, CREDENTIALS, refresh_token=SecretStr(str(first["refresh_token"]))
    )
    assert fresh.refresh_token is not None
    assert fresh.refresh_token.get_secret_value() != first["refresh_token"]
    with pytest.raises(AuthError, match="refused the refresh token"):  # rotated (G2)
        await plugin.refresh_tokens(
            CONFIG, CREDENTIALS, refresh_token=SecretStr(str(first["refresh_token"]))
        )


async def test_health_resources_and_export_read_with_the_users_token(
    github: FakeGithub,
) -> None:
    connection, _ = await connect(github)
    health = await connection.health()
    assert (health.ok, health.detail) == (True, "installed on 2 accounts")
    refs = [resource.ref for resource in await connection.resources()]
    assert refs == ["kestrel-co/erpnext", "kestrel-co/frappe", "kestrel-labs/handbook"]
    batch = await connection.export_config(Scope(resources=["kestrel-labs/handbook"]))
    assert [node.ref for node in batch.nodes] == ["kestrel-labs/handbook"]
    api = [r for r in github.requests if r.url.host == "api.github.com"]
    assert {r.method for r in api} == {"GET"}
    await connection.aclose()


async def test_health_fails_when_nothing_reachable_is_installed_or_active(
    github: FakeGithub,
) -> None:
    connection, _ = await connect(github)
    github.installations[0]["suspended_at"] = "2026-11-12T08:59:00Z"
    assert (await connection.health()).detail == "installed on 1 account"
    for installation in github.installations:
        installation["suspended_at"] = "2026-11-12T08:59:00Z"
    assert (await connection.health()).detail == "suspended on GitHub"
    github.installations = []
    health = await connection.health()
    assert (health.ok, health.detail.startswith("removed")) == (False, True)
    await connection.aclose()


async def test_a_401_asks_once_for_a_new_token_and_retries_once(
    github: FakeGithub,
) -> None:
    connection, tokens = await connect(github)
    refused = tokens.current.get_secret_value()
    github.revoked.add(refused)
    assert (await connection.health()).ok
    assert tokens.rejected == [refused]
    github.refuse_api = True
    with pytest.raises(AuthError):
        await connection.health()
    assert len(tokens.rejected) == 2  # once more per call, never in a loop
    await connection.aclose()


async def test_payload_drift_is_an_upstream_error_that_shows_no_input(
    github: FakeGithub,
) -> None:
    connection, _ = await connect(github)
    github.installations = [{"id": "not-a-number", "account": "s3cret"}]
    with pytest.raises(
        UpstreamError, match="unexpected installations payload"
    ) as caught:
        await connection.health()
    assert "s3cret" not in str(caught.value)
    assert caught.value.__cause__ is None
    await connection.aclose()


async def test_checkout_is_the_default_branch_head_with_the_token_in_the_header_only(
    github: FakeGithub,
) -> None:
    connection, tokens = await connect(github)
    refused = tokens.current.get_secret_value()
    github.revoked.add(refused)  # the first call refreshes: git gets the new token
    found = await connection.checkout("kestrel-co/erpnext")
    token = tokens.current.get_secret_value()
    assert token != refused
    assert (found.clone_url, found.sha) == (
        "https://github.com/kestrel-co/erpnext.git",
        HEAD_SHA,
    )
    basic = base64.b64encode(f"x-access-token:{token}".encode()).decode()
    assert found.auth_header.get_secret_value() == f"Authorization: Basic {basic}"
    assert found.owners_paths == [".github/CODEOWNERS", "CODEOWNERS", "docs/CODEOWNERS"]
    assert found.noreply_domain == "users.noreply.github.com"
    assert (found.provenance.source_system, found.provenance.source_version) == (
        "github",
        HEAD_SHA,
    )
    shown = f"{found!r} {found} {found.model_dump_json()}"
    assert token not in shown
    assert basic not in shown
    paths = [r.url.path for r in github.requests]
    assert paths[-1] == "/repos/kestrel-co/erpnext/branches/develop"
    assert all(token not in str(r.url) for r in github.requests)
    await connection.aclose()


async def test_a_refused_checkout_names_no_token(github: FakeGithub) -> None:
    connection, tokens = await connect(github)
    github.refuse_api = True
    with pytest.raises(AuthError) as caught:
        await connection.checkout("kestrel-co/erpnext")
    assert tokens.current.get_secret_value() not in str(caught.value)
    assert all(t not in str(caught.value) for t in tokens.rejected)
    await connection.aclose()


async def test_a_recorded_connection_has_nothing_to_clone() -> None:
    connection = await plugin.connect(
        {"app_slug": APP_SLUG, "client_id": CLIENT_ID, "mode": "recorded"}, {}
    )
    with pytest.raises(ModeNotSupported):
        await connection.checkout("kestrel-co/erpnext")


async def test_checkout_branch_with_slash_is_url_encoded(github: FakeGithub) -> None:
    """A default_branch containing '/' is percent-encoded in the raw request path.
    The plugin calls quote(branch, safe='') so 'feature/v2' encodes the slash.
    httpx decodes '%2F' back in url.path so the fake still serves it; the encoding
    is verified on raw_path (the wire form)."""
    connection, _ = await connect(github)
    # Change the fake's repo to a branch name containing a slash.
    for repo in github.repos[81234567]:
        if repo["full_name"] == "kestrel-co/erpnext":
            repo["default_branch"] = "feature/v2"
    await connection.checkout("kestrel-co/erpnext")
    branch_requests = [r for r in github.requests if b"/branches/" in r.url.raw_path]
    assert branch_requests, "no branch request was made"
    # The raw wire path has the slash percent-encoded.
    assert branch_requests[-1].url.raw_path.endswith(b"/branches/feature%2Fv2")
    await connection.aclose()


async def test_checkout_404_on_branch_raises_upstream_error_without_token(
    github: FakeGithub,
) -> None:
    """A 404 on the branch endpoint raises UpstreamError and the message never
    contains the token."""
    connection, tokens = await connect(github)
    # Patch the fake so the branch endpoint returns 404 while the repo endpoint still works.
    real_api = github._api  # the bound method

    def api_with_missing_branch(request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith("/branches/develop"):
            return httpx.Response(404, json={"message": "Not Found"})
        return real_api(request)

    github._api = api_with_missing_branch
    with pytest.raises(UpstreamError, match="404") as caught:
        await connection.checkout("kestrel-co/erpnext")
    token = tokens.current.get_secret_value()
    assert token not in str(caught.value)
    assert all(t not in str(caught.value) for t in tokens.rejected)
    await connection.aclose()


SHA = "0123456789abcdef0123456789abcdef01234567"


@pytest.mark.parametrize(
    ("path", "start", "end", "want"),
    [
        ("app/rates.py", 9, 13, "app/rates.py#L9-L13"),
        ("app/rates.py", 9, 9, "app/rates.py#L9"),
        ("app/rates.py", 9, None, "app/rates.py#L9"),
        ("app/rates.py", None, None, "app/rates.py"),
        ("docs/sales plan #2.md", 1, 4, "docs/sales%20plan%20%232.md#L1-L4"),
    ],
)
def test_line_url_links_the_file_at_the_commit(
    path: str, start: int | None, end: int | None, want: str
) -> None:
    got = plugin.line_url("acme/billing", SHA, path, start, end)
    assert got == f"https://github.com/acme/billing/blob/{SHA}/{want}"


@pytest.mark.parametrize(
    ("ref", "sha"),
    [("acme", SHA), ("acme/a/b", SHA), ("acme/billing", "HEAD"), ("/billing", SHA)],
)
def test_line_url_is_none_when_it_cannot_link(ref: str, sha: str) -> None:
    assert plugin.line_url(ref, sha, "app/rates.py", 1, 2) is None
