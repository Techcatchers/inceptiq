"""QA for ADR 0018 against the storage emulator: purge sparing its
namesake, eviction on real downloads, Explore's stated failures on a real bucket, the
worker's boot on a real bucket, the ``index.*`` lines never naming the bucket, and the
network breaking a download: a connection cut part-way and a byte changed in transit,
through a proxy in front of the emulator."""

import asyncio
import json
import os
import shutil
import tempfile
import uuid
from pathlib import Path

import pytest

from core import index_store
from core.blobs import BlobError, Bucket
from core.cr import explore_map, snapshot
from core.logging import captured
from core.settings import Settings
from core.tests.storage import EMULATOR, new_bucket
from core.worker.main import check_index

pytestmark = [pytest.mark.integration, pytest.mark.anyio]
ORG, PID, CID = str(uuid.uuid4()), str(uuid.uuid4()), str(uuid.uuid4())
REPO = "octo/comp"
SHAS = [f"{n:x}" * 40 for n in range(1, 6)]


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


@pytest.fixture
async def bucket(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Bucket:
    made = await new_bucket(monkeypatch)
    made.check()
    index_store.configure(made, tmp_path / "cache")
    return made


def bucket_name(made: Bucket) -> str:
    name = made._bucket.name  # pyright: ignore[reportPrivateUsage, reportUnknownMemberType, reportUnknownVariableType] - the test's own
    assert isinstance(name, str)
    return name


async def put(commit: str, text: bytes, ref: str = REPO) -> None:
    built = index_store.build_path(PID, CID, ref)
    built.write_bytes(text)
    await index_store.store(built, ORG, PID, CID, ref, commit)


def cached(ref: str = REPO) -> set[str]:
    return {c for c in SHAS if index_store.cached_path(PID, CID, ref, c).exists()}


async def test_purge_spares_its_namesakes_objects_and_cache(
    bucket: Bucket, tmp_path: Path
) -> None:
    del bucket
    for ref in (REPO, "octo/comp2", "octo/com"):
        await put(SHAS[0], ref.encode(), ref)
    await index_store.purge(ORG, PID, CID, REPO)
    assert not await index_store.stored(ORG, PID, CID, REPO, SHAS[0])
    for ref in ("octo/comp2", "octo/com"):
        assert await index_store.stored(ORG, PID, CID, ref, SHAS[0])
        assert index_store.cached_path(PID, CID, ref, SHAS[0]).is_file()
    assert sorted(p.name for p in (tmp_path / "cache" / PID / CID).iterdir()) == [
        "octo__com",
        "octo__comp2",
    ]


async def test_cold_downloads_keep_the_three_most_recently_used(
    bucket: Bucket, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    del bucket
    monkeypatch.setattr(index_store, "GRACE_S", 0)  # the count alone, in a quick run
    for commit in SHAS[:4]:
        await put(commit, commit.encode())
    shutil.rmtree(tmp_path / "cache")  # a cold worker, then four reads in order
    for commit in SHAS[:4]:
        await index_store.fetch(ORG, PID, CID, REPO, commit)
    assert cached() == set(SHAS[1:4])
    await index_store.fetch(ORG, PID, CID, REPO, SHAS[1])  # a hit: used now
    await index_store.fetch(ORG, PID, CID, REPO, SHAS[0])  # cold again: SHAS[2] goes
    assert cached() == {SHAS[0], SHAS[1], SHAS[3]}


def _done(commit: str) -> snapshot.System:
    return snapshot.System(
        connection_id=uuid.UUID(CID),
        system="toy",
        object=REPO,
        state="done",
        commit=commit,
        error=None,
    )


async def _wait(monkeypatch: pytest.MonkeyPatch) -> list[snapshot.System]:
    stored: list[list[snapshot.System]] = []

    async def systems(project_id: uuid.UUID) -> list[snapshot.System]:
        del project_id
        return [_done(SHAS[0]), _done(SHAS[1])]

    async def store(exploration_id: int, found: list[snapshot.System]) -> None:
        del exploration_id
        stored.append(found)

    monkeypatch.setattr(explore_map, "_systems", systems)
    monkeypatch.setattr(explore_map, "_store_systems", store)
    got = await explore_map.wait(1, uuid.UUID(ORG), uuid.UUID(PID))
    assert stored[-1] == got  # what the Impact tab reads is what wait returned
    return got


async def test_explore_fails_a_system_whose_object_is_missing_and_keeps_the_other(
    bucket: Bucket, monkeypatch: pytest.MonkeyPatch
) -> None:
    del bucket
    await put(SHAS[1], b"held")
    got = await _wait(monkeypatch)
    assert [(s.commit, s.state, s.error) for s in got] == [
        (None, "failed", explore_map.MISSING),
        (SHAS[1], "done", None),
    ]


async def test_a_bucket_gone_after_boot_reads_as_unavailable_on_every_system(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setenv("STORAGE_EMULATOR_HOST", EMULATOR)
    gone = Bucket(f"iq-absent-{uuid.uuid4().hex[:8]}", bundled=True)
    index_store.configure(gone, tmp_path / "cache")
    got = await _wait(monkeypatch)
    # D6, fixed: a download's 404 asks the bucket, so a missing bucket is storage
    # failing, never "missing; Sync now rebuilds it".
    unread = "the code index couldn't be read from storage (unavailable)"
    assert {(s.state, s.error) for s in got} == {("failed", unread)}


@pytest.fixture
def boot_env(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Path:
    cache, scratch = tmp_path / "boot-cache", tmp_path / "tmp"
    cache.mkdir()
    scratch.mkdir()
    monkeypatch.setattr(tempfile, "tempdir", str(scratch))  # apart from the cache (D3)
    monkeypatch.setenv("STORAGE_EMULATOR_HOST", EMULATOR)
    monkeypatch.setenv("IQ_INDEX_CACHE_DIR", str(cache))
    monkeypatch.setenv("ENVIRONMENT", "development")
    monkeypatch.setenv("IQ_INDEX_RUNNER", "local")  # past the runner's refusal
    return cache


async def test_the_boot_passes_on_a_real_bucket_and_stops_on_a_missing_one(
    bucket: Bucket, boot_env: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    cache = boot_env
    monkeypatch.setenv("IQ_INDEX_BUCKET", bucket_name(bucket))
    monkeypatch.setattr(index_store, "_state", {})
    check_index(Settings())
    assert index_store.cache_dir() == cache
    absent = f"iq-absent-{uuid.uuid4().hex[:8]}"
    monkeypatch.setenv("IQ_INDEX_BUCKET", absent)
    monkeypatch.setattr(index_store, "_state", {})
    with pytest.raises(RuntimeError, match="the bucket doesn't exist") as caught:
        check_index(Settings())
    assert absent not in str(caught.value)
    assert index_store.cache_dir() is None  # not configured on a refusal


@pytest.mark.parametrize(
    "environment", ["production", "staging", "test", "Development"]
)
async def test_the_emulator_is_refused_at_boot_in_every_other_environment(
    bucket: Bucket,
    boot_env: Path,
    monkeypatch: pytest.MonkeyPatch,
    environment: str,
) -> None:
    del boot_env
    monkeypatch.setenv("IQ_INDEX_BUCKET", bucket_name(bucket))  # a bucket that works
    monkeypatch.setenv("ENVIRONMENT", environment)
    with pytest.raises(RuntimeError, match="outside ENVIRONMENT=development"):
        check_index(Settings())


async def test_no_index_line_names_the_bucket_or_the_key(
    bucket: Bucket, tmp_path: Path
) -> None:
    with captured() as lines:
        await put(SHAS[0], b"x")
        await put(SHAS[0], b"x")  # existed
        shutil.rmtree(tmp_path / "cache")
        await index_store.fetch(ORG, PID, CID, REPO, SHAS[0])
        with pytest.raises(index_store.IndexMissing):
            await index_store.fetch(ORG, PID, CID, REPO, SHAS[1])
    events = [x["event"] for x in lines if str(x["event"]).startswith("index.")]
    assert events == ["index.stored", "index.stored", "index.fetched", "index.missing"]
    said = json.dumps(lines, default=str)
    for leak in (bucket_name(bucket), "octo", "comp", SHAS[0], SHAS[1], "text.db"):
        assert leak not in said, leak
    assert str(tmp_path) not in said


# --- the network breaking a download ---------------------------------------------------


class Proxy:
    """A TCP proxy to the emulator that breaks the first response body longer than
    ``at`` bytes once: ``cut`` closes the connection there, ``flip`` changes one byte
    there and passes the rest."""

    def __init__(self, mode: str, at: int) -> None:
        self.mode, self.at, self.done = mode, at, False
        self.server: asyncio.Server | None = None

    @property
    def url(self) -> str:
        assert self.server is not None
        port = self.server.sockets[0].getsockname()[1]
        return f"http://127.0.0.1:{port}"

    async def _pump(
        self, src: asyncio.StreamReader, dst: asyncio.StreamWriter, *, down: bool
    ) -> None:
        seen = 0
        try:
            while chunk := await src.read(65536):
                if down and not self.done and seen + len(chunk) > self.at:
                    self.done = True
                    cut = self.at - seen
                    if self.mode == "cut":
                        dst.write(chunk[:cut])
                        await dst.drain()
                        dst.close()
                        return
                    chunk = chunk[:cut] + bytes([chunk[cut] ^ 0xFF]) + chunk[cut + 1 :]
                seen += len(chunk)
                dst.write(chunk)
                await dst.drain()
        except ConnectionError, OSError:
            pass
        finally:
            dst.close()

    async def _client(
        self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter
    ) -> None:
        host, port = EMULATOR.removeprefix("http://").split(":")
        up_r, up_w = await asyncio.open_connection(host, int(port))
        await asyncio.gather(
            self._pump(reader, up_w, down=False), self._pump(up_r, writer, down=True)
        )

    async def __aenter__(self) -> Proxy:
        self.server = await asyncio.start_server(self._client, "127.0.0.1", 0)
        return self

    async def __aexit__(self, *exc: object) -> None:
        assert self.server is not None
        self.server.close()


@pytest.fixture
async def stored_big(bucket: Bucket, tmp_path: Path) -> bytes:
    whole = os.urandom(3 * 1024 * 1024)
    await put(SHAS[0], whole)
    shutil.rmtree(tmp_path / "cache")
    return whole


async def _through(
    proxy: Proxy, made: Bucket, monkeypatch: pytest.MonkeyPatch, cache: Path
) -> None:
    monkeypatch.setenv("STORAGE_EMULATOR_HOST", proxy.url)
    index_store.configure(Bucket(bucket_name(made), bundled=True), cache)


async def test_a_connection_cut_mid_download_is_retried_whole_or_leaves_nothing(
    bucket: Bucket,
    stored_big: bytes,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    target = index_store.cached_path(PID, CID, REPO, SHAS[0])
    async with Proxy("cut", 1024 * 1024) as proxy:
        await _through(proxy, bucket, monkeypatch, tmp_path / "cache")
        try:
            got = await asyncio.wait_for(
                index_store.fetch(ORG, PID, CID, REPO, SHAS[0]), 150
            )
        except BlobError:
            assert not target.exists()
        else:
            assert got.read_bytes() == stored_big  # the library's retry, whole
        assert proxy.done
    assert [p.name for p in target.parent.iterdir()] in ([], ["text.db"])


async def test_a_byte_changed_in_transit_is_corrupt_and_leaves_nothing(
    bucket: Bucket,
    stored_big: bytes,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    target = index_store.cached_path(PID, CID, REPO, SHAS[0])
    async with Proxy("flip", 2 * 1024 * 1024) as proxy:
        await _through(proxy, bucket, monkeypatch, tmp_path / "cache")
        with captured() as lines, pytest.raises(BlobError) as caught:
            await index_store.fetch(ORG, PID, CID, REPO, SHAS[0])
        assert proxy.done
    assert caught.value.kind == "corrupt"
    assert not target.exists()
    assert list(target.parent.iterdir()) == []
    assert [x["error"] for x in lines if x["event"] == "index.fetched"] == [
        {"kind": "corrupt"}
    ]
    monkeypatch.setenv("STORAGE_EMULATOR_HOST", EMULATOR)  # the network heals
    index_store.configure(bucket, tmp_path / "cache")
    healed = await index_store.fetch(ORG, PID, CID, REPO, SHAS[0])
    assert healed.read_bytes() == stored_big
