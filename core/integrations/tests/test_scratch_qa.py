"""QA for ADR 0018 phase 2's scratch directory (P.3, P.10), on Postgres, Redis and the
storage emulator, with real git over ``file://`` remotes: what a sync leaves on disk
when it is cancelled or times out while git runs, a second sync at a new commit, two
syncs at once and a queued purge. The hostile repo is ``test_scratch_hostile_qa.py``.
Same world as ``test_sync.py``; the indexer is faked from the AST."""

import asyncio
import os
import sqlite3
import subprocess
import threading
import uuid
from collections.abc import Callable
from contextlib import closing
from pathlib import Path

import pytest

from core import codetext, index_store, indexer, queue, workspace
from core.db import new_session, session_scope
from core.db.repos import connections, graph
from core.integrations import sync, sync_queue
from core.integrations.tests.test_sync import (
    REPO,
    World,
    anyio_backend,
    fake_index,
    status,
    world,
)
from core.tests.conftest import commit, git
from core.tests.jobs import wait

__all__ = ["anyio_backend", "world"]  # fixtures
pytestmark = [pytest.mark.integration, pytest.mark.anyio]


def _fast_import(repo: Path, files: dict[str, bytes]) -> str:
    """One commit holding ``files``, written by ``git fast-import`` (seconds for 30k)."""
    git(repo.parent, "init", "-q", "-b", "main", str(repo))
    body = bytearray()
    for i, data in enumerate(files.values(), 1):
        body += b"blob\nmark :%d\ndata %d\n%s\n" % (i, len(data), data)
    body += b"commit refs/heads/main\ncommitter A <a@example.com> 1700000000 +0000\n"
    body += b"data 4\ninit\n"
    for i, path in enumerate(files, 1):
        body += b"M 100644 :%d %s\n" % (i, path.encode())
    subprocess.run(
        ["git", "fast-import", "--quiet"],  # noqa: S607
        cwd=repo,
        input=bytes(body) + b"\n",
        check=True,
    )
    return git(repo, "rev-parse", "main")


@pytest.fixture(scope="session")
def wide_remote(tmp_path_factory: pytest.TempPathFactory) -> tuple[Path, str]:
    """30,000 small files: a checkout that takes git a second or two."""
    repo = tmp_path_factory.mktemp("wide") / "remote"
    files = {f"d{i % 300}/f{i}.py": b"y = %d\n" % i * 40 for i in range(30_000)}
    return repo, _fast_import(repo, files)


@pytest.fixture(scope="session")
def heavy_remote(tmp_path_factory: pytest.TempPathFactory) -> tuple[Path, str]:
    """200 MB of incompressible blobs: a transfer that takes git most of a second."""
    repo = tmp_path_factory.mktemp("heavy") / "remote"
    files = {f"b/f{i}.bin": os.urandom(512 << 10) for i in range(400)}
    return repo, _fast_import(repo, files)


def _watch_clone(monkeypatch: pytest.MonkeyPatch) -> threading.Event:
    """Set once ``workspace.clone``'s thread has ended, however it ended: an asyncio
    cancel never stops the thread, only the await on it."""
    done, real = threading.Event(), workspace.clone

    def clone(*args: object, **kwargs: object) -> Path:
        try:
            return real(*args, **kwargs)  # pyright: ignore[reportArgumentType]
        finally:
            done.set()

    monkeypatch.setattr(workspace, "clone", clone)
    return done


async def _until(found: Callable[[], bool], timeout_s: float = 30) -> None:
    async with asyncio.timeout(timeout_s):
        while not found():  # noqa: ASYNC110 - the disk has no event to await
            await asyncio.sleep(0.005)


MID = {
    "transfer": "iq-sync-*/tree/.git/objects/pack/tmp_*",  # index-pack is writing
    "checkout": "iq-sync-*/tree/d1*",  # the work tree is being written
}


