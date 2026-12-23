"""The code index in object storage (ADR 0018 §2 to §4, P.5 and P.7): one immutable
``text.db`` per repo, commit and indexer in the bucket, under its org's prefix, read
through this worker's cache. The only module that knows the layout::

    <bucket>/<org>/<project>/<connection>/<owner>__<name>/<commit>/<indexer>/text.db
    <cache_dir>/<project>/<connection>/<owner>__<name>/<commit>/<indexer>/text.db

The cached path doesn't carry the org (a project ID is unique across orgs). The key and
the cached path come from one function, so they can't drift. Objects never change, so a
whole cached copy never asks the store. Landing, marking, evicting and expiring are
serialised per repo by one lock, and a path used in the last ``GRACE_S`` is never
evicted, so a path handed to a reader keeps working; :func:`expire` drops a copy idle
for ``IDLE_S``. Logs ``index.*`` with sizes, counts and kinds only: never an object's
name, the bucket, a ref, an owner or a path.
"""

import asyncio
import contextlib
import os
import re
import shutil
import threading
import time
import uuid
from dataclasses import dataclass
from pathlib import Path

from core import indexer, workspace
from core.blobs import BlobError, BlobMissing, Bucket
from core.logging import get_logger

FILE = "text.db"
KEEP_COMMITS = 3
"""Per repo, the most recently used commits the cache keeps: the head, the one before
and one CR's explored commit that has since moved.

Note: a count per repo only; add a total-size cap when a worker holds enough repos
for it to matter."""
GRACE_S = 600
"""A copy used this recently is never evicted, whatever the count: a reader may hold
its path across a model call (the Linker's ``kept_terms``)."""
STRAY_S = 3600
"""A download's temporary file older than this was left by a killed worker."""
IDLE_S = 1800
"""A cached copy unused this long goes at :func:`expire` (the orphan sweep, every 5
minutes): longer than ``GRACE_S``, so a path handed to a reader keeps working."""
FETCH_S = 120
"""One cold fetch, at most: past it the reader fails that system with ``timeout``."""
CACHE_FAILED = "the worker's code index cache failed"
NOT_CONFIGURED = "this worker has no code index storage"
_COMMIT = re.compile(r"[0-9a-f]{40}|[0-9a-f]{64}")  # as workspace.clone takes it
_SLUG = re.compile(r"[^A-Za-z0-9._-]")
_SQLITE = b"SQLite format 3\x00"
BUILD = "text.db.build"
"""The prefix of a sync's ``text.db`` build, in its repo's cache directory so the
store's rename never crosses a volume; one name per run, so two runs never share one."""
log = get_logger("core.index_store")


class IndexMissing(Exception):  # noqa: N818 - ADR 0018 §2 names it
    """No object for this repo, commit and indexer."""

    def __init__(self) -> None:
        super().__init__("the code index for this commit is missing")


@dataclass(frozen=True)
class _Env:
    bucket: Bucket
    cache_dir: Path


_state: dict[str, _Env] = {}
_locks: dict[Path, threading.Lock] = {}
_sizes: dict[Path, int] = {}
"""Each cached copy's bytes as this process landed it, to tell a truncated one."""


def configure(bucket: Bucket, cache_dir: Path) -> None:
    """The worker's boot, after ``bucket.check()`` passed."""
    _state["env"] = _Env(bucket, cache_dir)
    _sizes.clear()


def _env() -> _Env:
    try:
        return _state["env"]
    except KeyError:
        msg = "index_store.configure() hasn't run: the worker configures it at boot"
        raise RuntimeError(msg) from None


def cache_dir() -> Path | None:
    """The cache's root, for the orphan sweep; ``None`` before ``configure``."""
    env = _state.get("env")
    return env.cache_dir if env else None


def slug(value: str) -> str:
    """``indexer.INDEXER`` as a key part: every character outside ``[A-Za-z0-9._-]``
    becomes ``-``."""
    return _SLUG.sub("-", value)


def _cached(project_id: str, connection_id: str, ref: str, commit: str) -> Path:
    root = _env().cache_dir
    repo = workspace.repo_dir(root, project_id, connection_id, ref)
    if not _COMMIT.fullmatch(commit):
        raise workspace.WorkspaceError("not a full commit ID")
    return repo / commit / slug(indexer.INDEXER) / FILE


def _where(
    org_id: str, project_id: str, connection_id: str, ref: str, commit: str
) -> tuple[str, Path]:
    """The object's key (the org, then the cached path's relative path) and its cached
    path.

    Raises:
        workspace.WorkspaceError: A bad part (``workspace.repo_dir``'s rules, the org's
            included), or a commit that isn't a full lowercase SHA.
    """
    cached = _cached(project_id, connection_id, ref, commit)
    rel = cached.relative_to(_env().cache_dir).as_posix()
    return f"{workspace.part(org_id)}/{rel}", cached


def cached_path(project_id: str, connection_id: str, ref: str, commit: str) -> Path:
    """Where :func:`fetch` finds this commit's index on this worker (tests seed it)."""
    return _cached(project_id, connection_id, ref, commit)


