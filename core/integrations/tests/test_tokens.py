"""Core's token refresh (``core/integrations/tokens.py``, ADR 0003 §3) on the toy
system's rotating token endpoint, against Postgres with real commits. Two registries,
each with its own sessions, stand for two connections to the database (the api and the
worker) waiting on one row lock."""

import asyncio
from datetime import UTC, datetime, timedelta
from importlib.metadata import EntryPoint
from typing import Any

import pytest
from pydantic import SecretStr

from core.db.repos import connections
from core.db.rows import StoredTokens
from core.db.testing import Sessions
from core.integrations import tokens
from core.integrations.tests import seeding
from core.integrations.tests.seeding import registry
from core.integrations.tokens import REFRESH_SKEW_S, ReconnectNeeded
from inceptiq_sdk import UpstreamError

pytestmark = [pytest.mark.anyio, pytest.mark.integration]


@pytest.fixture
def toy(toy_entry_point: EntryPoint) -> Any:
    """The installed toy's token endpoint (``iq_toy.TOKENS``), fresh for this test."""
    import iq_toy  # type: ignore[import-not-found]  # noqa: PLC0415 - installed above

    return iq_toy.TOKENS  # type: ignore[attr-defined]


async def stored(committed: Sessions, seeded: seeding.Seeded) -> StoredTokens:
    async with committed() as session:
        found = await connections.read_tokens(session, seeded.connection_id)
    assert found is not None
    return found


def near(moment: datetime | None, seconds: int) -> bool:
    expected = datetime.now(UTC) + timedelta(seconds=seconds)
    return moment is not None and abs((moment - expected).total_seconds()) < 60


async def use(seeded: seeding.Seeded, committed: Sessions, **kw: Any) -> SecretStr:
    return await tokens.access_token(
        registry(), seeded.connection_id, sessions=committed, **kw
    )


@pytest.mark.parametrize(
    ("left_s", "refreshed"),
    [
        (REFRESH_SKEW_S + 10, False),
        (REFRESH_SKEW_S + 1, False),
        (REFRESH_SKEW_S - 10, True),
    ],
)
async def test_a_token_is_refreshed_only_inside_the_skew(
    committed: Sessions, toy: Any, left_s: int, refreshed: bool
) -> None:
    left = timedelta(seconds=left_s)
    seeded = await seeding.connection(committed, toy, expires_in=left)
    token = await use(seeded, committed)
    assert (token.get_secret_value() != seeded.access_token) is refreshed
    assert bool(toy.refreshed_with) is refreshed


async def test_a_token_exactly_at_the_skew_is_refreshed(
    committed: Sessions, toy: Any
) -> None:
    left = timedelta(seconds=REFRESH_SKEW_S)
    seeded = await seeding.connection(committed, toy, expires_in=left)
    await use(seeded, committed)
    assert toy.refreshed_with == [seeded.refresh_token]


async def test_a_refresh_stores_the_new_tokens_and_both_expiries(
    committed: Sessions, toy: Any
) -> None:
    seeded = await seeding.connection(committed, toy, expires_in=timedelta(0))
    token = await use(seeded, committed)
    after = await stored(committed, seeded)
    assert after.access_token == token
    assert after.refresh_token is not None
    assert after.refresh_token.get_secret_value() in toy.refresh  # rotated
    assert seeded.refresh_token not in toy.refresh  # the old one is spent
    assert near(after.expires_at, 3600)
    assert after.refresh_expires_at is None  # the toy states no refresh lifetime
    assert after.health == "ok"


async def test_a_non_rotating_refresh_keeps_the_stored_refresh_token(
    committed: Sessions, toy: Any
) -> None:
    seeded = await seeding.connection(committed, toy, expires_in=timedelta(0))
    toy.rotating = False
    await use(seeded, committed)
    after = await stored(committed, seeded)
    assert after.refresh_token == SecretStr(seeded.refresh_token)
    assert after.refresh_expires_at is not None  # kept with it


async def test_a_refused_refresh_needs_a_reconnect_and_is_never_retried(
    committed: Sessions, toy: Any
) -> None:
    seeded = await seeding.connection(committed, toy, expires_in=timedelta(0))
    toy.refuse = True
    for _ in range(2):
        with pytest.raises(ReconnectNeeded, match="reconnect"):
            await use(seeded, committed)
    assert len(toy.refreshed_with) == 1  # the second use calls nothing
    assert (await stored(committed, seeded)).health == "needs_reconnect"


