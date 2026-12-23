"""Waiting on a queue job, for tests."""

import asyncio

from core import queue

POLL_S = 0.05


async def wait(
    key: str, *, timeout_s: float, queue_name: queue.QueueName = "inceptiq"
) -> str:
    """The job's final status once it stops running.

    Raises:
        TimeoutError: still queued or running after ``timeout_s``.
    """
    async with asyncio.timeout(timeout_s):
        for _ in iter(int, 1):  # until the timeout: saq has no event to await here
            if (status := await queue.finished(key, queue_name)) is not None:
                return status
            await asyncio.sleep(POLL_S)
    raise AssertionError  # unreachable: the loop ends by returning or timing out
