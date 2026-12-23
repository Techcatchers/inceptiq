"""QA for ADR 0018 phase 2's scratch directory against a hostile repo (P.3, P.10): the
token never in the scratch, an argv or a log; symlinks out of the scratch, an LFS
pointer, a submodule, a planted ``.GIT/hooks`` tree, a file over the text cap, and a
full disk. Same world as ``test_sync.py``; real git over ``file://``."""

import os
import shutil
import subprocess
from pathlib import Path

import pytest

from core import indexer
from core.integrations import sync
from core.integrations.tests.test_sync import (
    World,
    anyio_backend,
    fake_index,
    status,
    world,
)
from core.logging import captured
from core.tests.conftest import commit, git

__all__ = ["anyio_backend", "world"]  # fixtures
pytestmark = [pytest.mark.integration, pytest.mark.anyio]
TOKEN_PARTS = (b"c2VjcmV0LXRva2Vu", b"secret-token")  # test_sync.HEADER, and decoded


async def test_the_token_never_reaches_the_scratch_the_argv_or_a_log(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Read mid-sync, while the clone exists: no file under the scratch (``.git/config``
    included) and no git argv holds the token; nor does any log line."""
    seen: list[tuple[str, bytes]] = []
    argvs: list[list[str]] = []
    real_run = subprocess.run

    def spy(argv: list[str], **kw: object) -> object:
        argvs.append([str(a) for a in argv])
        return real_run(argv, **kw)  # pyright: ignore[reportArgumentType, reportCallIssue, reportUnknownVariableType]

    def scanning(tree: Path) -> object:
        scratch = tree.parent
        assert oct(scratch.stat().st_mode & 0o777) == "0o700"
        seen.extend(
            (p.relative_to(scratch).as_posix(), part)
            for p in scratch.rglob("*")
            if p.is_file() and not p.is_symlink()
            for part in TOKEN_PARTS
            if part in p.read_bytes()
        )
        return fake_index(tree)

    monkeypatch.setattr(subprocess, "run", spy)
    monkeypatch.setattr(indexer, "index", scanning)
    with captured() as lines:
        await sync.sync_resource(**world.args)
    assert (await status(world))["status"] == "ok"
    assert seen == []
    assert any("clone" in a for a in argvs)
    assert not [a for a in argvs if any(t.decode() in " ".join(a) for t in TOKEN_PARTS)]
    assert not any(t.decode() in repr(lines) for t in TOKEN_PARTS)


async def test_a_hostile_repo_syncs_inside_its_scratch_and_leaves_nothing(
    world: World, tmp_path: Path
) -> None:
    """Symlinks out of the scratch (relative and absolute), an LFS pointer, a submodule
    gitlink and a file over the text cap: the sync is ok, nothing
    outside the scratch is touched, and the scratch goes."""
    outside = tmp_path / "outside"
    outside.mkdir()
    (outside / "sentinel.txt").write_text("keep me")
    src = world.remote
    (src / "escape").symlink_to("../../../../../../")
    (src / "abs").symlink_to(outside)
    sub = tmp_path / "sub"
    sub.mkdir()
    git(sub, "init", "-q", "-b", "main")
    sub_sha = commit(sub, {"secret.py": "SECRET = 'classified'\n"}, "feat: secret")
    pointer = "version https://git-lfs.github.com/spec/v1\noid sha256:" + "a" * 64
    world.head = commit(
        src,
        {
            ".gitattributes": "*.bin filter=lfs diff=lfs merge=lfs -text\n",
            "model.bin": pointer + "\nsize 12345\n",
            ".gitmodules": f'[submodule "s"]\n\tpath = vendor/s\n\turl = {sub.as_uri()}\n',
            "app/huge.py": "x = 1\n" * (400 << 10),  # 2.4 MB, over codetext.MAX_BYTES
        },
        "chore: hostile",
    )
    git(src, "update-index", "--add", "--cacheinfo", f"160000,{sub_sha},vendor/s")
    git(src, "commit", "-qm", "chore: gitlink")
    world.head = git(src, "rev-parse", "HEAD")
    await sync.sync_resource(**world.args)
    got = await status(world)
    assert got["status"] == "ok", got
    counts = got["text_files"]
    assert isinstance(counts, dict)
    assert counts["too_large"] == 2  # the fixture's big.json, and huge.py
    assert world.left() == []
    assert sorted(p.name for p in outside.iterdir()) == ["sentinel.txt"]
    assert (outside / "sentinel.txt").read_text() == "keep me"
    for db in world.cache.rglob("text.db"):
        assert b"classified" not in db.read_bytes()


async def test_a_full_disk_during_the_clone_fails_and_leaves_nothing(
    world: World, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """git's file size limited to about 1 MB (``ulimit -f``) on a remote with 4 MB of
    incompressible data: index-pack can't write its pack, as on a full disk."""
    (world.remote / "blob.bin").write_bytes(os.urandom(4 << 20))
    git(world.remote, "add", "-A")
    git(world.remote, "commit", "-qm", "chore: a big blob")
    world.head = git(world.remote, "rev-parse", "HEAD")
    real = shutil.which("git")
    assert real is not None
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    wrapper = bin_dir / "git"
    wrapper.write_text(f'#!/bin/sh\nulimit -f 2000\nexec {real} "$@"\n')
    wrapper.chmod(0o755)
    monkeypatch.setenv("PATH", f"{bin_dir}{os.pathsep}{os.environ['PATH']}")
    await sync.sync_resource(**world.args)
    got = await status(world)
    assert (got["status"], got["sha"]) == ("failed", None)
    assert world.left() == []
    assert list(world.cache.rglob("text.db*")) == []


async def test_a_tree_holding_a_git_hooks_directory_never_runs_its_hook(
    world: World, tmp_path: Path
) -> None:
    """A commit whose tree holds ``.GIT/hooks/post-checkout`` (built with ``mktree``,
    which skips git's path checks): the checkout refuses or writes it, but the hook
    never runs, and nothing is left."""
    sentinel = tmp_path / "hook-ran"
    hook = f"#!/bin/sh\ntouch {sentinel}\n"

    def run(*args: str, stdin: str) -> str:
        return (
            subprocess.run(  # noqa: S603 - a test fixture
                ["git", *args],  # noqa: S607
                cwd=world.remote,
                env={
                    "PATH": os.environ["PATH"],
                    "GIT_CONFIG_GLOBAL": os.devnull,
                    "GIT_CONFIG_NOSYSTEM": "1",
                    **{
                        f"GIT_{w}_{k}": v
                        for w in ("AUTHOR", "COMMITTER")
                        for k, v in (("NAME", "Dev"), ("EMAIL", "dev@example.com"))
                    },
                },
                input=stdin.encode(),
                capture_output=True,
                check=True,
            )
            .stdout.decode()
            .strip()
        )

    blob = run("hash-object", "-w", "--stdin", stdin=hook)
    hooks = run("mktree", stdin=f"100755 blob {blob}\tpost-checkout\n")
    dot = run("mktree", stdin=f"040000 tree {hooks}\thooks\n")
    head = git(world.remote, "rev-parse", "HEAD^{tree}")
    listing = git(world.remote, "ls-tree", head) + f"\n040000 tree {dot}\t.GIT\n"
    root = run("mktree", stdin=listing)
    world.head = run(
        "commit-tree", root, "-p", world.head, "-m", "chore: hooks", stdin=""
    )
    git(world.remote, "update-ref", "refs/heads/main", world.head)
    await sync.sync_resource(**world.args)
    got = await status(world)
    assert got["status"] in {"ok", "failed"}, got
    assert not sentinel.exists()
    assert world.left() == []
