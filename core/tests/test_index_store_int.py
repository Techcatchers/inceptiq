"""The storage facade and the code index against the storage emulator (ADR 0018 §1 to
§4): create-only puts, a resumable upload over 8 MB, whole downloads, prefixes, a
missing bucket, a reader at an older commit, a hit with the object gone, concurrent
cold reads and purge. ``make up`` runs the emulator."""

import asyncio
import hashlib
import os
import shutil
import uuid
from pathlib import Path

import pytest

from core import index_store
from core.blobs import BlobError, BlobMissing, Bucket
from core.tests.storage import EMULATOR, new_bucket

pytestmark = [pytest.mark.integration, pytest.mark.anyio]
ORG, PID, CID = str(uuid.uuid4()), str(uuid.uuid4()), str(uuid.uuid4())
REPO = "octo/comp"
A, B = "a" * 40, "b" * 40


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


@pytest.fixture
async def bucket(monkeypatch: pytest.MonkeyPatch) -> Bucket:
    made = await new_bucket(monkeypatch)
    made.check()
    return made


async def test_a_create_only_put_refuses_a_second_write(
    bucket: Bucket, tmp_path: Path
) -> None:
    first, second = tmp_path / "first", tmp_path / "second"
    first.write_bytes(b"first")
    second.write_bytes(b"second")
    assert bucket.put_file("k/text.db", first) is True
    assert bucket.put_file("k/text.db", second) is False  # the store's 412
    assert bucket.get_file("k/text.db", tmp_path / "got") == 5
    assert (tmp_path / "got").read_bytes() == b"first"


async def test_a_file_over_8_mb_goes_up_resumably_and_comes_back_whole(
    bucket: Bucket, tmp_path: Path
) -> None:
    big = tmp_path / "big"
    big.write_bytes(os.urandom(9 * 1024 * 1024))
    assert bucket.put_file("big/text.db", big) is True
    dest = tmp_path / "cache" / "text.db"
    assert bucket.get_file("big/text.db", dest) == big.stat().st_size
    assert hashlib.sha256(dest.read_bytes()).digest() == (
        hashlib.sha256(big.read_bytes()).digest()
    )
    assert [p.name for p in dest.parent.iterdir()] == ["text.db"]  # no temp file left
    assert bucket.put_file("big/text.db", big) is False  # immutable once written


async def test_exists_missing_and_prefixes(bucket: Bucket, tmp_path: Path) -> None:
    src = tmp_path / "src"
    src.write_bytes(b"x")
    for name in ("p/c/o__n/1/text.db", "p/c/o__n/2/text.db", "p/c/o__n2/1/text.db"):
        bucket.put_file(name, src)
    assert bucket.exists("p/c/o__n/1/text.db")
    assert not bucket.exists("p/c/o__n/9/text.db")
    with pytest.raises(BlobMissing):
        bucket.get_file("p/c/o__n/9/text.db", tmp_path / "nope")
    assert not (tmp_path / "nope").exists()
    assert bucket.delete_prefix("p/c/o__n/") == 2
    assert bucket.exists("p/c/o__n2/1/text.db")  # the trailing / spares its namesake


async def test_a_bucket_that_doesnt_exist_is_unavailable(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("STORAGE_EMULATOR_HOST", EMULATOR)
    absent = Bucket(f"iq-absent-{uuid.uuid4().hex[:8]}", bundled=True)
    with pytest.raises(BlobError, match="the bucket doesn't exist") as caught:
        absent.check()
    assert caught.value.kind == "unavailable"


async def _put(commit: str, text: bytes) -> None:
    built = index_store.build_path(PID, CID, REPO)
    built.write_bytes(text)
    await index_store.store(built, ORG, PID, CID, REPO, commit)


async def test_each_commit_reads_its_own_index_and_a_hit_never_asks(
    bucket: Bucket, tmp_path: Path
) -> None:
    cache = tmp_path / "cache"
    cache.mkdir()
    index_store.configure(bucket, cache)
    await _put(A, b"text at A")
    await _put(B, b"text at B")
    assert await index_store.stored(ORG, PID, CID, REPO, A)
    shutil.rmtree(cache)  # a cold worker
    assert (
        await index_store.fetch(ORG, PID, CID, REPO, A)
    ).read_bytes() == b"text at A"
    assert (
        await index_store.fetch(ORG, PID, CID, REPO, B)
    ).read_bytes() == b"text at B"
    await asyncio.to_thread(bucket.delete_prefix, f"{ORG}/")
    assert (
        await index_store.fetch(ORG, PID, CID, REPO, A)
    ).read_bytes() == b"text at A"
    shutil.rmtree(cache)
    with pytest.raises(index_store.IndexMissing):
        await index_store.fetch(ORG, PID, CID, REPO, A)


async def test_two_cold_reads_at_once_get_whole_files_and_leave_no_temp(
    bucket: Bucket, tmp_path: Path
) -> None:
    index_store.configure(bucket, tmp_path / "cache")
    await _put(A, os.urandom(3 * 1024 * 1024))
    held = index_store.cached_path(PID, CID, REPO, A)
    want = held.read_bytes()
    shutil.rmtree(tmp_path / "cache")
    got = await asyncio.gather(
        *(index_store.fetch(ORG, PID, CID, REPO, A) for _ in "abc")
    )
    assert all(p.read_bytes() == want for p in got)
    assert [p.name for p in held.parent.iterdir()] == ["text.db"]


async def test_purge_removes_the_stored_source_and_the_cache(
    bucket: Bucket, tmp_path: Path
) -> None:
    index_store.configure(bucket, tmp_path / "cache")
    await _put(A, b"x")
    await index_store.purge(ORG, PID, CID, REPO)
    assert not await index_store.stored(ORG, PID, CID, REPO, A)
    assert not (tmp_path / "cache" / PID / CID / "octo__comp").exists()


async def test_the_key_is_the_orgs_and_purge_spares_another_orgs_objects(
    bucket: Bucket, tmp_path: Path
) -> None:
    """ADR 0018 P.5 and P.10: an object's name starts with its org; a cold fetch under
    another org's ID finds nothing; Purge deletes that org's prefix only."""
    other = str(uuid.uuid4())
    index_store.configure(bucket, tmp_path / "cache")
    await _put(A, b"ours")
    key = index_store.cached_path(PID, CID, REPO, A).relative_to(tmp_path / "cache")
    assert await asyncio.to_thread(bucket.exists, f"{ORG}/{key.as_posix()}")
    shutil.rmtree(tmp_path / "cache")  # cold: the cached path carries no org
    with pytest.raises(index_store.IndexMissing):
        await index_store.fetch(other, PID, CID, REPO, A)
    built = index_store.build_path(PID, CID, REPO)
    built.write_bytes(b"theirs")
    await index_store.store(built, other, PID, CID, REPO, A)
    await index_store.purge(ORG, PID, CID, REPO)
    assert not await index_store.stored(ORG, PID, CID, REPO, A)
    assert await index_store.stored(other, PID, CID, REPO, A)
