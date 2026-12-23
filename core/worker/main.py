"""The worker (ADR 0004 §4, ADR 0005 §5, ADR 0011 §3): four saq workers in one
process, with no HTTP server: one on the ``inceptiq`` queue (the CR loop,
``IQ_WORKER_CONCURRENCY`` at once), one on the ``index`` queue (the graph's syncs of
repos and planning models, ``IQ_INDEX_CONCURRENCY``), one on the ``tickets`` queue
(ticket projects, ``TICKET_CONCURRENCY``, with the 30-second tick) and one on the
``trial`` queue (Try your own, two at once; ADR 0012 §9).
The first runs the startup re-enqueue, and again every ``RECOVER_CRON``, which also
picks up the work of a worker that died.

``python -m core.worker`` runs it until SIGTERM; ``python -m core.worker --check`` is
its health check (``core.worker.health``). ``REDIS_URL`` and ``DATABASE_URL`` are required: unset or
unreachable, it doesn't start. With a code plugin enabled, nor does it without the
code index's tools (ADR 0005 §7): ``git``, ``codegraph`` and SQLite's FTS5; nor
without its runner and storage (ADR 0018 §5 and P.4): ``IQ_INDEX_RUNNER`` (unset is
``local`` in development only), ``IQ_INDEX_BUCKET``, reachable, and
``IQ_INDEX_CACHE_DIR``. With a code or planning plugin enabled, PROTOLAB can read a
system's logic and run code for it, so ``IQ_SANDBOX_URL`` is required too (ADR 0012
§2).
"""

import asyncio
import os
import shutil
import signal
import sqlite3
import tempfile
from contextlib import closing
from pathlib import Path

from core import blobs, index_store, llm, queue, tracing
from core.agents.logiq import linker
from core.cr import explore_map, intake, prototype, rederive, suggest
from core.cr.explore import explore
from core.cr.external import receive
from core.cr.understand import understand
from core.db import dispose_engine, init_engine
from core.integrations import Registry, sync, sync_queue, ticket_sync
from core.logging import configure_logging, get_logger
from core.settings import Settings

JOBS: list[queue.Job] = [
    understand,
    explore,
    suggest.suggest,
    prototype.simulate,
    rederive.rederive,
]
INDEX_JOBS = sync_queue.INDEX_JOBS
RECOVER_CRON = "*/5 * * * *"
TICKET_CONCURRENCY = 2
log = get_logger("worker")


async def recover() -> None:
    """The re-enqueue, at startup and every ``RECOVER_CRON``: LOGIQ's unfinished runs and
    the CRs waiting to explore, repos left queued or running (ADR 0005 §5), then CRs in
    business review whose fingerprint never simulated (ADR 0012 §8.5). Every half runs
    even if one fails; each failure is logged, and the first is raised at the end."""
    failures: list[Exception] = []
    halves = (
        ("cr", intake.recover),
        ("code_index", sync_queue.recover),
        ("simulation", prototype.recover),
    )
    for name, half in halves:
        try:
            await half()
        except Exception as exc:  # noqa: BLE001 - the other half still runs
            failures.append(exc)
            log.error(
                "worker.recover",
                outcome="error",
                error={"kind": type(exc).__name__},
                attrs={"half": name},
            )
    if failures:
        raise failures[0]


def check_tools() -> None:
    """The code index's tools at boot.

    Raises:
        RuntimeError: ``git`` or ``codegraph`` isn't on the PATH, or this SQLite has no
            FTS5.
    """
    for tool in ("git", "codegraph"):
        if shutil.which(tool) is None:
            msg = f"{tool} is not on the PATH: the code index needs it"
            raise RuntimeError(msg)
    try:
        with closing(sqlite3.connect(":memory:")) as con:
            con.execute("CREATE VIRTUAL TABLE t USING fts5(x)")
    except sqlite3.OperationalError:
        msg = "this Python's SQLite has no FTS5: the code text search needs it"
        raise RuntimeError(msg) from None


