"""QA for ADR 0018 phase 2 (P.3, P.5, P.7, P.10), with git and a bucket in memory:
history from a fresh clone against phase 1's kept clone (clone at A, then fetch and
check out B), the idle limit's edges, the stale scratch sweep's edges, the per-org key,
and a killed sync's build file in the cache."""

import asyncio
import hashlib
import os
import tempfile
import time
import uuid
from pathlib import Path

import pytest

from core import facts, index_store, workspace
from core.db.rows import NewAuthor, Person
from core.integrations import indexing, sync
from core.tests.conftest import git
from core.tests.test_facts import CODEOWNERS, UTIL, index_of, scripted
from core.tests.test_index_store_qa import CID, PID, REPO, SHAS, Atomic, bucket, cache
from core.tests.test_workspace import HEADER, _dated  # pyright: ignore[reportPrivateUsage]

__all__ = ["bucket", "cache"]  # fixtures
ORG = str(uuid.uuid4())


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


def _age(path: Path, seconds: float) -> None:
    then = time.time() - seconds
    os.utime(path, (then, then), follow_symlinks=False)


# --- history: phase 2's fresh clone against phase 1's kept clone -------------------


def _phase_one(kept: Path, url: str, sha: str, *, first: bool) -> Path:
    """Phase 1's ``workspace.checkout`` (HEAD before ADR 0018 phase 2), its git
    commands verbatim: a blobless clone once, then set-url, fetch, checkout and clean."""
    env, tree = workspace._env(url, HEADER), kept / "tree"  # pyright: ignore[reportPrivateUsage]
    run = workspace._git  # pyright: ignore[reportPrivateUsage]
    if first:
        run(
            env,
            "clone",
            "--filter=blob:none",
            "--no-checkout",
            "--quiet",
            "--",
            url,
            str(tree),
        )
    else:
        run(env, "remote", "set-url", "origin", "--", url, cwd=tree)
        run(env, "fetch", "--prune", "--quiet", "origin", cwd=tree)
    run(env, "checkout", "--force", "--detach", "--quiet", sha, cwd=tree)
    run(env, "clean", "-fdx", "--quiet", cwd=tree)
    return tree


def test_history_facts_and_code_authors_equal_phase_ones_kept_clone(
    tmp_path: Path, remote: tuple[Path, str], monkeypatch: pytest.MonkeyPatch
) -> None:
    """P.10: phase 1 cloned at A and fetched B; phase 2 clones B fresh. On a history
    with a commit older than 365 days, fixes, a rename, a merge and a deleted
    branch, ``churn_365d``, ``fix_commits_365d``, ``top_authors`` and the matched
    ``code_author`` rows are the same."""
    src, a = remote
    monkeypatch.setattr(workspace, "PROTOCOLS", ("https", "file"))
    git(src, "config", "uploadpack.allowFilter", "true")
    url = f"file://{src}"
    kept = tmp_path / "kept"
    _phase_one(kept, url, a, first=True)  # phase 1's first sync, at A
    (src / UTIL).write_text("# old\n")
    _dated(src, 400, "fix: a fix from last year")
    scripted(src)
    git(src, "mv", "app/commission/payout.py", "app/commission/payouts.py")
    git(src, "commit", "-qm", "fix: rename payout")
    git(src, "checkout", "-q", "-b", "gone")
    (src / "tmp.py").write_text("x = 1\n")
    git(src, "add", "-A")
    git(src, "commit", "-qm", "fix: on a branch that goes")
    git(src, "checkout", "-q", "main")
    git(
        src, "branch", "-D", "gone"
    )  # fetch --prune drops it; a fresh clone never sees it
    b = git(src, "rev-parse", "HEAD")
    old = _phase_one(kept, url, b, first=False)
    new = workspace.clone(
        tmp_path / "scratch", clone_url=url, sha=b, auth_header=HEADER
    )
    ann = Person(
        id=uuid.uuid4(),
        login="ann",
        display_name="Ann",
        app_role="editor",
        identities={"email": hashlib.sha256(b"ann@example.com").hexdigest()},
        last_seen_at=None,
    )
    got: list[tuple[dict[str, facts.FileAttrs], list[NewAuthor]]] = []
    for tree in (old, new):
        log = workspace.history(tree)
        attrs = facts.file_attrs(index_of(tree), log, CODEOWNERS, org_id=ORG)
        wanted = {
            x["identity_key"]: x["display_name"]
            for v in attrs.values()
            for x in v.get("top_authors", [])
        }
        authors = indexing.match_authors(
            uuid.UUID(ORG), log, wanted, [ann], "toy", None
        )
        got.append((attrs, authors))
    assert got[0] == got[1]
    attrs, authors = got[1]
    assert attrs["app/commission/rates.py"].get("fix_commits_365d") == 2
    assert any(a.person_id == ann.id for a in authors)