async def test_a_refresh_token_past_its_end_needs_a_reconnect_without_a_call(
    committed: Sessions, toy: Any
) -> None:
    seeded = await seeding.connection(
        committed,
        toy,
        expires_in=timedelta(0),
        refresh_expires_in=timedelta(seconds=-60),
    )
    with pytest.raises(ReconnectNeeded):
        await use(seeded, committed)
    assert toy.refreshed_with == []
    assert (await stored(committed, seeded)).health == "needs_reconnect"


async def test_a_rejected_token_is_refreshed_once_though_it_looks_fresh(
    committed: Sessions, toy: Any
) -> None:
    seeded = await seeding.connection(committed, toy)
    rejected = SecretStr(seeded.access_token)
    plugins = registry()
    first = await tokens.access_token(
        plugins, seeded.connection_id, rejected=rejected, sessions=committed
    )
    again = await tokens.access_token(  # a second caller that saw the same refusal
        plugins, seeded.connection_id, rejected=rejected, sessions=committed
    )
    assert first == again != rejected
    assert len(toy.refreshed_with) == 1


def _hold_first_refresh(toy: Any, second_read: asyncio.Event) -> None:
    """Hold the first refresh at the system until a second caller has read the row."""

    async def hold() -> None:
        if len(toy.refreshed_with) == 1:
            await second_read.wait()

    toy.before_refresh = hold


async def test_twenty_concurrent_uses_on_two_connections_refresh_once(
    committed: Sessions, toy: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    seeded = await seeding.connection(committed, toy, expires_in=timedelta(0))
    second_read = asyncio.Event()
    reads: list[None] = []
    honest_lock = connections.lock_tokens

    async def lock(*args: Any) -> Any:
        reads.append(None)
        if len(reads) == 2:
            second_read.set()
        return await honest_lock(*args)

    monkeypatch.setattr(connections, "lock_tokens", lock)
    _hold_first_refresh(toy, second_read)
    api, worker = registry(), registry()
    got = await asyncio.gather(
        *(
            tokens.access_token(caller, seeded.connection_id, sessions=committed)
            for _ in range(10)
            for caller in (api, worker)
        )
    )
    assert len(reads) >= 2  # the race was real: a second caller waited on the lock
    assert toy.refreshed_with == [seeded.refresh_token]  # each token sent once
    assert len({token.get_secret_value() for token in got}) == 1
    assert (await stored(committed, seeded)).health == "ok"


async def test_without_the_row_lock_a_concurrent_refresh_burns_the_connection(
    committed: Sessions, toy: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The proof the ``FOR UPDATE`` is load-bearing: a plain read lets both callers
    spend one rotating refresh token, and the loser's connection dies."""
    seeded = await seeding.connection(committed, toy, expires_in=timedelta(0))
    second_read = asyncio.Event()
    reads: list[None] = []

    async def unlocked(session: Any, connection_id: Any) -> Any:
        found = await connections.read_tokens(session, connection_id)  # no FOR UPDATE
        reads.append(None)
        if len(reads) == 2:
            second_read.set()
        return found

    monkeypatch.setattr(connections, "lock_tokens", unlocked)

    async def hold() -> None:
        await second_read.wait()

    toy.before_refresh = hold
    results = await asyncio.gather(
        use(seeded, committed), use(seeded, committed), return_exceptions=True
    )
    assert toy.refreshed_with == [seeded.refresh_token] * 2
    assert any(isinstance(result, ReconnectNeeded) for result in results)
    assert (await stored(committed, seeded)).health == "needs_reconnect"


async def test_a_stuck_lock_gives_up_as_an_upstream_error_and_changes_nothing(
    committed: Sessions, toy: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    seeded = await seeding.connection(committed, toy, expires_in=timedelta(0))
    monkeypatch.setattr(connections, "LOCK_TIMEOUT", "50ms")
    async with committed() as holder:  # another connection, stuck mid-refresh
        assert await connections.lock_tokens(holder, seeded.connection_id) is not None
        with pytest.raises(UpstreamError, match="stuck"):
            await use(seeded, committed)
        await holder.rollback()
    assert toy.refreshed_with == []
    assert (await stored(committed, seeded)).health == "ok"


async def test_a_timed_out_refresh_is_an_upstream_error_and_changes_nothing(
    committed: Sessions, toy: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    seeded = await seeding.connection(committed, toy, expires_in=timedelta(0))
    monkeypatch.setattr(tokens, "TOKEN_TIMEOUT_S", 0.05)
    never = asyncio.Event()

    async def hang() -> None:
        await never.wait()

    toy.before_refresh = hang
    with pytest.raises(UpstreamError, match="timed out"):
        await use(seeded, committed)
    after = await stored(committed, seeded)
    assert (after.health, after.access_token) == ("ok", SecretStr(seeded.access_token))
