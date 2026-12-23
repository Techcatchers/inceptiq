"""``python -m core.worker --check``: is a worker reporting in on every queue? Docker asks
it every few seconds, so it imports the queue and the settings and nothing else: the
whole app takes seconds of a CPU core to import."""

from core import queue
from core.settings import Settings


async def check() -> int:
    """0 when a worker is reporting in on every queue."""
    await queue.connect(Settings().redis_url)
    try:
        return 0 if await queue.alive() else 1
    finally:
        await queue.disconnect()