# --- the per-org key ---------------------------------------------------------------


@pytest.mark.anyio
async def test_the_key_starts_with_the_org_and_a_cold_read_needs_it(
    bucket: Atomic, cache: Path
) -> None:
    built = index_store.build_path(PID, CID, REPO)
    built.write_bytes(b"ours")
    await index_store.store(built, ORG, PID, CID, REPO, SHAS[0])
    (key,) = bucket.objects
    assert key.startswith(f"{ORG}/{PID}/{CID}/")
    del cache
    cold = index_store.cached_path(PID, CID, REPO, SHAS[0])
    await asyncio.to_thread(cold.unlink)
    with pytest.raises(index_store.IndexMissing):
        await index_store.fetch(str(uuid.uuid4()), PID, CID, REPO, SHAS[0])
    with pytest.raises(index_store.IndexMissing):  # nor an org that isn't a path part
        await index_store.fetch("..", PID, CID, REPO, SHAS[0])
    assert (
        await index_store.fetch(ORG, PID, CID, REPO, SHAS[0])
    ).read_bytes() == b"ours"


# --- the idle limit ----------------------------------------------------------------


async def _put(commit: str) -> Path:
    built = index_store.build_path(PID, CID, REPO)
    built.write_bytes(commit.encode())
    await index_store.store(built, ORG, PID, CID, REPO, commit)
    return index_store.cached_path(PID, CID, REPO, commit)


@pytest.mark.anyio
async def test_expire_keeps_a_copy_in_use_or_in_grace_and_drops_idle_ones(
    bucket: Atomic,
) -> None:
    """P.7: idle past ``IDLE_S`` goes (at exactly ``IDLE_S`` too); between ``GRACE_S``
    and ``IDLE_S`` stays; a copy idle for hours that a reader just fetched is in use
    and stays."""
    del bucket
    exact, idle, between, grace, reread = [await _put(c) for c in SHAS[:5]]
    _age(exact, index_store.IDLE_S)
    _age(idle, index_store.IDLE_S * 4)
    _age(between, (index_store.GRACE_S + index_store.IDLE_S) / 2)
    _age(grace, index_store.GRACE_S - 5)
    _age(reread, 4 * 3600)
    assert await index_store.fetch(ORG, PID, CID, REPO, SHAS[4]) == reread
    assert await index_store.expire() == 2
    assert [p.exists() for p in (exact, idle, between, grace, reread)] == [
        False,
        False,
        True,
        True,
        True,
    ]


@pytest.mark.anyio
async def test_expire_with_no_cache_is_nothing(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(index_store, "_state", {})  # a worker with no code plugin
    assert await index_store.expire() == 0
    assert await sync.sweep_orphans() == 0


@pytest.mark.anyio
async def test_expire_drops_a_killed_syncs_stale_build_files(bucket: Atomic) -> None:
    del bucket
    kept = await _put(SHAS[0])
    built = index_store.build_path(PID, CID, REPO)
    left = [built, built.with_name(built.name + ".tmp")]
    for path in left:
        path.write_bytes(b"the repo's source text, from a sync killed mid-build")
        _age(path, 2 * index_store.STRAY_S)
    await index_store.expire()
    assert kept.is_file()
    assert [p.exists() for p in left] == [False, False]


# --- the stale scratch sweep -------------------------------------------------------


def test_the_scratch_sweep_edges(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Just under an hour stays and just over goes; a name that only looks like the
    prefix stays however old; a stale scratch's symlink out is removed, never followed."""
    monkeypatch.setattr(tempfile, "tempdir", str(tmp_path))
    outside = tmp_path / "outside"
    outside.mkdir()
    (outside / "keep.txt").write_text("keep")
    under, over = (tmp_path / f"{workspace.SCRATCH_PREFIX}{n}" for n in ("u", "o"))
    lookalikes = [tmp_path / n for n in ("iq-syncX", "IQ-SYNC-x", "x-iq-sync-y")]
    for d in (under, over, *lookalikes):
        (d / "tree").mkdir(parents=True)
    (over / "tree" / "out").symlink_to(outside)
    _age(under, workspace.SCRATCH_STALE_S - 30)
    for d in (over, *lookalikes, outside):
        _age(d, 5 * workspace.SCRATCH_STALE_S)
    assert workspace.sweep_scratch() == 1
    assert (under.is_dir(), over.exists()) == (True, False)
    assert all(d.is_dir() for d in lookalikes)
    assert (outside / "keep.txt").read_text() == "keep"
