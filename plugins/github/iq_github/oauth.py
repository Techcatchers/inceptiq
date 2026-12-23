"""GitHub's user-token endpoints (ADR 0003 §4, G1 to G3): the authorize and install URLs,
the code exchange and the refresh. Both POSTs go to one endpoint, through the SDK's
``token_client`` (one attempt).

GitHub answers a refused code or refresh token with 200 and an ``error`` field.
Tokens are opaque strings of no assumed length, ``SecretStr`` throughout.
"""

from urllib.parse import urlencode

from pydantic import BaseModel, ConfigDict, JsonValue, PositiveInt, SecretStr

from inceptiq_sdk import AuthError, Grant, TokenSet, granted
from inceptiq_sdk.http import HttpClient, token_client

WEB_URL = "https://github.com"
TOKEN_PATH = "/login/oauth/access_token"  # noqa: S105 - a URL path, not a secret


class _Answer(BaseModel):
    model_config = ConfigDict(hide_input_in_errors=True)

    access_token: SecretStr | None = None
    expires_in: PositiveInt | None = None
    refresh_token: SecretStr | None = None
    refresh_token_expires_in: PositiveInt | None = None
    error: str | None = None


def authorize_url(client_id: str, *, state: str, redirect_uri: str) -> str:
    query = {"client_id": client_id, "redirect_uri": redirect_uri, "state": state}
    return f"{WEB_URL}/login/oauth/authorize?{urlencode(query)}"


def install_url(app_slug: str, *, state: str | None = None) -> str:
    query = f"?{urlencode({'state': state})}" if state else ""
    return f"{WEB_URL}/apps/{app_slug}/installations/new{query}"


def client() -> HttpClient:
    """github.com, for the token endpoint."""
    return token_client(
        WEB_URL, headers={"Accept": "application/json", "User-Agent": "INCEPTIQ"}
    )


async def _token(web: HttpClient, body: dict[str, JsonValue], what: str) -> TokenSet:
    """POST the token endpoint.

    Raises:
        AuthError: GitHub refused it, or sent a token that never expires (the app has
            "Expire user authorization tokens" off, G1).
    """
    answer = (await web.request("POST", TOKEN_PATH, json=body)).model(_Answer, what)
    if answer.error or answer.access_token is None:
        msg = f"GitHub refused the {what}"
        raise AuthError(msg)
    if answer.expires_in is None:
        msg = "GitHub sent a token that never expires: switch on token expiration"
        raise AuthError(msg)
    return TokenSet(
        access_token=answer.access_token,
        expires_in=answer.expires_in,
        refresh_token=answer.refresh_token,
        refresh_expires_in=answer.refresh_token_expires_in,
    )


async def exchange_code(
    web: HttpClient,
    client_id: str,
    client_secret: SecretStr,
    *,
    code: str,
    redirect_uri: str,
) -> Grant:
    """Swap the callback's ``code`` for the user's tokens (G3)."""
    body: dict[str, JsonValue] = {
        "client_id": client_id,
        "client_secret": client_secret.get_secret_value(),
        "code": code,
        "redirect_uri": redirect_uri,
    }
    return granted(await _token(web, body, "authorization code"))


async def refresh(
    web: HttpClient,
    client_id: str,
    client_secret: SecretStr,
    *,
    refresh_token: SecretStr,
) -> TokenSet:
    """One refresh (G1). The refresh token rotates (G2): the new one is returned.

    Raises:
        AuthError: ``bad_refresh_token`` or any other refusal: reconnect.
    """
    body: dict[str, JsonValue] = {
        "client_id": client_id,
        "client_secret": client_secret.get_secret_value(),
        "grant_type": "refresh_token",
        "refresh_token": refresh_token.get_secret_value(),
    }
    return await _token(web, body, "refresh token")
