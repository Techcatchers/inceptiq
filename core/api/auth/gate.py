"""The request gate. Every /api/ path except the
open ones needs a session. Any role may read; every mutation needs at least editor (RBAC,
PRD 06 §5), except asking an admin to reconnect (ADR 0003 §8), a what-if
simulation (ADR 0004 §7), and what the business authorizes (``ANY_ROLE_POSTS``),
which any role may. Deletes
and admin-only routes add their own checks (deps.py). Denials are RFC 9457 problems.
"""

import re
import time
from collections.abc import Awaitable, Callable

from starlette.requests import Request
from starlette.responses import JSONResponse, Response

from core.api.auth.config import ROLE_RANK, AuthSettings, Role
from core.api.auth.context import AuthContext
from core.api.auth.cookies import session_token, set_session_cookie
from core.api.auth.tokens import Claims, InvalidTokenError, sign_token, verify_token
from core.api.auth.vendor import VendorAuth
from core.api.problems import problem

type Next = Callable[[Request], Awaitable[Response]]
type Middleware = Callable[[Request, Next], Awaitable[Response]]

OPEN_PATHS = frozenset(
    {"/api/health", "/api/auth/login", "/api/auth/status", "/api/auth/logout"}
)
READ_METHODS = frozenset({"GET", "HEAD", "OPTIONS"})
ANY_ROLE_POSTS = re.compile(
    r"^/api/projects/[^/]+/connections/[^/]+/reconnect-request$"
    r"|^/api/projects/[^/]+/simulations$"
    r"|^/api/crs/[^/]+/simulation/try$"
    r"|^/api/questions/[^/]+/(answers|assign|department|resolution)$"
    r"|^/api/crs/[^/]+/(contract/signatures|messages)$"
    r"|^/api/notices/(seen|\d+/(dismiss|restore))$"
)
"""POSTs any signed-in role may make. Three change no data: asking an admin to
reconnect, Simulate's stateless what-if (Finance runs it as a viewer), and Try your
own (ADR 0012 §9: any project member; nothing stored). The rest are authorized by the
business, not the app role: answering, assigning and signing what
one's department is asked (``may_answer``, ``assign_to``, ``open_to``), and the
requester's own routes on their CR (the department ask, a reply, settling a dispute;
each handler checks the owner, and a viewer's reply only on their own CR), and one's
own follow-up notices (seen, dismiss, restore; ADR 0015 §13: each handler acts only on
the caller's). A viewer stays read-only for everything else."""


def mutation_forbidden(method: str, role: Role | None, path: str = "") -> bool:
    if method in READ_METHODS:
        return False
    if role is not None and method == "POST" and ANY_ROLE_POSTS.match(path):
        return False
    return role is None or ROLE_RANK[role] < ROLE_RANK["editor"]


def _deny(
    request: Request, status: int, detail: str, login_url: str | None = None
) -> JSONResponse:
    extra = {"loginUrl": login_url} if login_url else {}
    return problem(request, status, detail, extra=extra)


def _maybe_slide(claims: Claims, response: Response, settings: AuthSettings) -> None:
    """Sliding session: past half its life, re-mint the token so active users stay in.
    It rides back on X-Auth-Token (the SPA) and the cookie (SSE, plain requests)."""
    ttl = settings.ui_auth_session_ttl_seconds
    if claims.exp - int(time.time()) >= ttl // 2:
        return
    token = sign_token(
        user=claims.sub, role=claims.role, ttl_seconds=ttl, secret=settings.token_secret
    )
    response.headers["X-Auth-Token"] = token
    set_session_cookie(response, token, settings)


async def _builtin(
    request: Request, call_next: Next, settings: AuthSettings
) -> Response:
    try:
        claims = verify_token(session_token(request) or "", settings.token_secret)
    except InvalidTokenError:
        return _deny(request, 401, "Unauthorized")
    user = settings.ui_auth_users_json.get(claims.sub)
    if user is None:
        return _deny(request, 401, "Unauthorized")
    request.state.auth = AuthContext(
        enabled=True,
        user=claims.sub,
        role=claims.role,
    )
    if mutation_forbidden(request.method, claims.role, request.url.path):
        return _deny(request, 403, "Forbidden")
    response = await call_next(request)
    _maybe_slide(claims, response, settings)
    return response


async def _custom(request: Request, call_next: Next, vendor: VendorAuth) -> Response:
    cookie_header = request.headers.get("cookie", "")
    identity = await vendor.resolve(cookie_header)
    relay: list[str] = []
    if identity.status == "error":  # keep the user in place; the SPA retries
        return _deny(request, 503, "Auth upstream unavailable")
    if identity.status == "unauth":
        identity, relay = await vendor.refresh(cookie_header)
        if identity.status != "ok":
            return _deny(request, 401, "Unauthorized", login_url=vendor.cfg.login_url)
    if identity.role is None:  # signed in, but no group maps to a role
        return _deny(request, 403, "Forbidden")
    request.state.auth = AuthContext(
        enabled=True,
        user=identity.user,
        role=identity.role,
    )
    if mutation_forbidden(request.method, identity.role, request.url.path):
        return _deny(request, 403, "Forbidden")
    response = await call_next(request)
    for set_cookie in relay:  # the vendor's rotated session, back to the browser
        response.headers.append("set-cookie", set_cookie)
    return response


def make_auth_middleware(
    settings: AuthSettings, vendor: VendorAuth | None
) -> Middleware:
    """Custom vendor auth takes precedence over built-in when configured."""
    anonymous = AuthContext(enabled=settings.mode != "off")

    async def middleware(request: Request, call_next: Next) -> Response:
        path = request.url.path
        if (
            settings.mode == "off"
            or request.method == "OPTIONS"
            or path in OPEN_PATHS
            or not path.startswith("/api/")
        ):
            request.state.auth = anonymous
            return await call_next(request)
        if vendor:
            return await _custom(request, call_next, vendor)
        return await _builtin(request, call_next, settings)

    return middleware