@pytest.mark.parametrize("phase", ["transfer", "checkout"])
async def test_a_sync_cancelled_while_git_runs_leaves_no_scratch(
    world: World,
    monkeypatch: pytest.MonkeyPatch,
    wide_remote: tuple[Path, str],
    heavy_remote: tuple[Path, str],
    phase: str,
) -> None:
    """P.3: the ``finally`` removes the scratch "on cancellation (the job's timeout or
    the worker stopping)". Checked once git, which the cancel can't stop, has exited."""
    world.remote, world.head = heavy_remote if phase == "transfer" else wide_remote
    done = _watch_clone(monkeypatch)
    task = asyncio.create_task(sync.sync_resource(**world.args))
    await _until(lambda: any(world.scratch.glob(MID[phase])))
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task
    assert await asyncio.to_thread(done.wait, 60)
    assert (await status(world))["error"] == "the worker stopped"
    assert world.left() == []


async def test_a_sync_timing_out_mid_checkout_leaves_no_scratch(
    world: World, monkeypatch: pytest.MonkeyPatch, wide_remote: tuple[Path, str]
) -> None:
    world.remote, world.head = wide_remote
    monkeypatch.setattr(sync, "TIMEOUT_S", 1)  # the checkout alone takes longer
    monkeypatch.setattr(sync, "HEARTBEAT_S", 0)  # off: it must be under the timeout
    done = _watch_clone(monkeypatch)
    async with new_session() as s:
        row = await connections.get_connection(s, world.project_id, world.connection_id)
        assert row is not None
        await sync_queue.enqueue_syncs(s, row, [REPO])
    async with queue.worker(sync_queue.INDEX_JOBS, queue="index"):
        await wait(world.key, timeout_s=60, queue_name="index")
    assert await asyncio.to_thread(done.wait, 60)
    assert (await status(world))["error"] == "timed out"
    assert world.left() == []


