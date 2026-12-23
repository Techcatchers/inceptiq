"""The sync job's reliability (ADR 0005 §5): a repo that leaves the scope mid-sync,
a dead worker's job swept and reconciled by the cron, a cancellation mid-index, the
orphan sweep and a switched-off connection. Same world as ``test_sync.py``."""

import asyncio
import os
import threading
import uuid
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
from pathlib import Path

import pytest

from core import index_store, indexer, queue
from core.blobs import BlobError
from core.db import new_session, session_scope
from core.db.repos import connections, graph
from core.db.rows import IntegrationScope
from core.indexer import Index
from core.integrations import indexing, sync, sync_queue
from core.integrations.tests.test_sync import (
    REPO,
    World,
    anyio_backend,
    fake_index,
    status,
    world,
)
from core.logging import captured
from core.redis import connect as connect_redis
from core.tests.conftest import FILES

__all__ = ["anyio_backend", "world"]  # fixtures
pytestmark = [pytest.mark.integration, pytest.mark.anyio]


async def settled(w: World) -> str:
    """The repo's status once no job holds it: polled, as ``jobs.wait`` polls."""
    async with asyncio.timeout(30):
        while True:
            found = await status(w)
            if found["status"] not in sync_queue.BUSY:
                return str(found["status"])
            await asyncio.sleep(0.05)


@pytest.mark.parametrize("purge_fails", [False, True])
async def test_a_repo_that_leaves_the_scope_mid_sync_leaves_nothing_behind(
    world: World, monkeypatch: pytest.MonkeyPatch, purge_fails: bool
) -> None:
    """ADR 0018: the stored index goes too; a purge the bucket refuses is logged and
    the run still settles as skipped, with no clone left (phase 2)."""
    if purge_fails:

        async def refused(*_: object) -> None:
            raise BlobError("unavailable")

        monkeypatch.setattr(index_store, "purge", refused)

    @asynccontextmanager
    async def removed_meanwhile(url: str, limit: int) -> AsyncGenerator[None]:
        del url, limit
        async with session_scope() as s:  # what saving the scope does, mid-index
            empty = IntegrationScope(resources=[])
            pid, cid = world.project_id, world.connection_id
            await connections.put_scope(s, pid, cid, scope=empty, enabled=True)
            await connections.drop_sync(s, pid, cid, [REPO])
        yield

    monkeypatch.setattr(indexer, "slot", removed_meanwhile)
    with captured() as lines:
        await sync.sync_resource(**world.args)
    async with session_scope() as s:
        assert await graph.impact_facts(s, world.project_id, paths=list(FILES)) == []
        row = await connections.get_connection(s, world.project_id, world.connection_id)
    assert row is not None
    assert row.sync.get("resources") == {}
    assert world.left() == []
    assert world.repo.exists() is purge_fails  # the cached copy goes with the object
    stored = await index_store.stored(*world.ids, REPO, world.head)
    assert stored is purge_fails  # ADR 0018: left for the lifecycle rule only then
    (event,) = [line for line in lines if line["event"] == "plugin.sync"]
    assert (event["outcome"], event["attrs"]) == ("skipped", {"status": "skipped"})


