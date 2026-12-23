"""The code index's layout, cache and logs (ADR 0018 §2 to §4, §7), on a bucket in
memory: the key, its validation, store, fetch (cold, hit and missing), eviction, purge
and an upload that fails. The emulator's run is ``test_index_store_int``."""

import asyncio
import json
import os
import re
import shutil
import tempfile
import time
import uuid
from pathlib import Path
from typing import cast

import pytest

from core import index_store, indexer
from core.blobs import BlobError, BlobMissing, Bucket
from core.logging import captured
from core.workspace import WorkspaceError

pytestmark = pytest.mark.anyio
ORG, PID, CID = str(uuid.uuid4()), str(uuid.uuid4()), str(uuid.uuid4())
REPO = "octo/comp"
A, B, C, D = ("a" * 40, "b" * 40, "c" * 40, "d" * 40)


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


class Memory:
    """A bucket in memory: create-only puts, whole gets."""

    def __init__(self, fail: BlobError | None = None) -> None:
        self.objects: dict[str, bytes] = {}
        self.fail = fail
        self.gets = 0
        self.bucket_gone = False
        self.slow_s = 0.0

    def check(self) -> None:
        if self.bucket_gone:
            raise BlobError("unavailable", "the bucket doesn't exist")

    def put_file(self, name: str, src: Path) -> bool:
        if self.fail:
            raise self.fail
        if name in self.objects:
            return False
        self.objects[name] = src.read_bytes()
        return True

    def get_file(self, name: str, dest: Path) -> int:
        self.gets += 1
        if name not in self.objects:
            raise BlobMissing
        dest.parent.mkdir(parents=True, exist_ok=True)
        fd, tmp = tempfile.mkstemp(dir=dest.parent, prefix=f".{dest.name}.")
        with os.fdopen(fd, "wb") as out:  # as blobs.Bucket: beside it, then renamed
            out.write(self.objects[name])
        time.sleep(self.slow_s)
        Path(tmp).replace(dest)
        return len(self.objects[name])

    def exists(self, name: str) -> bool:
        return name in self.objects

    def delete_prefix(self, prefix: str) -> int:
        gone = [n for n in self.objects if n.startswith(prefix)]
        for name in gone:
            del self.objects[name]
        return len(gone)


@pytest.fixture
def memory(tmp_path: Path) -> Memory:
    bucket = Memory()
    (tmp_path / "cache").mkdir()
    index_store.configure(cast("Bucket", bucket), tmp_path / "cache")
    return bucket


def attrs(line: dict[str, object]) -> dict[str, object]:
    return cast("dict[str, object]", line["attrs"])


async def put(commit: str, text: bytes, ref: str = REPO) -> None:
    built = index_store.build_path(PID, CID, ref)
    built.write_bytes(text)
    await index_store.store(built, ORG, PID, CID, ref, commit)


def test_the_indexer_slug_and_the_key(memory: Memory) -> None:
    del memory
    assert index_store.slug("codegraph@1.2.0+text@2") == "codegraph-1.2.0-text-2"
    held = index_store.cached_path(PID, CID, REPO, A)
    slug = index_store.slug(indexer.INDEXER)
    assert held.as_posix().endswith(f"{PID}/{CID}/octo__comp/{A}/{slug}/text.db")


@pytest.mark.parametrize(
    ("ref", "commit"),
    [("", A), (REPO, "a" * 39), (REPO, "A" * 40)],
)
async def test_a_bad_part_is_refused_and_has_no_index(
    memory: Memory, ref: str, commit: str
) -> None:
    del memory
    with pytest.raises(WorkspaceError):
        index_store.cached_path(PID, CID, ref, commit)
    with pytest.raises(index_store.IndexMissing):
        await index_store.fetch(ORG, PID, CID, ref, commit)


@pytest.mark.parametrize("ref", ["octo", "octo/a/b", "../x", "octo/c d"])
def test_any_other_ref_is_keyed_by_its_digest(memory: Memory, ref: str) -> None:
    """ADR 0019 §2: never a path from the ref itself."""
    del memory
    held = index_store.cached_path(PID, CID, ref, A).as_posix()
    assert re.search(rf"{PID}/{CID}/_ref__[0-9a-f]{{32}}/{A}/", held)


@pytest.mark.parametrize("org", ["../x", "a/b", "", ".."])
async def test_a_bad_org_is_refused_and_has_no_index(memory: Memory, org: str) -> None:
    del memory
    with pytest.raises(index_store.IndexMissing):
        await index_store.fetch(org, PID, CID, REPO, A)
    with pytest.raises(WorkspaceError):
        await index_store.stored(org, PID, CID, REPO, A)


