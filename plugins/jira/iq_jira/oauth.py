"""Atlassian's OAuth 2.0 (3LO) endpoints (ADR 0011 §1): the authorize URL, the code
exchange and the refresh, JSON bodies on ``auth.atlassian.com``.

**Every refresh rotates:** it returns a new refresh token and disables the old one
(after a 10-minute reuse interval), so the new one goes back to core in the
``TokenSet``. Each call goes through the SDK's ``token_client`` (one attempt). Any 4xx
but a 429 means "reconnect".
"""

from urllib.parse import urlencode

from pydantic import BaseModel, ConfigDict, JsonValue, PositiveInt, SecretStr

from inceptiq_sdk import AuthError, Grant, TokenSet, granted
from inceptiq_sdk.http import HttpClient

AUTH_URL = "https://auth.atlassian.com"
SCOPES = ("read:jira-work", "read:jira-user", "offline_access")
"""The classic scopes the app asks for, one per thing we read:

- ``read:jira-work``: the projects, the issues, their comments and changelogs;
- ``read:jira-user``: ``myself`` alone, which names the connecting user. Atlassian
  answers it 401 under ``read:jira-work`` (ADR 0011 task 0, 26 Nov);
- ``offline_access``: the refresh token.

The app's own permissions in Atlassian's developer console must list the same scopes,
or ``/authorize`` refuses the request.
"""
TOKEN_PATH = "/oauth/token"  # noqa: S105 - a URL path, not a secret
ACCESS_TOKEN_S = 3600
"""An access token lasts an hour; used when the reply doesn't say."""
_REFUSED = frozenset(range(400, 500)) - {429}


def authorize_url(client_id: str, *, redirect_uri: str, state: str) -> str:
    query = {
        "audience": "api.atlassian.com",
        "client_id": client_id,
        "scope": " ".join(SCOPES),
        "redirect_uri": redirect_uri,
        "state": state,
        "response_type": "code",
        "prompt": "consent",
    }
    return f"{AUTH_URL}/authorize?{urlencode(query)}"


class _Tokens(BaseModel):
    """The token endpoint's answer."""

    model_config = ConfigDict(hide_input_in_errors=True)

    access_token: SecretStr
    refresh_token: SecretStr | None = None
    expires_in: PositiveInt = ACCESS_TOKEN_S
    scope: str | None = None


def _set(tokens: _Tokens) -> TokenSet:
    """Atlassian states no refresh-token lifetime in the reply (it ends after 90 idle
    days), so none is stored."""
    return TokenSet(
        access_token=tokens.access_token,
        expires_in=tokens.expires_in,
        refresh_token=tokens.refresh_token,
    )


async def _post(oauth: HttpClient, body: dict[str, JsonValue], what: str) -> _Tokens:
    response = await oauth.request("POST", TOKEN_PATH, json=body, accept=_REFUSED)
    if response.status in _REFUSED:
        msg = f"Atlassian refused the {what}: {response.status}"
        raise AuthError(msg)
    return response.model(_Tokens, "token")


async def exchange_code(
    oauth: HttpClient,
    client_id: str,
    client_secret: SecretStr,
    *,
    code: str,
    redirect_uri: str,
) -> tuple[Grant, str | None]:
    """Swap the callback's ``code`` for tokens; also returns the granted scope.

    Raises:
        AuthError: Atlassian refused it, or sent no refresh token (``granted``: the
            app must ask for ``offline_access``).
    """
    body: dict[str, JsonValue] = {
        "grant_type": "authorization_code",
        "client_id": client_id,
        "client_secret": client_secret.get_secret_value(),
        "code": code,
        "redirect_uri": redirect_uri,
    }
    tokens = await _post(oauth, body, "code")
    return granted(_set(tokens)), tokens.scope


async def refresh(
    oauth: HttpClient,
    client_id: str,
    client_secret: SecretStr,
    *,
    refresh_token: SecretStr,
) -> TokenSet:
    """One refresh; the rotated refresh token comes back in the ``TokenSet``.

    Raises:
        AuthError: Any 4xx but a 429: the stored authorization is dead.
    """
    body: dict[str, JsonValue] = {
        "grant_type": "refresh_token",
        "client_id": client_id,
        "client_secret": client_secret.get_secret_value(),
        "refresh_token": refresh_token.get_secret_value(),
    }
    return _set(await _post(oauth, body, "refresh"))