async def test_a_sync_timing_out_mid_index_leaves_no_scratch(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The job's timeout while a (stubbed, blocked) indexer runs: stored as timed out,
    and the scratch is gone once the indexer's thread lets go."""
    started, release = threading.Event(), threading.Event()

    def blocked(tree: Path) -> object:
        started.set()
        release.wait(30)
        return fake_index(tree)

    monkeypatch.setattr(indexer, "index", blocked)
    monkeypatch.setattr(sync, "TIMEOUT_S", 2)
    monkeypatch.setattr(sync, "HEARTBEAT_S", 0)
    async with new_session() as s:
        row = await connections.get_connection(s, world.project_id, world.connection_id)
        assert row is not None
        await sync_queue.enqueue_syncs(s, row, [REPO])
    async with queue.worker(sync_queue.INDEX_JOBS, queue="index"):
        await wait(world.key, timeout_s=60, queue_name="index")
    release.set()
    assert started.is_set()
    got = await status(world)
    assert (got["status"], got["error"], got["sha"]) == ("failed", "timed out", None)
    assert world.left() == []


async def test_a_second_sync_at_a_new_commit_needs_no_prior_clone(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    """P.10: sync at A, add B to the remote, sync again: B is stored and loaded, from a
    clone made fresh in an empty scratch."""
    a = world.head
    await sync.sync_resource(**world.args)
    assert world.left() == []
    world.head = b = commit(
        world.remote, {"app/new.py": "def added():\n    pass\n"}, "feat: b"
    )
    fresh: list[bool] = []
    real = workspace.clone

    def clone(dest: Path, **kwargs: str) -> Path:
        fresh.append(list(dest.iterdir()) == [])
        return real(dest, **kwargs)

    monkeypatch.setattr(workspace, "clone", clone)
    await sync.sync_resource(**world.args)
    got = await status(world)
    assert (got["status"], got["sha"]) == ("ok", b)
    assert fresh == [True]
    assert world.left() == []
    oid, pid, cid = world.ids
    assert await index_store.stored(oid, pid, cid, REPO, b)
    assert await index_store.stored(oid, pid, cid, REPO, a)  # immutable: A stays
    async with session_scope() as s:
        facts = await graph.impact_facts(s, world.project_id, paths=["app/new.py"])
    assert [f.commit for f in facts] == [b]


async def test_a_sync_cancelled_mid_build_leaves_no_build_in_the_cache(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    started, release, done = threading.Event(), threading.Event(), threading.Event()
    real = codetext.build

    def slow(tree: Path, dest: Path, nodes: object) -> dict[str, int]:
        try:
            got = real(tree, dest, nodes)  # pyright: ignore[reportArgumentType]
            started.set()
            release.wait(30)  # the cancel lands while this thread is still running
            return got
        finally:
            done.set()

    monkeypatch.setattr(codetext, "build", slow)
    task = asyncio.create_task(sync.sync_resource(**world.args))
    assert await asyncio.to_thread(started.wait, 30)
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task
    release.set()
    assert await asyncio.to_thread(done.wait, 30)
    assert world.left() == []
    await sync.sweep_orphans()  # nor does the sweep take it
    assert list(world.cache.rglob("text.db.build*")) == []


async def test_two_syncs_of_one_repo_at_once_each_clean_up(world: World) -> None:
    """The queue's key keeps this from happening (``test_the_same_repo_queued_twice``);
    run directly, as two workers would if the key were lost: each run has its own
    scratch, both settle, the stored copy is whole SQLite and nothing is left."""
    world.head = commit(world.remote, {"app/two.py": "def two():\n    pass\n"}, "feat")
    await asyncio.gather(*(sync.sync_resource(**world.args) for _ in "ab"))
    assert (await status(world))["status"] == "ok"
    assert world.left() == []
    (cached,) = world.cache.rglob("text.db")
    with closing(sqlite3.connect(f"{cached.as_uri()}?mode=ro", uri=True)) as con:
        assert con.execute("PRAGMA integrity_check").fetchone() == ("ok",)
    assert list(world.cache.rglob("text.db.build*")) == []


async def test_a_queued_purge_carries_the_org_and_spares_another_orgs_prefix(
    world: World, tmp_path: Path
) -> None:
    """P.5: disconnect's ``enqueue_purge`` takes the org from the row; the job deletes
    that org's prefix and the cache only."""
    await sync.sync_resource(**world.args)
    oid, pid, cid = world.ids
    theirs = f"{uuid.uuid4()}/{pid}/{cid}/acme__billing/{world.head}/x/text.db"
    (tmp_path / "theirs").write_bytes(b"theirs")
    assert await asyncio.to_thread(world.bucket.put_file, theirs, tmp_path / "theirs")
    async with session_scope() as s:
        await connections.delete_connection(s, world.project_id, world.connection_id)
    await sync_queue.enqueue_purge(world.org_id, world.project_id, world.connection_id)
    async with queue.worker(sync_queue.INDEX_JOBS, queue="index"):
        assert (
            await wait(f"purge:{cid}:*", timeout_s=60, queue_name="index") == "complete"
        )
    assert not await index_store.stored(oid, pid, cid, REPO, world.head)
    assert await asyncio.to_thread(world.bucket.exists, theirs)
    assert not world.repo.parent.exists()


async def test_a_cache_at_the_temporary_directory_never_sweeps_a_live_scratch(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    index_store.configure(world.bucket, world.scratch)  # IQ_INDEX_CACHE_DIR=/tmp
    theirs = world.scratch / "other-tool" / "a" / "b"
    theirs.mkdir(parents=True)
    (theirs / "keep.txt").write_text("not ours")
    started, release = threading.Event(), threading.Event()

    def blocked(tree: Path) -> object:
        started.set()
        release.wait(30)
        return fake_index(tree)

    monkeypatch.setattr(indexer, "index", blocked)
    task = asyncio.create_task(sync.sync_resource(**world.args))
    try:
        assert await asyncio.to_thread(started.wait, 30)
        await sync.sweep_orphans()  # the 5-minute cron, mid-sync
        live = list(world.scratch.glob("iq-sync-*/tree/app/commission/rates.py"))
        kept = (theirs / "keep.txt").is_file()
    finally:
        release.set()
        await task
    assert (len(live), kept) == (1, True)
