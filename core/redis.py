"""Redis facade (ADR 0002 §7, ADR 0004 §4): the only module that imports ``redis``.
The queue builds on it; the cache may later."""

from collections.abc import Awaitable
from typing import cast

from redis.asyncio import Redis
from redis.exceptions import RedisError

UNAVAILABLE: tuple[type[Exception], ...] = (RedisError, OSError)
"""What a command raises when Redis doesn't answer, for callers past boot."""


class RedisUnavailableError(Exception):
    """Redis didn't answer. Raised at boot, so a process never starts without it."""


async def connect(url: str) -> Redis:
    """A client for ``url`` that has answered a ping.

    Raises:
        RedisUnavailableError: Redis is unreachable or refused the connection.
    """
    client = Redis.from_url(url)  # pyright: ignore[reportUnknownMemberType]
    try:
        # redis-py types its commands for both clients: the async one returns awaitables.
        await cast("Awaitable[bool]", client.ping())  # pyright: ignore[reportUnknownMemberType]
    except UNAVAILABLE as exc:
        await client.aclose()
        msg = f"Redis at REDIS_URL didn't answer: {type(exc).__name__}"
        raise RedisUnavailableError(msg) from None
    return client
