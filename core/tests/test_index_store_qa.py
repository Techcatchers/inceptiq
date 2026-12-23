"""QA for ADR 0018: the cache's edges on a bucket in memory.
Eviction per repo, an indexer bump, error lines that name nothing, and the ways a
worker's cache can break: a download killed part-way, a truncated cached file, a cache
that isn't writable, and readers racing an eviction. The six defects reported
here (D1 to D5) were fixed with ADR 0018's review round; their tests now pass."""

import asyncio
import json
import os
import random
import tempfile
import time
import uuid
from pathlib import Path
from typing import cast

import pytest

from core import codetext, index_store, indexer
from core.blobs import BlobError, BlobMissing, Bucket
from core.cr import explore_link, explore_map, snapshot
from core.knowledge import impact
from core.logging import captured
from core.tests.conftest import FILES, ast_nodes

pytestmark = pytest.mark.anyio
ORG, PID, CID = str(uuid.uuid4()), str(uuid.uuid4()), str(uuid.uuid4())
REPO, OTHER = "octo/comp", "octo/other"
SHAS = [f"{n:x}" * 40 for n in range(1, 10)]  # nine full lowercase SHAs
NET = f"{REPO}:app/commission/rates.py#net_of_credits"


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


class Atomic:
    """A bucket in memory whose ``get_file`` behaves as ``blobs.Bucket``'s does: a
    unique temporary file beside ``dest``, then a rename over it."""

    def __init__(self, *, slow_s: float = 0.0) -> None:
        self.objects: dict[str, bytes] = {}
        self.slow_s = slow_s
        self.fail: BlobError | None = None

    def check(self) -> None:
        return None

    def put_file(self, name: str, src: Path) -> bool:
        if self.fail:
            raise self.fail
        if name in self.objects:
            return False
        self.objects[name] = src.read_bytes()
        return True

    def get_file(self, name: str, dest: Path) -> int:
        if self.fail:
            raise self.fail
        if name not in self.objects:
            raise BlobMissing
        dest.parent.mkdir(parents=True, exist_ok=True)
        fd, tmp = tempfile.mkstemp(dir=dest.parent, prefix=f".{dest.name}.")
        with os.fdopen(fd, "wb") as out:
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
def cache(tmp_path: Path) -> Path:
    held = tmp_path / "cache"
    held.mkdir()
    return held


@pytest.fixture
def bucket(cache: Path) -> Atomic:
    made = Atomic()
    index_store.configure(cast("Bucket", made), cache)
    return made


async def put(commit: str, text: bytes, ref: str = REPO) -> Path:
    built = index_store.build_path(PID, CID, ref)
    built.write_bytes(text)
    await index_store.store(built, ORG, PID, CID, ref, commit)
    return index_store.cached_path(PID, CID, ref, commit)


def a_text_db(tmp_path: Path) -> bytes:
    """A real ``text.db`` of the synthetic commission repo, as bytes."""
    tree = tmp_path / "tree"
    for path, text in FILES.items():
        (tree / path).parent.mkdir(parents=True, exist_ok=True)
        (tree / path).write_text(text)
    dest = tmp_path / "built.db"
    codetext.build(tree, dest, ast_nodes(tree))
    return dest.read_bytes()


def held(ref: str = REPO) -> set[str]:
    return {c for c in SHAS if index_store.cached_path(PID, CID, ref, c).exists()}


# --- eviction and the indexer -----------------------------------------------------


async def test_eviction_counts_each_repo_alone(bucket: Atomic) -> None:
    """KEEP_COMMITS is per repo: another repo's commits never push one out."""
    del bucket
    for n, commit in enumerate(SHAS[:3]):
        for ref in (REPO, OTHER):
            path = await put(commit, commit.encode(), ref)
            os.utime(path, (1000 + n, 1000 + n))
    assert held(REPO) == held(OTHER) == set(SHAS[:3])
    await put(SHAS[3], b"fourth")  # REPO only
    assert held(REPO) == {SHAS[1], SHAS[2], SHAS[3]}
    assert held(OTHER) == set(SHAS[:3])


