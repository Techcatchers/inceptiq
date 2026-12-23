"""The Microsoft sign-in (ADR 0019 §3) against a synthetic Entra and Azure DevOps
(``fake.py``): the authorize URL, one exchange, the rotating refresh, the profile and
its organizations. Unit tests: no database, no network."""

from urllib.parse import parse_qs, urlsplit

import pytest
from iq_azure_devops import plugin
from iq_azure_devops.azure_devops import AzureDevopsConfig, AzureDevopsCredentials
from pydantic import SecretStr

from inceptiq_sdk import AuthError
from plugins.azure_devops.tests.fake import (
    CLIENT_ID,
    CLIENT_SECRET,
    PROFILE,
    FakeAzureDevops,
)

pytestmark = pytest.mark.anyio
CONFIG = AzureDevopsConfig(client_id=CLIENT_ID)
CREDENTIALS = AzureDevopsCredentials(client_secret=SecretStr(CLIENT_SECRET))
REDIRECT = "http://localhost:3000/api/integrations/azure_devops/callback"
ADO = "499b84ac-1321-427f-aa17-267ca6975798"
TENANT_ID = "11111111-0000-4000-8000-00000000abcd"


async def finish(**params: str):
    return await plugin.finish_connect(
        CONFIG,
        CREDENTIALS,
        params={"code": "code-ada", **params},
        redirect_uri=REDIRECT,
    )


@pytest.mark.parametrize("tenant", ["organizations", TENANT_ID])
async def test_the_authorize_url_asks_for_read_only_scopes(tenant: str) -> None:
    assert plugin.connect_starts_at_install is False
    config = AzureDevopsConfig(client_id=CLIENT_ID, sign_in_tenant=tenant)
    url = urlsplit(
        await plugin.begin_connect(
            config, CREDENTIALS, state="s-1", redirect_uri=REDIRECT
        )
    )
    assert (url.netloc, url.path) == (
        "login.microsoftonline.com",
        f"/{tenant}/oauth2/v2.0/authorize",
    )
    assert parse_qs(url.query) == {
        "client_id": [CLIENT_ID],
        "response_type": ["code"],
        "response_mode": ["query"],
        "redirect_uri": [REDIRECT],
        "state": ["s-1"],
        "scope": [f"{ADO}/vso.code {ADO}/vso.profile offline_access"],
        "prompt": ["select_account"],
    }


async def test_finish_exchanges_once_and_names_every_org(ado: FakeAzureDevops) -> None:
    result = await finish()
    assert result is not None
    assert (result.external_id, result.account) == (
        PROFILE["id"],
        PROFILE["emailAddress"],
    )
    assert result.tenant == "contoso-guest, kestrel-co, kestrel-labs"
    assert result.scopes == [f"{ADO}/vso.code", f"{ADO}/vso.profile"]
    assert result.manage_url == "https://myapplications.microsoft.com/"
    assert result.config == {}  # an OAuth row clears the PAT route's organization
    assert result.tokens is not None
    assert result.tokens.refresh_expires_in is None  # Entra sends none
    (exchange,) = ado.token_calls()
    assert (exchange["grant_type"], exchange["redirect_uri"]) == (
        "authorization_code",
        REDIRECT,
    )
    with pytest.raises(AuthError, match="refused the authorization code"):
        await finish()  # the code is spent; tried once
    assert len(ado.token_calls()) == 2


async def test_no_code_no_refresh_token_or_no_org_is_an_auth_error(
    ado: FakeAzureDevops,
) -> None:
    with pytest.raises(AuthError, match="no code"):
        await plugin.finish_connect(
            CONFIG,
            CREDENTIALS,
            params={"error": "access_denied"},
            redirect_uri=REDIRECT,
        )
    ado.send_refresh_token = False
    with pytest.raises(AuthError, match="no refresh token"):
        await finish()
    ado.send_refresh_token = True
    ado.codes.add("code-ada")
    ado.member_of = []
    with pytest.raises(AuthError, match="no Azure DevOps organization"):
        await finish()


async def test_a_refresh_rotates_and_a_dead_one_is_an_auth_error(
    ado: FakeAzureDevops,
) -> None:
    first = ado.issue()
    old = SecretStr(str(first["refresh_token"]))
    fresh = await plugin.refresh_tokens(CONFIG, CREDENTIALS, refresh_token=old)
    assert fresh.refresh_token is not None
    assert fresh.refresh_token.get_secret_value() != old.get_secret_value()
    (call,) = ado.token_calls()
    assert call["grant_type"] == "refresh_token"
    with pytest.raises(AuthError, match="refused the refresh token") as caught:
        await plugin.refresh_tokens(CONFIG, CREDENTIALS, refresh_token=old)
    assert old.get_secret_value() not in str(caught.value)


async def test_a_wrong_client_secret_is_refused(ado: FakeAzureDevops) -> None:
    wrong = AzureDevopsCredentials(client_secret=SecretStr("not-ours"))
    with pytest.raises(AuthError):
        await plugin.finish_connect(
            CONFIG, wrong, params={"code": "code-ada"}, redirect_uri=REDIRECT
        )


async def test_the_sign_in_posts_only_to_entra_and_reads_only_by_get(
    ado: FakeAzureDevops,
) -> None:
    await finish()
    posts = {(r.url.host, r.url.path) for r in ado.requests if r.method == "POST"}
    assert posts == {("login.microsoftonline.com", "/organizations/oauth2/v2.0/token")}
    hosts = {r.url.host for r in ado.requests if r.method == "GET"}
    assert hosts == {"app.vssps.visualstudio.com"}
