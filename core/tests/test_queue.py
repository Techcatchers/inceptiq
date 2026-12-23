"""The queue on a real Redis (ADR 0004 §4): saq with redis-py 7 on Python 3.14 enqueues
and runs a job, refuses a key that is queued, and fails at boot without Redis."""

import asyncio
import os
import signal
import uuid
from collections.abc import AsyncIterator

import pytest
from pydantic import ValidationError

from core import queue
from core.logging import captured
from core.redis import RedisUnavailableError
from core.settings import Settings
from core.tests.jobs import wait

pytestmark = [pytest.mark.integration, pytest.mark.anyio]
RAN: dict[str, int] = {}


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


@pytest.fixture
async def connected() -> AsyncIterator[None]:
    await queue.connect(os.environ["REDIS_URL"])
    yield
    await queue.disconnect()


async def add(*, slot: str, a: int, b: int) -> None:
    RAN[slot] = a + b


async def test_a_job_is_enqueued_and_run_once_per_key(connected: None) -> None:
    key = f"test:{uuid.uuid4()}"
    assert await queue.enqueue(add, key=key, slot=key, a=1, b=2) is True
    assert (
        await queue.enqueue(add, key=key, slot=key, a=1, b=2) is False
    )  # still queued
    async with queue.worker([add]):
        assert await wait(key, timeout_s=10) == "complete"
    assert RAN[key] == 3


async def test_startup_runs_before_the_first_job(connected: None) -> None:
    key = f"test:{uuid.uuid4()}"
    order: list[str] = []

    async def startup() -> None:
        order.append("startup")
        await queue.enqueue(add, key=key, slot=key, a=2, b=2)

    async with queue.worker([add], startup=startup):
        assert await wait(key, timeout_s=10) == "complete"
    assert (order, RAN[key]) == (["startup"], 4)


async def test_unreachable_redis_fails_at_connect() -> None:
    with pytest.raises(RedisUnavailableError, match="didn't answer"):
        await queue.connect("redis://127.0.0.1:1/0")


def test_redis_url_is_required(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("REDIS_URL")
    with pytest.raises(ValidationError, match="redis_url"):
        Settings()


async def test_enqueue_before_connect_fails_loudly() -> None:
    with pytest.raises(RuntimeError, match=r"queue.connect\(\) hasn't run"):
        await queue.enqueue(add, key="never", slot="x", a=0, b=0)


async def test_an_argument_named_like_a_queue_setting_is_refused(
    connected: None,
) -> None:
    with pytest.raises(ValueError, match="reserved"):
        await queue.enqueue(add, key=f"test:{uuid.uuid4()}", timeout=1, a=0, b=0)


async def test_a_heartbeat_out_of_range_is_refused(connected: None) -> None:
    for bad in (-1, 1800):
        with pytest.raises(ValueError, match="heartbeat_s"):
            await queue.enqueue(
                add, key=f"test:{uuid.uuid4()}", heartbeat_s=bad, a=0, b=0
            )


async def test_a_failed_heartbeat_is_logged_and_the_beat_goes_on() -> None:
    third = asyncio.Event()

    class Flaky:
        heartbeat = 0.02
        calls = 0

        async def update(self) -> None:
            Flaky.calls += 1
            if Flaky.calls == 1:
                raise ConnectionError
            if Flaky.calls == 3:
                third.set()

    with captured() as lines:
        beat = asyncio.create_task(queue._beat(Flaky()))  # pyright: ignore[reportPrivateUsage, reportArgumentType]
        await asyncio.wait_for(third.wait(), 5)
        beat.cancel()
        await asyncio.gather(beat, return_exceptions=True)
    assert [(x["event"], x["error"]) for x in lines] == [
        ("queue.heartbeat_failed", {"kind": "ConnectionError"})
    ]


STOPPED: set[str] = set()
STARTED: dict[str, asyncio.Event] = {}


async def slow(*, slot: str) -> None:
    RAN[slot] = 1
    STARTED.setdefault(slot, asyncio.Event()).set()
    try:
        await asyncio.sleep(30)
    except asyncio.CancelledError:
        STOPPED.add(slot)
        raise


async def test_abort_stops_a_queued_or_running_job_and_frees_its_key(
    connected: None,
) -> None:
    """ADR 0008 §6: Cancel aborts ``understand:<id>`` and ``explore:<id>``."""
    assert await queue.abort(f"test:{uuid.uuid4()}") is False  # no such job
    queued = f"test:{uuid.uuid4()}"
    await queue.enqueue(slow, key=queued, slot=queued)
    assert await queue.abort(queued) is True
    assert await queue.finished(queued) == "aborted"
    assert queued not in RAN  # it never ran
    running = f"test:{uuid.uuid4()}"
    started = STARTED.setdefault(running, asyncio.Event())
    async with queue.worker([slow]):
        await queue.enqueue(slow, key=running, slot=running)
        async with asyncio.timeout(10):
            await started.wait()
        assert await queue.abort(running) is True
        assert await wait(running, timeout_s=10) == "aborted"
    assert running in STOPPED
    assert await queue.abort(running) is False  # already over
    assert await queue.enqueue(slow, key=running, slot=running) is True  # key freed
    assert await queue.abort(running) is True


async def test_a_job_that_ended_before_its_abort_was_seen_frees_its_key(
    connected: None,
) -> None:
    """Run again right after a Stop that came as the job finished: saq's leftover
    abort marker must not refuse the key."""
    key = f"test:{uuid.uuid4()}"
    async with queue.worker([add]):
        await queue.enqueue(add, key=key, slot=key, a=1, b=1)
        assert await wait(key, timeout_s=10) == "complete"
    opened = queue._queue()  # pyright: ignore[reportPrivateUsage]
    found = await opened.job(key)
    assert found is not None
    await opened.redis.setex(found.abort_id, 5, "aborted")  # pyright: ignore[reportAttributeAccessIssue, reportUnknownMemberType]
    assert await queue.enqueue(add, key=key, slot=key, a=2, b=2) is True


async def test_a_worker_leaves_the_process_its_stop_signal(connected: None) -> None:
    """saq's own handler would replace ours: SIGTERM then stopped one queue of the
    four, and the process waited until it was killed."""
    stop = asyncio.Event()
    loop = asyncio.get_running_loop()
    loop.add_signal_handler(signal.SIGTERM, stop.set)
    try:
        async with queue.worker([add]), queue.worker([add], queue="trial"):
            await asyncio.sleep(0.2)  # both have started
            os.kill(os.getpid(), signal.SIGTERM)
            await asyncio.wait_for(stop.wait(), 2)
    finally:
        loop.remove_signal_handler(signal.SIGTERM)
