"""The session cookie. httpOnly, so page scripts can't
read it; it carries the session on plain requests and SSE. The SPA sends the same token as
a bearer header from localStorage.
"""

from starlette.requests import Request
from starlette.responses import Response

from core.api.auth.config import AuthSettings

COOKIE_NAME = "iq_auth_token"


def set_session_cookie(response: Response, token: str, settings: AuthSettings) -> None:
    response.set_cookie(
        COOKIE_NAME,
        token,
        max_age=settings.ui_auth_session_ttl_seconds,
        httponly=True,
        secure=settings.cookie_secure,
        samesite="lax",
        path="/",
    )


def clear_session_cookie(response: Response, settings: AuthSettings) -> None:
    response.delete_cookie(
        COOKIE_NAME,
        path="/",
        secure=settings.cookie_secure,
        httponly=True,
        samesite="lax",
    )


def session_token(request: Request) -> str | None:
    """The bearer header (the SPA), else the cookie (plain requests and SSE). Never the URL."""
    scheme, space, sent = request.headers.get("authorization", "").partition(" ")
    if space and scheme.lower() == "bearer":
        return sent.strip() or None
    return request.cookies.get(COOKIE_NAME)