async def test_store_uploads_once_and_leaves_the_file_warm(memory: Memory) -> None:
    with captured() as lines:
        await put(A, b"first")
        await put(A, b"second")  # a retried sync or Re-index: the stored copy stands
    (key,) = memory.objects
    slug = index_store.slug(indexer.INDEXER)
    assert key == f"{ORG}/{PID}/{CID}/octo__comp/{A}/{slug}/text.db"  # P.5: org first
    assert memory.objects[key] == b"first"
    assert await index_store.stored(ORG, PID, CID, REPO, A)
    assert not await index_store.stored(ORG, PID, CID, REPO, B)
    stored = [attrs(x) for x in lines if x["event"] == "index.stored"]
    assert [(a["bytes"], a["existed"]) for a in stored] == [(5, False), (6, True)]
    assert (await index_store.fetch(ORG, PID, CID, REPO, A)).read_bytes() == b"first"
    assert memory.gets == 0  # warm: the worker that built it never downloads it
    assert not index_store.build_path(PID, CID, REPO).exists()


async def test_fetch_downloads_once_then_hits_and_reads_its_own_commit(
    memory: Memory, tmp_path: Path
) -> None:
    await put(A, b"text at A")
    await put(B, b"text at B")
    shutil.rmtree(tmp_path / "cache")  # a cold worker
    with captured() as lines:
        got = await index_store.fetch(ORG, PID, CID, REPO, A)
    assert got.read_bytes() == b"text at A"
    assert [attrs(x)["bytes"] for x in lines if x["event"] == "index.fetched"] == [9]
    memory.objects.clear()  # a hit never asks the store
    with captured() as hit:
        assert (
            await index_store.fetch(ORG, PID, CID, REPO, A)
        ).read_bytes() == b"text at A"
    assert hit == []
    assert memory.gets == 1


async def test_a_missing_object_raises_and_warns(memory: Memory) -> None:
    del memory
    with captured() as lines, pytest.raises(index_store.IndexMissing):
        await index_store.fetch(ORG, PID, CID, REPO, A)
    assert [(x["event"], x["log_level"]) for x in lines] == [
        ("index.missing", "warning")
    ]


async def test_eviction_keeps_the_three_most_recently_used_commits(
    memory: Memory,
) -> None:
    del memory
    for n, commit in enumerate((A, B, C)):
        await put(commit, commit.encode())
        held = index_store.cached_path(PID, CID, REPO, commit)
        os.utime(held, (1000 + n, 1000 + n))
    await index_store.fetch(ORG, PID, CID, REPO, A)  # A is used now: B is the oldest
    await put(D, b"d")
    kept = {
        c for c in (A, B, C, D) if index_store.cached_path(PID, CID, REPO, c).exists()
    }
    assert kept == {A, C, D}
    assert not index_store.cached_path(PID, CID, REPO, B).parent.parent.exists()


async def test_a_failed_upload_leaves_nothing_in_the_cache(tmp_path: Path) -> None:
    failing = Memory(fail=BlobError("denied"))
    index_store.configure(cast("Bucket", failing), tmp_path)
    built = index_store.build_path(PID, CID, REPO)
    built.write_bytes(b"x")
    with captured() as lines, pytest.raises(BlobError):
        await index_store.store(built, ORG, PID, CID, REPO, A)
    assert not built.exists()
    assert not index_store.cached_path(PID, CID, REPO, A).exists()
    assert [x["error"] for x in lines] == [{"kind": "denied"}]


async def test_purge_removes_the_repo_and_spares_its_namesake(
    memory: Memory, tmp_path: Path
) -> None:
    await put(A, b"x")
    await put(A, b"y", ref="octo/comp2")
    await index_store.purge(ORG, PID, CID, REPO)
    assert [k.split("/")[3] for k in memory.objects] == ["octo__comp2"]
    assert not (tmp_path / "cache" / PID / CID / "octo__comp").exists()
    assert (tmp_path / "cache" / PID / CID / "octo__comp2").exists()
    await index_store.purge(ORG, PID, CID, None)  # the whole connection
    assert memory.objects == {}
    assert not (tmp_path / "cache" / PID / CID).exists()


async def test_two_cold_reads_at_once_both_get_a_whole_file(
    memory: Memory, tmp_path: Path
) -> None:
    await put(A, b"z" * 1000)
    shutil.rmtree(tmp_path / "cache")
    got = await asyncio.gather(
        *(index_store.fetch(ORG, PID, CID, REPO, A) for _ in "ab")
    )
    assert [p.read_bytes() for p in got] == [b"z" * 1000] * 2
    assert memory.gets == 1  # the repo's lock: the second read is a hit
    assert [p.name for p in got[0].parent.iterdir()] == ["text.db"]  # no temp left


