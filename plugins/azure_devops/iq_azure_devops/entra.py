"""Microsoft Entra ID's v2.0 endpoints for the sign-in (ADR 0019 §3): the authorize URL,
the code exchange and the refresh. Both POSTs are forms to one endpoint, through the
SDK's ``token_client`` (one attempt). This is the plugin's only non-GET request, and it
goes to the identity platform, never to Azure DevOps.

Entra refuses a code or refresh token with 400 or 401 (``invalid_grant``,
``invalid_client``), which is ``AuthError``. It rotates refresh tokens and sends no
refresh expiry. Tokens are ``SecretStr`` throughout.
"""

from urllib.parse import urlencode

from pydantic import BaseModel, ConfigDict, PositiveInt, SecretStr

from inceptiq_sdk import AuthError, Grant, TokenSet, granted
from inceptiq_sdk.http import HttpClient, token_client

LOGIN_URL = "https://login.microsoftonline.com"
RESOURCE = "499b84ac-1321-427f-aa17-267ca6975798"
"""Azure DevOps' resource ID in Entra."""
SCOPE = f"{RESOURCE}/vso.code {RESOURCE}/vso.profile offline_access"
"""Code (Read) and Profile (Read): read-only by the grant."""
REFUSED = frozenset({400, 401})


class _Answer(BaseModel):
    model_config = ConfigDict(hide_input_in_errors=True)

    access_token: SecretStr | None = None
    expires_in: PositiveInt | None = None
    refresh_token: SecretStr | None = None
    scope: str = ""
    error: str | None = None


def authorize_url(tenant: str, client_id: str, *, state: str, redirect_uri: str) -> str:
    """``prompt=select_account``, so a reconnect can switch accounts."""
    query = {
        "client_id": client_id,
        "response_type": "code",
        "response_mode": "query",
        "redirect_uri": redirect_uri,
        "state": state,
        "scope": SCOPE,
        "prompt": "select_account",
    }
    return f"{LOGIN_URL}/{tenant}/oauth2/v2.0/authorize?{urlencode(query)}"


def client() -> HttpClient:
    """login.microsoftonline.com, for the token endpoint."""
    return token_client(
        LOGIN_URL, headers={"Accept": "application/json", "User-Agent": "INCEPTIQ"}
    )


async def _token(
    web: HttpClient, tenant: str, form: dict[str, str], what: str
) -> tuple[TokenSet, list[str]]:
    """POST the token endpoint: the tokens, and the scopes Entra granted.

    Raises:
        AuthError: Entra refused it.
    """
    path = f"/{tenant}/oauth2/v2.0/token"
    response = await web.request("POST", path, form=form, accept=REFUSED)
    answer = response.model(_Answer, what)
    if response.status in REFUSED or answer.error or answer.access_token is None:
        msg = f"Microsoft refused the {what}"
        raise AuthError(msg)
    if answer.expires_in is None:
        msg = f"Microsoft sent the {what}'s token with no expiry"
        raise AuthError(msg)
    tokens = TokenSet(
        access_token=answer.access_token,
        expires_in=answer.expires_in,
        refresh_token=answer.refresh_token,
    )
    return tokens, sorted(answer.scope.split())


async def exchange_code(
    web: HttpClient,
    tenant: str,
    client_id: str,
    client_secret: SecretStr,
    *,
    code: str,
    redirect_uri: str,
) -> tuple[Grant, list[str]]:
    """Swap the callback's ``code`` for the user's tokens, once.

    Raises:
        AuthError: Refused, or no refresh token came back.
    """
    form = {
        "client_id": client_id,
        "client_secret": client_secret.get_secret_value(),
        "grant_type": "authorization_code",
        "code": code,
        "redirect_uri": redirect_uri,
        "scope": SCOPE,
    }
    tokens, scopes = await _token(web, tenant, form, "authorization code")
    return granted(tokens), scopes


async def refresh(
    web: HttpClient,
    tenant: str,
    client_id: str,
    client_secret: SecretStr,
    *,
    refresh_token: SecretStr,
) -> TokenSet:
    """One refresh. Entra rotates the refresh token: the new one is returned.

    Raises:
        AuthError: Refused: reconnect.
    """
    form = {
        "client_id": client_id,
        "client_secret": client_secret.get_secret_value(),
        "grant_type": "refresh_token",
        "refresh_token": refresh_token.get_secret_value(),
        "scope": SCOPE,
    }
    return (await _token(web, tenant, form, "refresh token"))[0]
