"""Anaplan's OAuth 2.0 endpoints (ADR 0003 §5, A2 to A4): the authorize URL, the code
exchange and the refresh. JSON bodies throughout; authorization code only (the device
grant is parked).

Each call goes through the SDK's ``token_client`` (one attempt). Anaplan doesn't
document a refused refresh's body, so any 4xx but a 429 means "reconnect".
"""

from urllib.parse import urlencode, urlsplit

from pydantic import BaseModel, ConfigDict, JsonValue, PositiveInt, SecretStr

from inceptiq_sdk import AuthError, Grant, TokenSet, granted
from inceptiq_sdk.http import HttpClient

SCOPES = ("openid", "profile", "email", "offline_access")
ACCESS_TOKEN_S = 2100
"""A4: an access token lasts 35 minutes; used when the reply doesn't say."""
TOKEN_PATH = "/oauth/token"  # noqa: S105 - a URL path, not a secret
_REFUSED = frozenset(range(400, 500)) - {429}


def anaplan_url(value: str) -> str:
    """``https``, a host that is ``anaplan.com`` or under it, and no port, userinfo,
    path, query or fragment. The host is compared lower-cased, ASCII only, so a
    look-alike character can't pass. Returns the origin, host lower-cased.

    Raises:
        ValueError: Anything else: this URL receives our client secret.
    """
    msg = "must be an https URL on anaplan.com, such as https://us1a.app.anaplan.com"
    try:
        parts = urlsplit(value.strip())
        port = parts.port
    except ValueError:
        raise ValueError(msg) from None
    host = parts.hostname or ""
    plain_host = all((c.isascii() and c.isalnum()) or c in ".-" for c in host)
    on_anaplan = plain_host and (host == "anaplan.com" or host.endswith(".anaplan.com"))
    extras = port is not None or "@" in parts.netloc or parts.fragment or parts.query
    if (
        parts.scheme != "https"
        or not on_anaplan
        or extras
        or parts.path not in {"", "/"}
    ):
        raise ValueError(msg)
    return f"https://{host}"


def authorize_url(
    app_url: str, client_id: str, *, redirect_uri: str, state: str
) -> str:
    query = {
        "response_type": "code",
        "client_id": client_id,
        "redirect_uri": redirect_uri,
        "scope": " ".join(SCOPES),
        "state": state,
    }
    return f"{app_url}/auth/authorize?{urlencode(query)}"


class _Tokens(BaseModel):
    """A token endpoint's answer."""

    model_config = ConfigDict(hide_input_in_errors=True)

    access_token: SecretStr
    refresh_token: SecretStr | None = None
    expires_in: PositiveInt = ACCESS_TOKEN_S
    scope: str | None = None


def _set(tokens: _Tokens) -> TokenSet:
    """A4: a non-rotatable client sends no new refresh token, so the stored one is
    kept; Anaplan states no refresh-token lifetime in the reply."""
    return TokenSet(
        access_token=tokens.access_token,
        expires_in=tokens.expires_in,
        refresh_token=tokens.refresh_token,
    )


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
        AuthError: Anaplan refused it, or sent no refresh token (``granted``).
    """
    body: dict[str, JsonValue] = {
        "grant_type": "authorization_code",
        "client_id": client_id,
        "client_secret": client_secret.get_secret_value(),
        "code": code,
        "redirect_uri": redirect_uri,
    }
    response = await oauth.request("POST", TOKEN_PATH, json=body, accept=_REFUSED)
    if response.status in _REFUSED:
        msg = f"Anaplan refused the code: {response.status}"
        raise AuthError(msg)
    tokens = response.model(_Tokens, "token")
    return granted(_set(tokens)), tokens.scope


async def refresh(
    oauth: HttpClient,
    client_id: str,
    client_secret: SecretStr,
    *,
    refresh_token: SecretStr,
) -> TokenSet:
    """One refresh.

    Raises:
        AuthError: Any 4xx but a 429: the stored authorization is dead.
    """
    body: dict[str, JsonValue] = {
        "grant_type": "refresh_token",
        "client_id": client_id,
        "client_secret": client_secret.get_secret_value(),
        "refresh_token": refresh_token.get_secret_value(),
    }
    response = await oauth.request("POST", TOKEN_PATH, json=body, accept=_REFUSED)
    if response.status in _REFUSED:
        msg = f"the refresh was refused: {response.status}"
        raise AuthError(msg)
    return _set(response.model(_Tokens, "token"))