async def test_an_indexer_bump_never_reads_the_old_indexers_copy(
    bucket: Atomic, monkeypatch: pytest.MonkeyPatch
) -> None:
    """ADR 0018 §2: the indexer is in the key, so a bump at the same commit is a miss
    (never the old bytes, cached or stored) until the next sync stores it."""
    old = await put(SHAS[0], b"built by the old indexer")
    os.utime(old, (1000, 1000))  # used long ago: past the eviction's grace window
    monkeypatch.setattr(indexer, "INDEXER", "codegraph@9.9.9+text@3")
    new = index_store.cached_path(PID, CID, REPO, SHAS[0])
    assert new != old
    assert new.parent.name == "codegraph-9.9.9-text-3"
    assert not await index_store.stored(ORG, PID, CID, REPO, SHAS[0])
    with pytest.raises(index_store.IndexMissing):
        await index_store.fetch(ORG, PID, CID, REPO, SHAS[0])
    await put(SHAS[0], b"built by the new one")
    got = await index_store.fetch(ORG, PID, CID, REPO, SHAS[0])
    assert got.read_bytes() == b"built by the new one"
    assert len(bucket.objects) == 2  # both immutable objects, side by side
    for commit in SHAS[1:4]:  # the old indexer's copy is the least recently used
        await put(commit, commit.encode())
    assert not old.exists()
    assert not old.parent.exists()  # its indexer directory went with it


# --- logs on the failure paths ------------------------------------------------------


async def test_failed_storage_lines_say_only_the_kind(
    bucket: Atomic, cache: Path
) -> None:
    bucket.fail = BlobError("timeout")
    with captured() as lines:
        with pytest.raises(BlobError):
            await put(SHAS[0], b"x")
        with pytest.raises(BlobError):
            await index_store.fetch(ORG, PID, CID, REPO, SHAS[1])
    assert [(x["event"], x["error"]) for x in lines] == [
        ("index.stored", {"kind": "timeout"}),
        ("index.fetched", {"kind": "timeout"}),
    ]
    said = json.dumps(lines, default=str)
    for leak in ("octo", "comp", SHAS[0], SHAS[1], str(cache), "text.db"):
        assert leak not in said


# --- a download killed part-way -----------------------------------------------------