async def test_a_dead_workers_sync_is_swept_and_reconciled_by_the_cron(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(sync, "HEARTBEAT_S", 1)
    async with new_session() as s:
        row = await connections.get_connection(s, world.project_id, world.connection_id)
        assert row is not None
        await sync_queue.enqueue_syncs(s, row, [REPO])
    # A worker takes the job and dies: it never reports in again.
    index = queue._queue("index")  # pyright: ignore[reportPrivateUsage]
    dead = await index.dequeue()
    assert dead is not None
    await dead.update(
        status=type(dead.status)("active"), attempts=1, started=dead.queued
    )
    client = await connect_redis(os.environ["REDIS_URL"])
    await client.delete(index._sweep)  # pyright: ignore
    await client.aclose()
    async with session_scope() as s:
        await connections.set_sync(
            s, world.project_id, world.connection_id, REPO, {"status": "running"}
        )
    every_second = [(sync_queue.recover, "* * * * * *")]
    async with (
        queue.worker(sync_queue.INDEX_JOBS, queue="index", sweep_s=1),
        queue.worker([], cron=every_second, sweep_s=1),
    ):
        assert await settled(world) == "ok"
    assert world.checkouts == [REPO]


async def test_a_sync_cancelled_mid_index_is_stored_failed_and_reraised(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    started, release = threading.Event(), threading.Event()

    def slow_index(tree: Path) -> Index:
        started.set()
        release.wait(10)
        return fake_index(tree)

    monkeypatch.setattr(indexer, "index", slow_index)
    monkeypatch.setattr(indexer, "SLOT_KEY", f"iq:test:slot:{uuid.uuid4()}:{{}}")
    task = asyncio.create_task(sync.sync_resource(**world.args))
    assert await asyncio.to_thread(started.wait, 10)
    task.cancel()
    release.set()  # the run's finally waits for the indexer's thread (D1)
    with captured() as lines, pytest.raises(asyncio.CancelledError):
        await task
    assert world.left() == []  # ADR 0018 P.3: the shielded finally ran
    got = await status(world)
    assert (got["status"], got["error"], got["sha"]) == (
        "failed",
        "the worker stopped",
        None,
    )
    (event,) = [line for line in lines if line["event"] == "plugin.sync"]
    assert (event["outcome"], event["error"]) == ("error", {"kind": "CancelledError"})
    client = await connect_redis(os.environ["REDIS_URL"])
    slots = [indexer.SLOT_KEY.format(i) for i in range(2)]  # the world has two
    assert await client.exists(*slots) == 0
    await client.aclose()


@pytest.mark.parametrize("outlives", [False, True])
async def test_a_step_still_writing_after_a_cancel_leaves_no_scratch(
    world: World, monkeypatch: pytest.MonkeyPatch, outlives: bool
) -> None:
    """ADR 0018 D1: a cancel can't stop the indexer's thread, which writes
    ``tree/late.py`` once released. The run waits for it before removing the scratch;
    one that outlives ``STOP_S`` removes the scratch itself when it ends."""
    started, release = threading.Event(), threading.Event()

    def late_index(tree: Path) -> Index:
        started.set()
        release.wait(10)
        (tree / "late.py").write_text("x = 1\n")
        return fake_index(tree)

    monkeypatch.setattr(indexer, "index", late_index)
    monkeypatch.setattr(indexer, "SLOT_KEY", f"iq:test:slot:{uuid.uuid4()}:{{}}")
    if outlives:
        monkeypatch.setattr(indexing, "STOP_S", 0.05)
    task = asyncio.create_task(sync.sync_resource(**world.args))
    assert await asyncio.to_thread(started.wait, 10)
    task.cancel()
    if not outlives:
        release.set()  # it writes while the run's finally waits for it
    with pytest.raises(asyncio.CancelledError):
        await task
    if outlives:
        assert world.left() != []  # still the thread's: never removed under it
        release.set()
        async with asyncio.timeout(10):
            while world.left():  # noqa: ASYNC110 - the disk has no event to await
                await asyncio.sleep(0.01)
    assert world.left() == []


async def test_the_reconcile_deletes_directories_no_scope_holds(world: World) -> None:
    await sync.sync_resource(**world.args)
    stray = world.cache / str(uuid.uuid4()) / str(uuid.uuid4()) / "acme__gone"
    (stray / ("e" * 40)).mkdir(parents=True)
    await sync_queue.recover()
    assert world.repo.is_dir()
    assert not stray.exists()


async def test_a_switched_off_connections_repo_is_skipped_and_keeps_its_index(
    world: World,
) -> None:
    await sync.sync_resource(**world.args)
    async with session_scope() as s:
        scope = IntegrationScope(resources=[REPO])
        pid, cid = world.project_id, world.connection_id
        await connections.put_scope(s, pid, cid, scope=scope, enabled=False)
    with captured() as lines:
        await sync.sync_resource(**world.args)
    got = await status(world)
    assert (got["status"], got["sha"]) == ("ok", world.head)
    (event,) = [line for line in lines if line["event"] == "plugin.sync"]
    assert event["outcome"] == "skipped"
