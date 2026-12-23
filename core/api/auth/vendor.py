"""Custom vendor auth.

A vendor session (for example an SSO proxy) replaces built-in auth. The backend calls the
vendor's session endpoint server-side with the browser's cookies, reads the user's groups
from the JWT in the reply, and maps them to viewer/editor/admin.
The JWT signature is NOT verified: the session endpoint reached over TLS is the trust
anchor, so core.http always verifies TLS and config.py requires https outside dev.
"""

import hashlib
import json
import time
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import Literal, cast

from core.api.auth.config import ROLE_RANK, Role, VendorAuthConfig
from core.api.auth.tokens import b64url_decode
from core.cache import TTLCache
from core.http import HttpError, HttpResult, send
from core.logging import get_logger

logger = get_logger("auth.vendor")

type Send = Callable[[str, str, dict[str, str]], Awaitable[HttpResult]]


@dataclass(frozen=True)
class VendorIdentity:
    status: Literal[
        "ok", "unauth", "error"
    ]  # error = upstream down: 503, never a logout
    user: str | None = None
    role: Role | None = (
        None  # None with status "ok": signed in, but no group maps to a role
    )


UNAUTH = VendorIdentity("unauth")


def dig(obj: object, dotted_path: str) -> object:
    """The value at a path like "session.user.email"; None when any step is missing."""
    if not isinstance(obj, dict):
        return None
    first, dot, rest = dotted_path.partition(".")
    found = cast("dict[str, object]", obj).get(first)
    return dig(found, rest) if dot else found


def decode_jwt_claims(token: str) -> dict[str, object] | None:
    _header, _, rest = token.partition(".")
    payload, _, _signature = rest.partition(".")
    try:
        claims: object = json.loads(b64url_decode(payload))
    except ValueError:
        return None
    return cast("dict[str, object]", claims) if isinstance(claims, dict) else None


def coerce_groups(value: object) -> list[str]:
    """The groups claim may be a list, one string, or absent."""
    if isinstance(value, list):
        return [str(item) for item in cast("list[object]", value)]
    return [value] if isinstance(value, str) and value else []


def map_groups_to_role(groups: list[str], role_map: dict[str, Role]) -> Role | None:
    """The highest role any group grants; None means no match (403, never a viewer fallback)."""
    best: Role | None = None
    for group in groups:
        role = role_map.get(group)
        if role is not None and (best is None or ROLE_RANK[role] > ROLE_RANK[best]):
            best = role
    return best


def identity_from_session(
    cfg: VendorAuthConfig, body: dict[str, object]
) -> VendorIdentity:
    token = dig(body, cfg.access_token_path)
    claims = decode_jwt_claims(token) if isinstance(token, str) and token else None
    if claims is None:
        return UNAUTH
    exp = claims.get("exp")
    if isinstance(exp, int | float) and exp < time.time():
        return UNAUTH
    groups = coerce_groups(dig(claims, cfg.groups_path))
    user = dig(body, cfg.user_path)
    return VendorIdentity(
        "ok",
        user=str(user) if user else None,
        role=map_groups_to_role(groups, cfg.group_role_map),
    )


def _cookie(text: str) -> tuple[str, str] | None:
    name, equals, value = text.strip().partition("=")
    return (name, value) if name and equals else None


def merge_set_cookies(cookie_header: str, set_cookies: list[str]) -> str:
    """The Cookie header a browser would send next: each ``Set-Cookie``'s value in place
    of the one it had (a refreshed session). Attributes such as ``Path`` are dropped."""
    held = cookie_header.split(";")
    rotated = [header.partition(";")[0] for header in set_cookies]
    cookies = dict(c for c in map(_cookie, [*held, *rotated]) if c is not None)
    return "; ".join("=".join(cookie) for cookie in cookies.items())


async def _send(method: str, url: str, headers: dict[str, str]) -> HttpResult:
    return await send(method, url, headers=headers)


class VendorAuth:
    """Resolves and refreshes vendor sessions. One instance per app (it owns the cache)."""

    def __init__(self, cfg: VendorAuthConfig, send_request: Send = _send) -> None:
        self.cfg = cfg
        self._send = send_request
        self._cache = TTLCache[str, VendorIdentity](
            maxsize=4096, ttl=cfg.cache_ttl_seconds
        )

    async def _call(self, method: str, url: str, cookie_header: str) -> HttpResult:
        headers = {"Cookie": cookie_header, "Accept": "application/json"}
        return await self._send(method, url, headers)

    async def _session(self, cookie_header: str) -> VendorIdentity:
        try:
            result = await self._call("GET", self.cfg.session_url, cookie_header)
        except HttpError:
            return VendorIdentity("error")
        if result.status >= 500:
            return VendorIdentity("error")
        if result.status != 200:
            return UNAUTH
        return identity_from_session(self.cfg, result.body)

    async def resolve(self, cookie_header: str) -> VendorIdentity:
        """Cached per cookie for cacheTtlSeconds. Upstream errors are never cached."""
        key = hashlib.sha256(cookie_header.encode()).hexdigest()
        if (cached := self._cache.get(key)) is not None:
            return cached
        identity = await self._session(cookie_header)
        if identity.status != "error":
            self._cache[key] = identity
        return identity

    async def refresh(self, cookie_header: str) -> tuple[VendorIdentity, list[str]]:
        """On unauth: POST refreshUrl with the cookies, then re-check the session once with
        the rotated cookies. Returns the identity and the Set-Cookie headers to relay."""
        if not self.cfg.refresh_url:
            return UNAUTH, []
        try:
            refreshed = await self._call("POST", self.cfg.refresh_url, cookie_header)
            if not refreshed.set_cookies:  # nothing we can hand the browser
                return UNAUTH, []
            merged = merge_set_cookies(cookie_header, refreshed.set_cookies)
            identity = await self._session(merged)
        except HttpError as exc:
            logger.warning("auth.vendor.refresh_failed", error=str(exc))
            return UNAUTH, []
        return (
            (identity, refreshed.set_cookies)
            if identity.status == "ok"
            else (identity, [])
        )
