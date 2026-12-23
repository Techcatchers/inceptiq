"""The queue facade (ADR 0002 §7, ADR 0004 §4): the only module that imports ``saq``.

A job is a plain ``async def job(**kwargs) -> None`` with JSON-able keyword arguments;
it never sees saq's context, and its arguments can't be named like saq's job fields
(``key``, ``timeout``, …). ``enqueue`` refuses a key that is queued or running, so a
key such as ``understand:CR-1044`` never runs twice at once. Jobs don't retry (the model
router already retries) and time out after ``JOB_TIMEOUT_S`` unless the caller says.

Four queues share one Redis client: ``inceptiq`` (the CR loop), ``index`` (the code
index's syncs, ADR 0005 §5), ``tickets`` (the ticket syncs, ADR 0011 §3) and ``trial``
(Try your own, ADR 0012 §9: ``call`` waits for its answer), each with its own worker. A job enqueued with a heartbeat
reports in while it runs; a worker sweeps one whose heartbeat stopped, and a
``cron`` job (the worker's ``recover``) re-enqueues the work it left.

The api calls ``connect`` and ``disconnect`` in its lifespan; the worker runs
``worker(jobs)`` per queue. Redis unreachable at boot raises, so nothing starts
half-wired.
"""

import asyncio
from collections.abc import AsyncGenerator, Awaitable, Callable, Sequence
from contextlib import asynccontextmanager, suppress
from typing import Any, Literal, cast

from saq import CronJob, Queue, Worker
from saq import Job as SaqJob
from saq.queue.redis import RedisQueue
from saq.types import Context, PartialTimersDict

from core import redis
from core.logging import get_logger

log = get_logger("queue")

type Job = Callable[..., Awaitable[object]]
"""Returns None, or a JSON-able answer for ``call``."""
type Startup = Callable[[], Awaitable[None]]
type QueueName = Literal["inceptiq", "index", "tickets", "trial"]

QUEUES: tuple[QueueName, ...] = ("inceptiq", "index", "tickets", "trial")
"""``inceptiq`` for the CR loop; ``index`` for the code index's long syncs (ADR 0005
§5), so a sync never holds a CR's slot; ``tickets`` for the 30-second ticket syncs
(ADR 0011 §3), so a long repo index never holds a ticket's; ``trial`` for Try your
own's few seconds (ADR 0012 §9), so a person waiting never queues behind a
simulation."""
JOB_TIMEOUT_S = 300
ABORT_WAIT_S = 5
"""saq's abort marker lives 5 s: past it the worker won't act on the abort."""
SWEEP_S = 60
"""How often a worker aborts the jobs a dead worker left running (their heartbeat
stopped)."""
CANCEL_WAIT_S: dict[str, float] = {"index": 75}
"""How long a cancelled job (its timeout, or the worker stopping) may take to stop
before the queue gives up on it; 1 s elsewhere. A repo's sync waits up to
``indexing.STOP_S`` (60 s) for git or the indexer to end before it removes its scratch
and stores its status (ADR 0018 D1)."""
_state: dict[str, Queue] = {}


class QueueUnavailableError(Exception):
    """Redis didn't answer a ``call``."""


class JobFailedError(Exception):
    """A ``call``'s job failed or was aborted; the status is the message."""


class CallTimeoutError(Exception):
    """A ``call``'s job didn't finish in its ``wait_s``: it was aborted. Not an
    ``OSError``, so it never reads as Redis timing out."""


_urls: list[str] = []
"""One entry per ``connect`` not yet matched by a ``disconnect``."""


def name(job: Job) -> str:
    """The name a job is registered and enqueued under: its module and qualified name."""
    return f"{job.__module__}.{job.__qualname__}"


async def connect(url: str) -> None:
    """Open the process's queues on ``url`` (all share one client), or share the ones
    already open: two apps in one process (tests build several) use one set, closed
    when the last disconnects.

    Raises:
        core.redis.RedisUnavailableError: Redis didn't answer.
        RuntimeError: queues on another URL are already open.
    """
    if _state:
        if _urls[0] != url:
            msg = "the queue is already open on another REDIS_URL"
            raise RuntimeError(msg)
        _urls.append(url)
        return
    client = await redis.connect(url)
    for queue_name in QUEUES:
        opened = RedisQueue(client, name=queue_name)
        await opened.connect()
        _state[queue_name] = opened
    _urls.append(url)


async def disconnect() -> None:
    if _urls:
        _urls.pop()
    if not _urls:
        for queue_name in QUEUES:
            if (opened := _state.pop(queue_name, None)) is not None:
                await opened.disconnect()