def check_index(settings: Settings) -> None:
    """The code index's runner and storage at boot (ADR 0018 §5 and P.4): the runner is
    ``local`` (or unset in development), the bucket and the cache are set, the cache
    sits apart from the temporary directory where syncs clone (D3), and the bucket
    answers; then ``index_store`` is configured.

    Raises:
        RuntimeError: The runner is unset outside development or is ``job``, a setting
            is missing, the cache and the temporary directory overlap, the bundled
            store is set outside development without ``IQ_INDEX_BUNDLED_STORE`` (or the
            setting without its store), or the bucket can't be used (missing, no
            permission or no credentials).
    """
    development = settings.environment == "development"
    if settings.index_runner == "job":
        msg = "IQ_INDEX_RUNNER=job isn't built yet (ADR 0018 phase 3)"
        raise RuntimeError(msg)
    if settings.index_runner is None and not development:
        msg = (
            "IQ_INDEX_RUNNER is required outside development: local clones and "
            "indexes source on this worker"
        )
        raise RuntimeError(msg)
    if settings.index_bundled_store and not os.environ.get("STORAGE_EMULATOR_HOST"):
        msg = "IQ_INDEX_BUNDLED_STORE needs STORAGE_EMULATOR_HOST, the store's address"
        raise RuntimeError(msg)
    if settings.index_bucket is None:
        msg = "IQ_INDEX_BUCKET is required: the code index is stored there"
        raise RuntimeError(msg)
    cache = settings.index_cache_dir
    if cache is None:
        msg = "IQ_INDEX_CACHE_DIR is required: the worker caches the code index there"
        raise RuntimeError(msg)
    held, scratch = cache.resolve(), Path(tempfile.gettempdir()).resolve()
    if held.is_relative_to(scratch) or scratch.is_relative_to(held):
        msg = (
            "IQ_INDEX_CACHE_DIR must be apart from the temporary directory (TMPDIR): "
            "the cache's sweeps would reach a sync's clone"
        )
        raise RuntimeError(msg)
    try:
        bucket = blobs.Bucket(
            settings.index_bucket,
            bundled=development or settings.index_bundled_store,
        )
        bucket.check()
    except blobs.BlobError as exc:
        msg = f"IQ_INDEX_BUCKET can't be used: {exc}"
        raise RuntimeError(msg) from exc
    index_store.configure(bucket, cache)


def enabled(registry: Registry, category: str) -> bool:
    """Whether an enabled plugin is of ``category``: ``code`` means the worker indexes
    repos, ``planning`` that it may embed line items."""
    on = registry.modes()
    return any(m.category == category and m.id in on for m in registry.manifests())


async def run(stop: asyncio.Event) -> None:
    settings = Settings()
    configure_logging(
        json_format=settings.log_format == "json", level=settings.log_level
    )
    traces = tracing.configure()  # a malformed setting stops the worker here
    registry: Registry | None = None
    try:
        registry = Registry.load(
            settings.plugins_enabled, os.environ, guard=settings.guard
        )
        code = enabled(registry, "code")
        if settings.plan_embeddings and enabled(registry, "planning"):
            llm.check_alias("embed")  # an unset variable stops the worker, not a sync
        planning = enabled(registry, "planning")
        if code or planning:  # LOGIQ's Linker maps every CR's code and models
            llm.check_alias(linker.LINKER.model)
        llm.router()  # every alias's variables and effort, named: not a run_failed later
        if code:
            check_tools()
        prototype.configure(  # no IQ_SANDBOX_URL with a system to read stops it here
            settings.sandbox_url,
            runs_code=code or planning,
            embeddings=settings.plan_embeddings and planning,
        )
        if code:
            check_index(settings)  # no runner, bucket, cache or access stops it here
        sync.configure(
            registry,
            redis_url=settings.redis_url,
            index_slots=settings.index_concurrency,
            plan_embeddings=settings.plan_embeddings,
            on_synced=suggest.on_synced,
        )
        ticket_sync.configure(on_tickets=receive)
        explore_map.configure(
            registry, plan_embeddings=settings.plan_embeddings and planning
        )
        init_engine(settings.database_url, echo=settings.db_echo)
        await queue.connect(settings.redis_url)
        async with (
            queue.worker(  # first, so its sweep frees a dead worker's keys
                INDEX_JOBS, queue="index", concurrency=settings.index_concurrency
            ),
            queue.worker(
                sync_queue.TICKET_JOBS,
                queue="tickets",
                concurrency=TICKET_CONCURRENCY,
                cron=[(sync_queue.tick, sync_queue.TICK_CRON)],
            ),
            queue.worker([prototype.try_job], queue="trial", concurrency=2),
            queue.worker(
                JOBS,
                startup=recover,
                concurrency=settings.worker_concurrency,
                cron=[(recover, RECOVER_CRON)],
            ),
        ):
            jobs = len(JOBS) + len(INDEX_JOBS) + len(sync_queue.TICKET_JOBS) + 1
            log.info("app.started", service="worker", jobs=jobs, tracing=traces)
            await stop.wait()
    finally:
        await queue.disconnect()
        await dispose_engine()
        if registry is not None:
            await registry.aclose()


async def main() -> None:
    stop = asyncio.Event()
    loop = asyncio.get_running_loop()
    for signum in (signal.SIGTERM, signal.SIGINT):
        loop.add_signal_handler(signum, stop.set)
    await run(stop)