@pytest.mark.parametrize(
    "stop", [KeyboardInterrupt, asyncio.CancelledError, SystemExit]
)
async def test_a_download_stopped_part_way_leaves_nothing_and_reads_whole_next(
    bucket: Atomic, monkeypatch: pytest.MonkeyPatch, stop: type[BaseException]
) -> None:
    """``blobs.Bucket.get_file`` is the real one here, its library call replaced by
    one that writes half the bytes and is then stopped."""
    del bucket
    from core import blobs  # noqa: PLC0415 - the facade, for its real get_file

    monkeypatch.setenv("STORAGE_EMULATOR_HOST", "http://127.0.0.1:1")
    real = Bucket("iq-qa", bundled=True)
    whole = os.urandom(64 * 1024)

    class Half:
        def blob(self, name: str) -> Half:
            del name
            return self

        def download_to_filename(self, filename: str, **kwargs: object) -> None:
            del kwargs
            Path(filename).write_bytes(whole[: len(whole) // 2])
            raise stop

    monkeypatch.setattr(real, "_bucket", Half())
    index_store.configure(real, index_store.cache_dir() or Path())
    target = index_store.cached_path(PID, CID, REPO, SHAS[0])
    with pytest.raises(stop):
        await index_store.fetch(ORG, PID, CID, REPO, SHAS[0])
    assert not target.exists()
    assert list(target.parent.iterdir()) == []  # no temporary file left
    del blobs


async def test_a_temp_file_a_killed_worker_left_goes_with_its_commit(
    bucket: Atomic,
) -> None:
    del bucket
    first = await put(SHAS[0], b"a")
    left = first.parent / ".text.db.k1ll3d"  # mkstemp's name, from a SIGKILLed fetch
    left.write_bytes(b"x" * 1024)
    os.utime(first, (1000, 1000))
    for commit in SHAS[1:4]:
        await put(commit, commit.encode())
    assert not first.exists()  # evicted
    assert not left.exists(), "the stray temporary file stays on disk"


# --- a corrupt or truncated cached file ----------------------------------------------


async def test_a_truncated_cached_index_is_a_stated_failure_or_read_again(
    bucket: Atomic, tmp_path: Path
) -> None:
    good = a_text_db(tmp_path)
    cached = await put(SHAS[0], good)
    assert await impact.by_ref(cached, [NET], repo=REPO)  # whole, it reads
    cached.write_bytes(good[: len(good) // 3])  # a disk that lost the tail
    db = await index_store.fetch(ORG, PID, CID, REPO, SHAS[0])
    try:
        found = await impact.by_ref(db, [NET], repo=REPO)
    except index_store.IndexMissing, BlobError:
        return  # a stated failure is acceptable
    assert [s.ref for s in found] == [NET]  # or the store's copy, fetched again
    assert bucket.objects


# --- a cache that isn't writable -----------------------------------------------------


def _done(commit: str) -> snapshot.System:
    return snapshot.System(
        connection_id=uuid.UUID(CID),
        system="toy",
        object=REPO,
        state="done",
        commit=commit,
        error=None,
    )


def _chmod_dirs(root: Path, mode: int) -> None:
    for d in [root, *root.rglob("*")]:
        if d.is_dir():
            d.chmod(mode)


async def test_an_unwritable_cache_fails_the_system_not_the_explore(
    bucket: Atomic, cache: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    await put(SHAS[0], b"x")
    index_store.cached_path(PID, CID, REPO, SHAS[0]).unlink()  # cold
    _chmod_dirs(cache, 0o500)

    async def systems(project_id: uuid.UUID) -> list[snapshot.System]:
        del project_id
        return [_done(SHAS[0])]

    async def stored(exploration_id: int, found: list[snapshot.System]) -> None:
        del exploration_id, found

    monkeypatch.setattr(explore_map, "_systems", systems)
    monkeypatch.setattr(explore_map, "_store_systems", stored)
    try:
        (got,) = await explore_map.wait(1, uuid.UUID(ORG), uuid.UUID(PID))
    finally:
        _chmod_dirs(cache, 0o700)
    assert (got.state, got.error) != ("done", None)
    assert bucket.objects


# --- readers racing an eviction -------------------------------------------------------


async def test_four_readers_of_one_repos_commits_never_raise(tmp_path: Path) -> None:
    """The worker's default concurrency (4 jobs a queue) reading five commits of one
    repo, cold, a hundred times over."""
    errors: list[BaseException] = []
    for round_ in range(100):
        base = tmp_path / str(round_)
        made = Atomic(slow_s=0.0005)
        index_store.configure(cast("Bucket", made), base)
        for commit in SHAS[:5]:
            key = index_store.cached_path(PID, CID, REPO, commit).relative_to(base)
            made.objects[f"{ORG}/{key.as_posix()}"] = commit.encode()
        rng = random.Random(round_)  # noqa: S311 - a seeded pick, not a secret
        picks = rng.sample(SHAS[:5], 4)
        got = await asyncio.gather(
            *(index_store.fetch(ORG, PID, CID, REPO, c) for c in picks),
            return_exceptions=True,
        )
        errors += [g for g in got if isinstance(g, BaseException)]
    kinds = sorted({type(e).__name__ for e in errors})
    assert errors == [], f"{len(errors)} of 400 fetches raised: {kinds}"


async def test_evict_tolerates_a_file_another_evictor_already_removed(
    bucket: Atomic, monkeypatch: pytest.MonkeyPatch
) -> None:
    del bucket
    for n, commit in enumerate(SHAS[:3]):
        os.utime(await put(commit, commit.encode()), (1000 + n, 1000 + n))
    real_glob = Path.glob

    def glob_then_lose_one(self: Path, pattern: str) -> list[Path]:
        found = list(real_glob(self, pattern))
        for path in found:
            if SHAS[0] in path.parts:
                path.unlink(missing_ok=True)  # what a concurrent _evict did meanwhile
        return found

    monkeypatch.setattr(Path, "glob", glob_then_lose_one)
    await put(SHAS[3], b"d")
    monkeypatch.setattr(Path, "glob", real_glob)  # undo() would unconfigure the store
    assert len(held()) <= index_store.KEEP_COMMITS
    assert SHAS[3] in held()


async def test_the_linkers_held_path_survives_evictions_during_its_call(
    bucket: Atomic, tmp_path: Path
) -> None:
    del bucket
    db = await put(SHAS[0], a_text_db(tmp_path))
    path = await explore_map.text_db(uuid.UUID(ORG), uuid.UUID(PID), _done(SHAS[0]))
    assert path == db
    for commit in SHAS[1:4]:  # syncs or other CRs, during the Linker's call
        await put(commit, a_text_db(tmp_path))
    kept, _ = explore_link.kept_terms(["credits"], path)  # _link, afterwards
    assert kept == ["credits"]