def _queue(queue: QueueName = "inceptiq") -> Queue:
    try:
        return _state[queue]
    except KeyError:
        msg = "queue.connect() hasn't run: the lifespan connects the queue"
        raise RuntimeError(msg) from None


def _unreserved(kwargs: dict[str, Any]) -> None:
    """A job's arguments can't be named like saq's job fields (``Any``: JSON-able)."""
    if reserved := sorted(set(kwargs) & set(SaqJob.__dataclass_fields__)):
        msg = f"job arguments {reserved} are reserved by the queue: rename them"
        raise ValueError(msg)


async def _stale_abort(opened: Queue, key: str) -> bool:
    """Clear the abort marker of a job that ended before its abort was seen: saq keeps
    the marker for a few seconds and refuses the key meanwhile. True when it cleared
    one."""
    found = await opened.job(key)
    if found is None or not found.completed or not isinstance(opened, RedisQueue):
        return False
    return bool(await opened.redis.delete(found.abort_id))


async def enqueue(
    job: Job,
    *,
    key: str,
    queue: QueueName = "inceptiq",
    timeout_s: int = JOB_TIMEOUT_S,
    heartbeat_s: int = 0,
    **kwargs: Any,
) -> bool:
    """Queue ``job(**kwargs)`` under ``key`` on ``queue``. False when that key is
    already queued or running: nothing new is queued. With ``heartbeat_s``, the running
    job reports in every ``heartbeat_s / 2``; one silent longer (its worker died) is
    swept as aborted, so the key frees for a re-enqueue. ``Any``: the job's own
    JSON-able arguments."""
    if heartbeat_s and not 0 < heartbeat_s < timeout_s:
        msg = f"heartbeat_s must be 0 (off) or between 0 and timeout_s ({timeout_s})"
        raise ValueError(msg)
    _unreserved(kwargs)
    opened = _queue(queue)

    async def put() -> SaqJob | None:
        return await opened.enqueue(
            name(job),
            key=key,
            timeout=timeout_s,
            heartbeat=heartbeat_s,
            retries=1,
            **kwargs,
        )

    queued = await put()
    if queued is None and await _stale_abort(opened, key):
        queued = await put()
    return queued is not None


class _Worker(Worker[Context]):
    SIGNALS = ()
    """None: ``start`` would replace the process's own SIGTERM handler with one that
    stops this queue alone."""


async def _beat(job: SaqJob) -> None:
    """Stamp ``touched`` (the sweep's sign of life) every ``heartbeat / 2`` until
    cancelled. A failed stamp (a Redis blip) is logged and the loop goes on: dying here
    would get a healthy job swept as stuck."""
    while True:
        await asyncio.sleep(job.heartbeat / 2)
        try:
            await job.update()
        except Exception as exc:  # noqa: BLE001 - only cancellation ends the beat
            log.warning("queue.heartbeat_failed", error={"kind": type(exc).__name__})


def _adapt(job: Job) -> tuple[str, Callable[..., Awaitable[object]]]:
    async def run(ctx: Context, **kwargs: Any) -> object:  # Any: the job's arguments
        current = ctx.get("job", None)  # pyright: ignore[reportUnknownMemberType] - saq's Worker type in the overloads
        beat = (
            asyncio.create_task(_beat(current))
            if current is not None and current.heartbeat
            else None
        )
        try:
            return await job(**kwargs)
        finally:
            if beat is not None:
                beat.cancel()
                await asyncio.gather(beat, return_exceptions=True)

    # saq keys cron jobs by the function's qualname; set it on every adapted job so a
    # job and its cron entry share one name.
    run.__qualname__ = name(job)
    return name(job), run


@asynccontextmanager
async def worker(
    jobs: Sequence[Job],
    *,
    queue: QueueName = "inceptiq",
    startup: Startup | None = None,
    concurrency: int = 1,
    cron: Sequence[tuple[Job, str]] = (),
    sweep_s: int = SWEEP_S,
) -> AsyncGenerator[None]:
    """Run ``jobs`` from ``queue`` until the block exits. Before taking any job, it
    sweeps jobs a dead worker left behind, then runs ``startup`` (the re-enqueue), so
    the first sweep never races the first dequeue. ``cron`` pairs a job with its cron
    spec (``*/5 * * * *``; a sixth field is seconds), run once per tick across every
    worker on the queue.

    Note: saq's periodic sweep can still abort a job dequeued in the same instant;
    jobs record a cancellation as a failed run, so Retry recovers it.
    """
    opened = _queue(queue)
    # holds the sweep lock for one interval, so the worker's own first sweep waits
    await opened.sweep(lock=sweep_s)
    if startup is not None:
        await startup()
    crons = [
        CronJob(_adapt(job)[1], cron=spec, timeout=JOB_TIMEOUT_S) for job, spec in cron
    ]
    running = _Worker(
        opened,
        functions=[_adapt(job) for job in jobs],
        concurrency=concurrency,
        cron_jobs=crons,
        # saq's PartialTimersDict inherits TimersDict's keys as required in the type
        timers=cast("PartialTimersDict", {"sweep": sweep_s}),
        cancellation_hard_deadline_s=CANCEL_WAIT_S.get(queue, 1.0),
    )
    task = asyncio.create_task(running.start())
    try:
        yield
    finally:
        await running.stop()
        await asyncio.gather(task, return_exceptions=True)


