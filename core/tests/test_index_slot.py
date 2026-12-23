"""``IQ_INDEX_CONCURRENCY`` (ADR 0005 §7) on a real Redis: with one slot, two indexers
never overlap; a dead holder's slot frees itself when its TTL ends."""

import asyncio
import os
from collections.abc import Awaitable as _Aw
from typing import cast as _cast

import pytest

from core import indexer
from core.redis import connect

pytestmark = [pytest.mark.integration, pytest.mark.anyio]


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


@pytest.fixture
async def clean(monkeypatch: pytest.MonkeyPatch) -> None:
    """Slots of their own, so a worker elsewhere on this Redis can't hold one."""
    monkeypatch.setattr(indexer, "SLOT_KEY", f"iq:test:slot:{os.getpid()}:{{}}")
    monkeypatch.setattr(indexer, "SLOT_POLL_S", 0.01)


@pytest.mark.usefixtures("clean")
async def test_one_slot_never_runs_two_indexers_at_once() -> None:
    url, running, peak = os.environ["REDIS_URL"], [0], [0]

    async def index() -> None:
        async with indexer.slot(url, 1):
            running[0] += 1
            peak[0] = max(peak[0], running[0])
            await asyncio.sleep(0.05)  # holds the slot while the other one asks
            running[0] -= 1

    await asyncio.gather(index(), index(), index())
    assert peak == [1]


@pytest.mark.usefixtures("clean")
async def test_a_dead_holders_slot_frees_itself() -> None:
    assert indexer.SLOT_TTL_S > 1800  # outlives the sync job's timeout
    url = os.environ["REDIS_URL"]
    client = await connect(url)
    key = indexer.SLOT_KEY.format(0)
    await client.set(key, "a-dead-worker", px=200)
    await client.aclose()
    async with asyncio.timeout(5), indexer.slot(url, 1):
        pass  # got in once the dead holder's TTL ran out


@pytest.mark.usefixtures("clean")
async def test_slot_is_released_on_exception_inside_the_block() -> None:
    """An exception propagating out of the slot block still releases the slot,
    so the next caller is not locked out."""
    url = os.environ["REDIS_URL"]
    with pytest.raises(ValueError, match="boom"):
        async with indexer.slot(url, 1):
            raise ValueError("boom")
    # The slot must be free: a second caller can acquire it without waiting.
    async with asyncio.timeout(2), indexer.slot(url, 1):
        pass


@pytest.mark.usefixtures("clean")
async def test_a_holder_cannot_release_anothers_slot() -> None:
    """The Lua release script checks the token: an impersonator holding a different
    value for the key cannot free the slot."""
    url = os.environ["REDIS_URL"]
    client = await connect(url)
    key = indexer.SLOT_KEY.format(0)
    # Set the slot with a foreign token (simulates another holder's slot).
    await client.set(key, "foreign-token", ex=indexer.SLOT_TTL_S)
    # The release script: should not delete the key when the token doesn't match.
    release_script: str = indexer._RELEASE  # pyright: ignore[reportPrivateUsage]
    freed = client.eval(release_script, 1, key, "my-token")
    result = await _cast("_Aw[int]", freed)
    assert result == 0  # 0 = not deleted; foreign slot is still there
    assert await client.exists(key)
    await client.delete(key)
    await client.aclose()


@pytest.mark.usefixtures("clean")
async def test_a_cancelled_holder_frees_its_slot_key() -> None:
    """A job cancelled inside the slot (its timeout, or the worker stopping) deletes
    the key on the way out: the next indexer doesn't wait for the TTL."""
    url = os.environ["REDIS_URL"]
    inside = asyncio.Event()

    async def hold() -> None:
        async with indexer.slot(url, 1):
            inside.set()
            await asyncio.Event().wait()  # until cancelled

    task = asyncio.create_task(hold())
    await inside.wait()
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task
    client = await connect(url)
    assert not await client.exists(indexer.SLOT_KEY.format(0))
    await client.aclose()