def build_path(project_id: str, connection_id: str, ref: str) -> Path:
    """Where this run builds ``text.db`` for :func:`store` (a new name; folder made)."""
    repo = workspace.repo_dir(_env().cache_dir, project_id, connection_id, ref)
    repo.mkdir(parents=True, exist_ok=True)
    return repo / f"{BUILD}.{uuid.uuid4().hex}"


def _ms(started: float) -> int:
    return round((time.perf_counter() - started) * 1000)


def _lock(cached: Path) -> threading.Lock:
    """The lock of ``cached``'s repo (``<repo>/<commit>/<indexer>/text.db``)."""
    return _locks.setdefault(cached.parents[2], threading.Lock())


def _whole(cached: Path) -> bool:
    """Whether the cached copy is whole: the size this process landed, else (a copy
    from before a restart) the size SQLite's header gives it. Absent is not whole."""
    try:
        size = cached.stat().st_size
        known = _sizes.get(cached)
        if known is not None:
            return size == known
        with cached.open("rb") as f:
            head = f.read(100)
    except FileNotFoundError:
        return False
    page = int.from_bytes(head[16:18]) if len(head) == 100 else 0
    pages = int.from_bytes(head[28:32]) if len(head) == 100 else 0
    current = head[24:28] == head[92:96]  # the header's page count is valid
    whole = head.startswith(_SQLITE) and current and size == (page or 65536) * pages
    if whole:
        _sizes[cached] = size
    return whole


def _drop(old: Path) -> None:
    """One cached copy, its download's temporary files and its emptied directories."""
    for tmp in old.parent.glob(f".{FILE}.*"):
        tmp.unlink(missing_ok=True)
    old.unlink(missing_ok=True)
    _sizes.pop(old, None)
    for empty in (old.parent, old.parent.parent):
        try:
            empty.rmdir()
        except OSError:
            break  # not empty: another indexer's copy of the commit


def _held(repo: Path) -> list[tuple[float, Path]]:
    """Every cached copy of ``repo`` with its last use, newest first."""
    held: list[tuple[float, Path]] = []
    for path in repo.glob(f"*/*/{FILE}"):
        try:
            held.append((path.stat().st_mtime, path))
        except FileNotFoundError:
            continue
    return sorted(held, reverse=True)


def drop_build(built: Path) -> None:
    """A build that never reached :func:`store` (a failed sync), and its ``.tmp``."""
    for path in (built, built.with_name(f"{built.name}.tmp")):
        path.unlink(missing_ok=True)


def _strays(repo: Path, now: float) -> None:
    """Drop ``repo``'s download temporaries and builds older than ``STRAY_S``: a
    killed worker's (ADR 0018 D2)."""
    for stray in [*repo.glob(f"*/*/.{FILE}.*"), *repo.glob(f"{BUILD}*")]:
        try:
            if now - stray.stat().st_mtime >= STRAY_S:
                stray.unlink(missing_ok=True)
        except FileNotFoundError:
            continue


def _evict(cached: Path) -> int:
    """Under the repo's lock: keep the ``KEEP_COMMITS`` most recently used copies of
    ``cached``'s repo and any used within ``GRACE_S``; drop stray temporary files older
    than ``STRAY_S``. Returns how many copies went."""
    repo, now = cached.parents[2], time.time()
    old = [p for used, p in _held(repo)[KEEP_COMMITS:] if now - used >= GRACE_S]
    for path in old:
        _drop(path)
    _strays(repo, now)
    return len(old)


def _expire(root: Path) -> int:
    now, gone = time.time(), 0
    for repo in workspace.repos(root):
        with _locks.setdefault(repo, threading.Lock()):
            idle = [p for used, p in _held(repo) if now - used >= IDLE_S]
            for path in idle:
                _drop(path)
            _strays(repo, now)
            gone += len(idle)
            with contextlib.suppress(OSError):  # not empty: a copy or a build in it
                repo.rmdir()
    return gone


async def expire() -> int:
    """Drop every cached copy unused for ``IDLE_S``, with its download temporaries,
    under its repo's lock (ADR 0018 P.7); returns how many went. Nothing to do on a
    worker with no cache."""
    root = cache_dir()
    return 0 if root is None else await asyncio.to_thread(_expire, root)


async def stored(
    org_id: str, project_id: str, connection_id: str, ref: str, commit: str
) -> bool:
    """Whether the bucket holds this commit's index at today's indexer."""
    key, _ = _where(org_id, project_id, connection_id, ref, commit)
    return await asyncio.to_thread(_env().bucket.exists, key)


def _store(env: _Env, key: str, built: Path, cached: Path) -> tuple[bool, int, int]:
    size = built.stat().st_size
    try:
        created = env.bucket.put_file(key, built)
        if not created:  # the stored copy stands (immutable); the cache stays as it was
            built.unlink(missing_ok=True)
            return False, size, 0
        with _lock(cached):
            cached.parent.mkdir(parents=True, exist_ok=True)
            built.replace(cached)
            _sizes[cached] = size
            return True, size, _evict(cached)
    except BaseException:
        built.unlink(missing_ok=True)  # the cache never holds what the bucket doesn't
        raise


