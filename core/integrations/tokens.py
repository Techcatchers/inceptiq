"""A connection's access token, refreshed on use (ADR 0003 §3).

- **Stored on the row:** both tokens and both expiries. Never logged, returned or given
  to a model; ``SecretStr`` everywhere in code.
- **The fast path** reads the row, with no lock, and returns the stored token while it
  has more than ``REFRESH_SKEW_S`` left.
- **Otherwise one refresh at a time per connection,** across processes:
  ``SELECT … FOR UPDATE`` on the row, then re-read. A rotating refresh token works
  once, so whoever waits for the lock must read what the holder stored.
  **This is the one transaction that spans a network call** (PRD 13 §4): one attempt,
  ``TOKEN_TIMEOUT_S`` at most.
- **A refused refresh, or a refresh token past its end,** stores
  ``health = needs_reconnect`` and raises ``ReconnectNeeded``; so does every use after
  it, without a call, until an admin reconnects. A timeout, a 5xx or a stuck lock raise
  ``UpstreamError`` and change nothing. Nothing retries by itself.

No background refresh and no in-process cache: the row is the only copy.
"""

import asyncio
import time
import uuid
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from typing import overload

from pydantic import SecretStr

from core.db import LockTimeoutError, Session, new_session
from core.db.repos import connections as repo
from core.db.rows import NewTokens, StoredTokens
from core.integrations.registry import Registry
from core.logging import get_logger
from inceptiq_sdk import (
    TOKEN_TIMEOUT_S,
    AuthError,
    ConfigError,
    TokenSet,
    TokenSource,
    UpstreamError,
)

REFRESH_SKEW_S = 300
REFUSED = "the system refused the stored authorization: reconnect"
ENDED = "the stored authorization has ended: reconnect"

type Sessions = Callable[[], Session]

log = get_logger("core.integrations.tokens")


class ReconnectNeeded(Exception):  # noqa: N818 - ADR 0003 §3 names it
    """The connection's authorization is dead: an admin must reconnect. The API
    answers 409 ``reconnect_needed``; a job fails without a retry."""


def _usable(stored: StoredTokens, rejected: SecretStr | None) -> SecretStr | None:
    """The stored access token, if it has more than the skew left and isn't the one
    the system just refused."""
    token, expires_at = stored.access_token, stored.expires_at
    if token is None or expires_at is None:
        return None
    if expires_at - datetime.now(UTC) <= timedelta(seconds=REFRESH_SKEW_S):
        return None
    if rejected is not None and token.get_secret_value() == rejected.get_secret_value():
        return None
    return token


def _past(moment: datetime | None) -> bool:
    return moment is not None and moment <= datetime.now(UTC)


@overload
def later(seconds: int) -> datetime: ...
@overload
def later(seconds: int | None) -> datetime | None: ...
def later(seconds: int | None) -> datetime | None:
    """``seconds`` from now; ``None`` when the system didn't say."""
    return datetime.now(UTC) + timedelta(seconds=seconds) if seconds else None


async def _reconnect(
    session: Session, connection_id: uuid.UUID, detail: str
) -> ReconnectNeeded:
    await repo.mark_needs_reconnect(session, connection_id, detail)
    await session.commit()
    return ReconnectNeeded(detail)


async def _call(
    registry: Registry, plugin_id: str, refresh_token: SecretStr
) -> TokenSet:
    try:
        async with asyncio.timeout(TOKEN_TIMEOUT_S):
            return await registry.refresh_tokens(plugin_id, refresh_token=refresh_token)
    except TimeoutError:
        msg = f"{plugin_id}: the token refresh timed out"
        raise UpstreamError(None, msg) from None


async def _lock(session: Session, connection_id: uuid.UUID) -> StoredTokens:
    try:
        locked = await repo.lock_tokens(session, connection_id)
    except LockTimeoutError:
        msg = "another refresh of this connection is stuck: try again shortly"
        raise UpstreamError(None, msg) from None
    if locked is None:
        msg = "the connection is gone"
        raise ConfigError(msg)
    return locked


async def _refresh(
    registry: Registry,
    sessions: Sessions,
    connection_id: uuid.UUID,
    rejected: SecretStr | None,
) -> tuple[SecretStr, str | None]:
    """Refresh under the row lock. Returns the token and the plugin it refreshed for,
    or ``None`` when another caller already had."""
    async with sessions() as session:
        locked = await _lock(session, connection_id)
        if locked.health == "needs_reconnect":
            raise ReconnectNeeded(REFUSED)
        if token := _usable(locked, rejected):
            return token, None
        if locked.refresh_token is None or _past(locked.refresh_expires_at):
            raise await _reconnect(session, connection_id, ENDED)
        try:
            fresh = await _call(registry, locked.plugin_id, locked.refresh_token)
        except AuthError:
            raise await _reconnect(session, connection_id, REFUSED) from None
        stored = NewTokens(
            access_token=fresh.access_token,
            expires_at=later(fresh.expires_in),
            refresh_token=fresh.refresh_token,
            refresh_expires_at=later(fresh.refresh_expires_in),
        )
        await repo.store_tokens(session, connection_id, stored)
        await session.commit()
        return fresh.access_token, locked.plugin_id


async def access_token(
    registry: Registry,
    connection_id: uuid.UUID,
    *,
    rejected: SecretStr | None = None,
    sessions: Sessions | None = None,
) -> SecretStr:
    """A token with more than five minutes left: the stored one, or a fresh one.

    Args:
        rejected: The system refused this token, so refresh unless another caller
            already has.
        sessions: Opens the short sessions this needs; the app's engine
            (``core.db.new_session``) by default.

    Raises:
        ReconnectNeeded: The authorization is dead or past its end.
        UpstreamError: The refresh failed, timed out or waited on a stuck lock;
            nothing was stored.
        ConfigError: The connection is gone.
    """
    sessions = sessions or new_session
    async with sessions() as session:
        stored = await repo.read_tokens(session, connection_id)
    if stored is None:
        msg = "the connection is gone"
        raise ConfigError(msg)
    if stored.health == "needs_reconnect":
        raise ReconnectNeeded(REFUSED)
    if token := _usable(stored, rejected):
        return token
    started = time.perf_counter()
    try:
        token, refreshed_for = await _refresh(
            registry, sessions, connection_id, rejected
        )
    except Exception as exc:
        log.warning(
            "plugin.token_refreshed",
            plugin_id=stored.plugin_id,
            outcome="denied" if isinstance(exc, ReconnectNeeded) else "error",
            duration_ms=round((time.perf_counter() - started) * 1000),
            error={"kind": type(exc).__name__},
        )
        raise
    if refreshed_for:
        log.info(
            "plugin.token_refreshed",
            plugin_id=refreshed_for,
            outcome="ok",
            duration_ms=round((time.perf_counter() - started) * 1000),
        )
    return token


def source(
    registry: Registry, connection_id: uuid.UUID, *, sessions: Sessions | None = None
) -> TokenSource:
    """The token source a connection's plugin calls before each request."""

    async def token(*, rejected: SecretStr | None = None) -> SecretStr:
        return await access_token(
            registry, connection_id, rejected=rejected, sessions=sessions
        )

    return token
