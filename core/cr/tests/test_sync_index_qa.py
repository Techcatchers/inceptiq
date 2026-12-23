"""QA for ADR 0018 on the sync world: Simulate on an exploration at
an older commit reads that commit's functions after a sync moved the repo on, an
object the bucket lost makes the next sync a real one, and the orphan sweep clears the
index cache's strays and idle copies. Same world as ``test_sync.py``."""

import os
import shutil
import time
import uuid
from pathlib import Path
from types import SimpleNamespace
from typing import Any, cast

import pytest

from core import index_store, workspace
from core.cr.prototype import inputs
from core.cr.snapshot import System
from core.integrations import sync, sync_queue
from core.integrations.tests.test_sync import REPO, World, anyio_backend, status, world
from core.tests.conftest import FILES, git

__all__ = ["anyio_backend", "world"]  # fixtures
pytestmark = [pytest.mark.integration, pytest.mark.anyio]
NET = f"{REPO}:app/commission/rates.py#net_of_credits"
AT_B = "    return max(remaining, 0)  # changed at B\n"


async def _simulate_reads(world: World, commit: str) -> str:
    """``prototype.inputs._code`` on an exploration of ``REPO`` at ``commit`` that
    chose ``net_of_credits``: the real ``text_db`` and ``by_ref``, the stored rows
    faked."""
    explored = System(
        connection_id=world.connection_id,
        system="code",
        object=REPO,
        state="done",
        commit=commit,
        error=None,
    )
    chosen = SimpleNamespace(ref=NET, rank=1)
    mapped = [SimpleNamespace(impact=SimpleNamespace(symbols=[chosen], data_models=[]))]
    fakes: dict[str, object] = {
        "snapshot": lambda _rows: object(),  # pyright: ignore[reportUnknownLambdaType]
        "mapped": lambda _row: mapped,  # pyright: ignore[reportUnknownLambdaType]
        "notes": lambda _row: {},  # pyright: ignore[reportUnknownLambdaType]
        "systems": lambda _row: [explored],  # pyright: ignore[reportUnknownLambdaType]
    }
    with pytest.MonkeyPatch.context() as m:
        for name, fake in fakes.items():
            m.setattr(inputs, name, fake)
        bundle = SimpleNamespace(
            explorations=[],
            cr=SimpleNamespace(org_id=world.org_id, project_id=world.project_id),
        )
        out, read = await inputs._code(cast("Any", bundle))  # pyright: ignore[reportPrivateUsage]
    assert read == [REPO]
    (sent,) = out
    assert sent.ref.commit == commit
    (piece,) = sent.pieces
    return "".join(piece.lines)


async def test_simulate_at_an_older_commit_reads_that_commits_functions(
    world: World, tmp_path: Path
) -> None:
    """ADR 0018's latent bug: an exploration at A, a sync to B, then Simulate. It must
    read A's ``net_of_credits``, from a cold cache too, and B's at B."""
    await sync.sync_resource(**world.args)
    a = world.head
    rates = FILES["app/commission/rates.py"].replace("    return remaining\n", AT_B)
    (world.remote / "app/commission/rates.py").write_text(rates)
    git(world.remote, "commit", "-qam", "fix: never below zero")
    world.head = b = git(world.remote, "rev-parse", "HEAD")
    await sync.sync_resource(**world.args)
    assert (await status(world))["sha"] == b
    assert await index_store.stored(*world.ids, REPO, a)
    assert await index_store.stored(*world.ids, REPO, b)
    assert world.left() == []  # B's sync cloned afresh and kept nothing (phase 2)
    shutil.rmtree(tmp_path / "cache")  # a cold worker: both come from the bucket
    at_a = await _simulate_reads(world, a)
    assert "return remaining" in at_a
    assert "changed at B" not in at_a
    assert "changed at B" in await _simulate_reads(world, b)


async def test_simulate_on_a_commit_the_bucket_never_held_raises_index_missing(
    world: World,
) -> None:
    await sync.sync_resource(**world.args)
    with pytest.raises(index_store.IndexMissing):
        await _simulate_reads(world, "f" * 40)


async def test_an_object_the_bucket_lost_makes_the_next_sync_real(
    world: World, tmp_path: Path
) -> None:
    """ADR 0018 §3: ``unchanged`` asks the bucket, so a purged or expired object is
    rebuilt even though the status still holds the SHA and the indexer."""
    await sync.sync_resource(**world.args)
    world.bucket.delete_prefix(f"{world.org_id}/")  # the lifecycle rule, or a purge
    shutil.rmtree(tmp_path / "cache")
    await sync.sync_resource(**world.args)
    assert (await status(world))["status"] == "ok"  # not "unchanged"
    assert await index_store.stored(*world.ids, REPO, world.head)
    assert len(world.checkouts) == 2


async def test_the_orphan_sweep_clears_the_index_cache_too(
    world: World, tmp_path: Path
) -> None:
    await sync.sync_resource(**world.args)
    pid, cid = str(world.project_id), str(world.connection_id)
    kept = index_store.cached_path(pid, cid, REPO, world.head)
    stray = tmp_path / "cache" / str(uuid.uuid4()) / str(uuid.uuid4()) / "acme__gone"
    (stray / ("e" * 40) / "ix").mkdir(parents=True)
    (stray / ("e" * 40) / "ix" / "text.db").write_bytes(b"gone")
    await sync_queue.recover()
    assert kept.is_file()
    assert not stray.exists()


def _age(path: Path, seconds: float) -> None:
    then = time.time() - seconds
    os.utime(path, (then, then))


async def test_the_sweep_expires_idle_copies_and_stale_scratch_only(
    world: World,
) -> None:
    """ADR 0018 P.7 and P.3: at the sweep, a copy unused past ``IDLE_S`` goes and one
    used within ``GRACE_S`` stays; an ``iq-sync-*`` directory older than
    ``SCRATCH_STALE_S`` goes, a fresh one stays, and another name stays however old."""
    await sync.sync_resource(**world.args)
    pid, cid = str(world.project_id), str(world.connection_id)
    idle = index_store.cached_path(pid, cid, REPO, world.head)
    recent = index_store.cached_path(pid, cid, REPO, "d" * 40)
    recent.parent.mkdir(parents=True)
    recent.write_bytes(b"used a minute ago")
    _age(idle, index_store.IDLE_S + 1)
    _age(recent, 60)
    dead, live, other = (
        world.scratch / name
        for name in (
            f"{workspace.SCRATCH_PREFIX}dead",
            f"{workspace.SCRATCH_PREFIX}x",
            "a",
        )
    )
    for made in (dead, live, other):
        (made / "tree").mkdir(parents=True)
    _age(dead, workspace.SCRATCH_STALE_S + 1)
    _age(other, 10 * workspace.SCRATCH_STALE_S)
    await sync.sweep_orphans()
    assert not idle.exists()
    assert not idle.parent.parent.exists()  # the commit's directory went with it
    assert recent.is_file()
    assert (dead.exists(), live.is_dir(), other.is_dir()) == (False, True, True)