async def _abort_unless_done(opened: Queue, queued: SaqJob) -> None:
    """Past the wait: a job that finished meanwhile stands; else it is aborted."""
    await queued.refresh()
    if not queued.completed:
        await opened.abort(queued, "timed out")
        raise CallTimeoutError


async def call(
    job: Job,
    *,
    key: str,
    wait_s: int,
    queue: QueueName = "inceptiq",
    ttl_s: int = 60,
    **kwargs: Any,
) -> object:
    """Queue ``job(**kwargs)`` under a fresh ``key`` and wait at most ``wait_s`` (a
    hard cap) for what it returns: for a short job a request answers with (Try your
    own runs on the worker, which holds the sandbox). The job's own timeout is longer
    by ``ABORT_WAIT_S``, so the waiter's abort lands first; its record and result
    live ``ttl_s`` in Redis. ``Any``: the job's own JSON-able arguments.

    Raises:
        CallTimeoutError: not done in ``wait_s``; the job is aborted.
        JobFailedError: it failed or was aborted, or ``key`` was live.
        QueueUnavailableError: Redis didn't answer (a socket timeout included).
    """
    _unreserved(kwargs)
    opened = _queue(queue)
    try:
        queued = await opened.enqueue(
            name(job),
            key=key,
            timeout=wait_s + ABORT_WAIT_S,
            ttl=ttl_s,
            retries=1,
            **kwargs,
        )
        if queued is None:
            raise JobFailedError("live")
        cap = asyncio.timeout(wait_s)
        try:
            async with cap:
                await queued.refresh(until_complete=0)  # 0: no per-poll limit
        except TimeoutError:
            if not cap.expired():
                raise  # a socket's, not the cap's: Redis didn't answer
            await _abort_unless_done(opened, queued)
    except redis.UNAVAILABLE as exc:
        raise QueueUnavailableError(type(exc).__name__) from None
    if queued.status.value != "complete":
        raise JobFailedError(queued.status.value)
    return queued.result


async def finished(key: str, queue: QueueName = "inceptiq") -> str | None:
    """The final status of the job under ``key`` (``complete``, ``failed`` or
    ``aborted``), or ``None`` while it is queued, running or unknown."""
    found = await _queue(queue).job(key)
    return found.status.value if found is not None and found.completed else None


async def abort(key: str, queue: QueueName = "inceptiq") -> bool:
    """Abort the job under ``key`` and return once it has stopped: a queued one never
    runs; a running one is cancelled (``CancelledError`` inside the job), usually within
    a second, waited for at most ``ABORT_WAIT_S``. False when no job under ``key`` is
    queued or running."""
    found = await _queue(queue).job(key)
    if found is None or found.completed:
        return False
    await _queue(queue).abort(found, "aborted")
    # As saq's sweep does: wait, at most the abort marker's life, until it stops. A
    # timeout (the worker never saw it) or an expired record counts as done.
    with suppress(TimeoutError, RuntimeError):
        await found.refresh(until_complete=ABORT_WAIT_S)
    return True


async def alive() -> bool:
    """Whether a worker has reported in lately on every queue: the worker's health
    check."""
    for queue_name in QUEUES:
        info = await _queue(queue_name).info()
        if not info["workers"]:
            return False
    return True


async def pending(key: str, queue: QueueName = "inceptiq") -> bool:
    """Whether the job under ``key`` is queued or running now."""
    found = await _queue(queue).job(key)
    return found is not None and not found.completed


async def pending_args(
    key: str, queue: QueueName = "inceptiq"
) -> dict[str, Any] | None:
    """The keyword arguments of the job under ``key`` while it is queued or running
    (what it was asked to do); None otherwise. ``Any``: the job's own JSON-able
    arguments."""
    found = await _queue(queue).job(key)
    if found is None or found.completed:
        return None
    return dict(found.kwargs or {})