def _failed(event: str, started: float, kind: str) -> None:
    log.error(event, outcome="error", duration_ms=_ms(started), error={"kind": kind})


async def store(
    built: Path, org_id: str, project_id: str, connection_id: str, ref: str, commit: str
) -> None:
    """Upload ``built`` (from :func:`build_path`) create-only, then move it into the
    cache, warm for this worker, and evict. When the bucket already held the object
    (a retried sync, or Re-index at an unchanged commit), the stored copy stands and
    ``built`` is dropped.

    Raises:
        BlobError: The upload or the cache failed; ``built`` is deleted.
    """
    key, cached = _where(org_id, project_id, connection_id, ref, commit)
    started = time.perf_counter()
    try:
        created, size, evicted = await asyncio.to_thread(
            _store, _env(), key, built, cached
        )
    except BlobError as exc:
        _failed("index.stored", started, exc.kind)
        raise
    except OSError:
        _failed("index.stored", started, "unavailable")
        raise BlobError("unavailable", CACHE_FAILED) from None
    log.info(
        "index.stored",
        outcome="ok",
        duration_ms=_ms(started),
        attrs={"bytes": size, "existed": not created, "evicted": evicted},
    )


def _fetch(env: _Env, key: str, cached: Path) -> tuple[int, int] | None:
    """Under the repo's lock: ``None`` for a whole cached copy (marked used now), else
    the download's bytes and how many copies it evicted. A copy that isn't whole is
    replaced. A 404 asks the bucket, so a missing bucket reads as unavailable."""
    with _lock(cached):
        if _whole(cached):
            os.utime(cached)
            return None
        cached.unlink(missing_ok=True)
        _sizes.pop(cached, None)
        try:
            size = env.bucket.get_file(key, cached)
        except BlobMissing:
            env.bucket.check()  # raises "the bucket doesn't exist"
            raise
        os.utime(cached)  # used now, whatever time the download stamped
        _sizes[cached] = size
        return size, _evict(cached)


async def fetch(
    org_id: str, project_id: str, connection_id: str, ref: str, commit: str
) -> Path:
    """This commit's ``text.db`` from the cache, or downloaded into it, within
    ``FETCH_S``.

    Raises:
        IndexMissing: No object for it (a bad part included: it can't have one).
        BlobError: The download, the local cache or the time failed, or this worker
            was never configured.
    """
    env = _state.get("env")
    if env is None:
        raise BlobError("unavailable", NOT_CONFIGURED)
    try:
        key, cached = _where(org_id, project_id, connection_id, ref, commit)
    except workspace.WorkspaceError:
        raise IndexMissing from None
    started = time.perf_counter()
    try:
        async with asyncio.timeout(FETCH_S):
            got = await asyncio.to_thread(_fetch, env, key, cached)
    except BlobMissing:
        log.warning("index.missing", outcome="error", error={"kind": "missing"})
        raise IndexMissing from None
    except BlobError as exc:
        _failed("index.fetched", started, exc.kind)
        raise
    except TimeoutError:  # before OSError, which it is
        _failed("index.fetched", started, "timeout")
        raise BlobError("timeout") from None
    except OSError:
        _failed("index.fetched", started, "unavailable")
        raise BlobError("unavailable", CACHE_FAILED) from None
    if got is not None:
        log.info(
            "index.fetched",
            outcome="ok",
            duration_ms=_ms(started),
            attrs={"bytes": got[0], "evicted": got[1]},
        )
    return cached


async def purge(
    org_id: str, project_id: str, connection_id: str, ref: str | None
) -> None:
    """Delete one repo's objects and cache (``ref``), or a whole connection's, under
    ``org_id``'s prefix only. The prefix ends in ``/``, so ``owner__name`` never matches
    ``owner__name2``.

    Raises:
        BlobError: The bucket refused (logged); the cache is left for the orphan sweep.
    """
    env = _env()
    if ref is None:
        local = workspace.connection_dir(env.cache_dir, project_id, connection_id)
    else:
        local = workspace.repo_dir(env.cache_dir, project_id, connection_id, ref)
    rel = local.relative_to(env.cache_dir).as_posix()
    prefix = f"{workspace.part(org_id)}/{rel}/"
    started = time.perf_counter()
    try:
        gone = await asyncio.to_thread(env.bucket.delete_prefix, prefix)
    except BlobError as exc:
        _failed("index.purged", started, exc.kind)
        raise
    await asyncio.to_thread(shutil.rmtree, local, ignore_errors=True)
    for path in [p for p in _sizes if p.is_relative_to(local)]:
        _sizes.pop(path, None)
    log.info(
        "index.purged",
        outcome="ok" if gone else "skipped",
        duration_ms=_ms(started),
        attrs={"objects": gone},
    )