async def test_a_copy_used_within_the_grace_window_is_never_evicted(
    memory: Memory,
) -> None:
    del memory
    for commit in (A, B, C, D):  # all used just now: a reader may hold any path
        await put(commit, commit.encode())
    assert all(
        index_store.cached_path(PID, CID, REPO, c).exists() for c in (A, B, C, D)
    )


async def test_a_404_with_no_bucket_reads_as_unavailable(memory: Memory) -> None:
    memory.bucket_gone = True
    with pytest.raises(BlobError, match="the bucket doesn't exist") as caught:
        await index_store.fetch(ORG, PID, CID, REPO, A)
    assert caught.value.kind == "unavailable"


async def test_a_fetch_past_its_limit_is_a_timeout(
    memory: Memory, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    await put(A, b"x")
    shutil.rmtree(tmp_path / "cache")
    memory.slow_s = 0.5
    monkeypatch.setattr(index_store, "FETCH_S", 0.05)
    with captured() as lines, pytest.raises(BlobError) as caught:
        await index_store.fetch(ORG, PID, CID, REPO, A)
    assert caught.value.kind == "timeout"
    assert [x["error"] for x in lines] == [{"kind": "timeout"}]
    await asyncio.sleep(0.6)  # the thread lands it meanwhile; the next read hits


async def test_an_unconfigured_worker_reads_storage_as_unavailable(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(index_store, "_state", {})
    with pytest.raises(BlobError, match="no code index storage"):
        await index_store.fetch(ORG, PID, CID, REPO, A)


async def test_a_cache_that_cant_be_written_is_a_stated_storage_failure(
    memory: Memory, monkeypatch: pytest.MonkeyPatch
) -> None:
    del memory

    def full(*_: object) -> None:
        raise OSError(28, "No space left on device")

    built = index_store.build_path(PID, CID, REPO)
    built.write_bytes(b"x")
    monkeypatch.setattr(Path, "replace", full)
    with pytest.raises(BlobError, match="cache failed") as caught:
        await index_store.store(built, ORG, PID, CID, REPO, A)
    assert caught.value.__cause__ is None
    assert not built.exists()


async def test_no_index_line_names_a_repo_a_ref_a_path_or_the_key(
    memory: Memory, tmp_path: Path
) -> None:
    with captured() as lines:
        await put(A, b"x")
        shutil.rmtree(tmp_path / "cache")
        await index_store.fetch(ORG, PID, CID, REPO, A)
        with pytest.raises(index_store.IndexMissing):
            await index_store.fetch(ORG, PID, CID, REPO, B)
    assert {x["event"] for x in lines} == {
        "index.stored",
        "index.fetched",
        "index.missing",
    }
    said = json.dumps(lines, default=str)
    for leak in ("octo", "comp", A, B, str(tmp_path), *memory.objects):
        assert leak not in said


THREE = "Kestrel-26/The Comp Team/The Comp Team"
"""A ref that isn't ``owner/name`` (ADR 0019 §2): three parts and spaces."""


async def test_a_three_part_ref_is_stored_fetched_and_purged_by_its_digest(
    memory: Memory, tmp_path: Path
) -> None:
    """Purge's prefix finds the ``_ref__`` directory's objects and spares a
    GitHub ref and another three-part ref beside it; no log line names the ref."""
    other = THREE + " 2"
    with captured() as lines:
        for ref in (THREE, other, REPO):
            await put(A, ref.encode(), ref=ref)
        shutil.rmtree(tmp_path / "cache")
        assert (await index_store.fetch(ORG, PID, CID, THREE, A)).read_bytes() == (
            THREE.encode()
        )
        await index_store.purge(ORG, PID, CID, THREE)
    kept = sorted(k.split("/")[3] for k in memory.objects)
    assert kept[0].startswith("_ref__")
    assert kept == sorted(
        [index_store.cached_path(PID, CID, other, A).parents[2].name, "octo__comp"]
    )
    assert all(not k.startswith(f"{ORG}/{PID}/{CID}/Kestrel") for k in memory.objects)
    assert not index_store.cached_path(PID, CID, THREE, A).exists()
    said = json.dumps(lines, default=str)
    for leak in ("Kestrel", "Comp Team", "The%20Comp"):
        assert leak not in said


async def test_the_idle_sweep_drops_a_three_part_refs_copy(memory: Memory) -> None:
    del memory
    await put(A, b"x", ref=THREE)
    held = index_store.cached_path(PID, CID, THREE, A)
    old = time.time() - index_store.IDLE_S - 1
    os.utime(held, (old, old))
    assert await index_store.expire() == 1
    assert not held.exists()
    assert not held.parents[2].exists()  # the empty _ref__ directory went too
