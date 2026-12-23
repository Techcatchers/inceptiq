"""core.workspace: a fresh blobless clone from a local remote, the token only in env,
and the stale scratch sweep (ADR 0005 §1, ADR 0018 phase 2)."""

import json
import os
import re
import shutil
import stat
import subprocess
import tempfile
import time
import uuid
from pathlib import Path
from typing import Any

import pytest

from core import facts, workspace
from core.settings import Settings
from core.tests.conftest import commit, git
from core.tests.test_facts import CODEOWNERS, ORG, UTIL, index_of, scripted

TOKEN = "tok_FakeTokenForTests0123456789"
HEADER = f"Authorization: Bearer {TOKEN}"


@pytest.mark.parametrize(
    "ref",
    ["../x", "a/b/c", "x", "a/..", "a/b c", "/a", "acme/billing\n", "_ref/x", "_a/b"],
)
def test_any_other_ref_is_a_digest_directory_inside_the_connection(
    tmp_path: Path, ref: str
) -> None:
    """ADR 0019 §2: a ref that isn't a safe ``owner/name`` never becomes a path."""
    got = workspace.repo_dir(tmp_path, "p1", "c1", ref)
    assert got.parent == tmp_path / "p1" / "c1"
    assert re.fullmatch(r"_ref__[0-9a-f]{32}", got.name)
    with pytest.raises(workspace.WorkspaceError):
        workspace.repo_dir(tmp_path, "p1", "c1", "")
    with pytest.raises(workspace.WorkspaceError):
        workspace.repo_dir(tmp_path, "..", "c1", "acme/billing")


def test_a_three_part_ref_with_spaces_is_swept_and_purged_as_its_own(
    tmp_path: Path,
) -> None:
    pid, cid = str(uuid.uuid4()), str(uuid.uuid4())
    ref = "Kestrel-26/The Comp Team/The Comp Team"
    ours = workspace.repo_dir(tmp_path, pid, cid, ref)
    assert ours == workspace.repo_dir(tmp_path, pid, cid, ref)  # stable
    assert ours != workspace.repo_dir(tmp_path, pid, cid, ref + "2")
    ours.mkdir(parents=True)
    assert workspace.repos(tmp_path) == [ours]
    # Purge's prefix is the relative path plus "/": it matches this repo alone
    prefix = f"{ours.relative_to(tmp_path).as_posix()}/"
    assert prefix == f"{pid}/{cid}/{ours.name}/"


@pytest.mark.parametrize(
    "ref",
    # no "_/x": a GitHub login can't start with "_", so that owner is a digest's
    ["acme/billing", "A.b-C_d/e.f", "x/y", "o/.github", "ERPNext-fork/erpnext"],
)
def test_a_github_ref_keeps_the_pre_adr_0019_path_byte_for_byte(
    tmp_path: Path, ref: str
) -> None:
    """The old rule, inline: ``<owner>__<name>``, each part checked."""
    owner, _, name = ref.partition("/")
    old = tmp_path / "p1" / "c1" / f"{workspace.part(owner)}__{workspace.part(name)}"
    got = workspace.repo_dir(tmp_path, "p1", "c1", ref)
    assert os.fsencode(got) == os.fsencode(old)


def test_repos_match_only_uuid_uuid_owner_name(tmp_path: Path) -> None:
    """ADR 0018 D3: the cache sweep's directories, never anything else beside them."""
    pid, cid = str(uuid.uuid4()), str(uuid.uuid4())
    ours = workspace.repo_dir(tmp_path, pid, cid, "acme/billing")
    others = [
        tmp_path / f"{workspace.SCRATCH_PREFIX}x" / "tree" / "a__b",
        tmp_path / "other-tool" / "a" / "b",
        tmp_path / pid / cid / "nounderscores",
        tmp_path / "not-a-uuid" / cid / "acme__billing",
    ]
    for d in (ours, *others):
        d.mkdir(parents=True)
    assert workspace.repos(tmp_path) == [ours]


def test_repo_dir_layout(tmp_path: Path) -> None:
    """A GitHub-shaped ref keeps its exact path, so no ADR 0018 key moves."""
    got = workspace.repo_dir(tmp_path, "p1", "c1", "acme/billing")
    assert got == tmp_path / "p1" / "c1" / "acme__billing"
    assert workspace.repo_dir(tmp_path, "p1", "c1", "a.b/c-d_e") == (
        tmp_path / "p1" / "c1" / "a.b__c-d_e"
    )


@pytest.mark.parametrize(
    "url",
    [
        "http://example.com/a.git",
        "https://x:y@example.com/a.git",
        "ssh://example.com/a",
    ],
)
def test_clone_refuses_non_https(tmp_path: Path, url: str) -> None:
    with pytest.raises(workspace.WorkspaceError, match="https"):
        workspace.clone(tmp_path, clone_url=url, sha="0" * 40, auth_header=HEADER)


def test_clone_refuses_a_partial_sha(tmp_path: Path) -> None:
    with pytest.raises(workspace.WorkspaceError, match="sha"):
        workspace.clone(
            tmp_path,
            clone_url="https://example.com/a.git",
            sha="HEAD",
            auth_header=HEADER,
        )


def test_a_fresh_clone_checks_out_the_sha_with_the_header_in_env_only(
    tmp_path: Path, remote: tuple[Path, str], monkeypatch: pytest.MonkeyPatch
) -> None:
    src, _ = remote
    monkeypatch.setattr(workspace, "PROTOCOLS", ("https", "file"))
    calls: list[tuple[list[str], dict[str, str]]] = []
    real = subprocess.run

    def spy(argv: list[str], **kw: Any) -> Any:
        if "core.hooksPath=/dev/null" in argv:  # the workspace's, not the fixture's
            calls.append((argv, kw["env"]))
        return real(argv, **kw)  # pyright: ignore[reportUnknownVariableType] - run's overloads

    (src / "link").symlink_to("/etc/passwd")
    sha = commit(src, {"app/util.py": "def format_money():\n    pass\n"}, "fix: money")
    monkeypatch.setattr(subprocess, "run", spy)
    tree = workspace.clone(
        tmp_path, clone_url=f"file://{src}", sha=sha, auth_header=HEADER
    )
    assert tree == tmp_path / "tree"
    verbs = [next(a for a in argv if a in {"clone", "checkout"}) for argv, _ in calls]
    assert verbs == ["clone", "checkout"]  # nothing to fetch or clean: always fresh
    assert (tree / "app/util.py").read_text().startswith("def format_money():")
    assert not (tree / "link").is_symlink()  # core.symlinks=false: a text file
    assert git(tree, "rev-parse", "HEAD") == sha
    for argv, env in calls:
        assert all(TOKEN not in a for a in argv)
        assert env["GIT_CONFIG_VALUE_0"] == HEADER
        assert not any(k.startswith("GIT_TRACE") for k in env)
    assert TOKEN not in (tree / ".git" / "config").read_text()


def test_git_failure_names_the_verb_not_the_header(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(workspace, "PROTOCOLS", ("https", "file"))
    with pytest.raises(workspace.WorkspaceError, match="git clone failed") as err:
        workspace.clone(
            tmp_path,
            clone_url=f"file://{tmp_path}/missing",
            sha="0" * 40,
            auth_header=HEADER,
        )
    assert TOKEN not in str(err.value)


def test_a_set_workspace_dir_changes_nothing(monkeypatch: pytest.MonkeyPatch) -> None:
    """ADR 0018 P.8: ``IQ_WORKSPACE_DIR`` is gone; one left in an ``.env``, even one
    that isn't a directory, is ignored."""
    monkeypatch.setenv("IQ_WORKSPACE_DIR", "/does/not/exist")
    assert not hasattr(Settings(), "workspace_dir")


# ---------------------------------------------------------------------------
# ADR 0005 §1 hostile-repo cases
# ---------------------------------------------------------------------------


def _make_fake_git(tmp_path: Path, record: Path, exit_code: int = 1) -> Path:
    """A Python script that records its argv+env to ``record`` then exits."""
    fake = tmp_path / "git"
    fake.write_text(
        f"#!/usr/bin/env python3\n"
        f"import sys, os, json\n"
        f"with open({str(record)!r}, 'a') as f:\n"
        f"    json.dump({{'argv': sys.argv, 'env': dict(os.environ)}}, f)\n"
        f"    f.write('\\n')\n"
        f"sys.stderr.write('fatal: test failure\\n')\n"
        f"sys.exit({exit_code})\n"
    )
    fake.chmod(fake.stat().st_mode | stat.S_IEXEC | stat.S_IXGRP | stat.S_IXOTH)
    return fake


def test_fake_git_token_never_in_argv_or_error_on_failure(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A fake git on PATH records every invocation: the token is never in an argv
    element, the error or any env var but ``GIT_CONFIG_VALUE_0`` (ADR 0005 §1)."""
    record = tmp_path / "git_calls.jsonl"
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    _make_fake_git(bin_dir, record, exit_code=1)
    monkeypatch.setenv("PATH", f"{bin_dir}:{os.environ['PATH']}")
    monkeypatch.setattr(workspace, "PROTOCOLS", ("https", "file"))
    with pytest.raises(workspace.WorkspaceError) as exc:
        workspace.clone(
            tmp_path / "scratch",
            clone_url="file:///nonexistent",
            sha="0" * 40,
            auth_header=HEADER,
        )
    assert TOKEN not in str(exc.value)
    for line in record.read_text().strip().splitlines():
        call = json.loads(line)
        for arg in call["argv"]:
            assert TOKEN not in arg, f"token in argv: {arg!r}"
        for k, v in call["env"].items():
            assert TOKEN not in k, f"token in env key: {k!r}"
            if k != "GIT_CONFIG_VALUE_0":
                assert TOKEN not in v, f"token leaked in env var {k!r}: {v[:60]!r}"


def test_a_hook_in_the_clone_never_runs(
    tmp_path: Path, remote: tuple[Path, str], monkeypatch: pytest.MonkeyPatch
) -> None:
    """A ``post-checkout`` hook planted in the clone doesn't run on the workspace's own
    git commands (``core.hooksPath=/dev/null``)."""
    src, first = remote
    monkeypatch.setattr(workspace, "PROTOCOLS", ("https", "file"))
    tree = workspace.clone(
        tmp_path, clone_url=f"file://{src}", sha=first, auth_header=HEADER
    )
    sentinel = tmp_path / "hook_ran"
    hook = tree / ".git" / "hooks" / "post-checkout"
    hook.parent.mkdir(parents=True, exist_ok=True)
    hook.write_text(f"#!/bin/sh\ntouch {sentinel}\n")
    hook.chmod(hook.stat().st_mode | stat.S_IEXEC)
    env = workspace._local_env()  # pyright: ignore[reportPrivateUsage]
    workspace._git(env, "checkout", "--force", "--detach", first, cwd=tree)  # pyright: ignore[reportPrivateUsage]
    assert not sentinel.exists(), "a hook ran despite core.hooksPath=/dev/null"


def test_submodule_not_fetched_on_clone(
    tmp_path: Path, remote: tuple[Path, str], monkeypatch: pytest.MonkeyPatch
) -> None:
    """A repo that declares a submodule must not cause its content to be fetched."""
    src, _ = remote
    monkeypatch.setattr(workspace, "PROTOCOLS", ("https", "file"))
    sub_src = tmp_path / "sub_remote"
    sub_src.mkdir()
    git(sub_src, "init", "-q", "-b", "main")
    commit(sub_src, {"secret.py": "SECRET = 'classified'\n"}, "feat: secret")
    gitmodules = f'[submodule "sub"]\n\tpath = sub\n\turl = file://{sub_src}\n'
    sha = commit(src, {".gitmodules": gitmodules}, "chore: add submodule")
    tree = workspace.clone(
        tmp_path / "scratch", clone_url=f"file://{src}", sha=sha, auth_header=HEADER
    )
    assert not (tree / "sub" / "secret.py").exists(), "submodule content was fetched"


def test_a_hung_git_times_out(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    def hang(argv: list[str], **kw: object) -> None:
        raise subprocess.TimeoutExpired(argv, workspace.TIMEOUT_S)

    monkeypatch.setattr(subprocess, "run", hang)
    with pytest.raises(workspace.WorkspaceError, match="git clone timed out") as err:
        workspace.clone(
            tmp_path,
            clone_url="https://example.com/a.git",
            sha="0" * 40,
            auth_header=HEADER,
        )
    assert TOKEN not in str(err.value)


def test_a_commit_the_remote_lacks_fails_the_checkout(
    tmp_path: Path, remote: tuple[Path, str], monkeypatch: pytest.MonkeyPatch
) -> None:
    src, _ = remote
    monkeypatch.setattr(workspace, "PROTOCOLS", ("https", "file"))
    with pytest.raises(workspace.WorkspaceError, match="git checkout failed"):
        workspace.clone(
            tmp_path, clone_url=f"file://{src}", sha="1" * 40, auth_header=HEADER
        )


# ---------------------------------------------------------------------------
# ADR 0018 phase 2: the stale scratch sweep, and history from a fresh clone
# ---------------------------------------------------------------------------


def _age(path: Path, seconds: float) -> None:
    then = time.time() - seconds
    os.utime(path, (then, then), follow_symlinks=False)


def test_the_sweep_removes_only_stale_scratch(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(tempfile, "tempdir", str(tmp_path))
    stale, fresh = (
        Path(tempfile.mkdtemp(prefix=workspace.SCRATCH_PREFIX)) for _ in "ab"
    )
    (stale / "tree").mkdir()
    other, file = tmp_path / "someone-else", tmp_path / f"{workspace.SCRATCH_PREFIX}f"
    other.mkdir()
    file.write_text("a file, not a scratch directory")
    target = tmp_path / "elsewhere"
    target.mkdir()
    link = tmp_path / f"{workspace.SCRATCH_PREFIX}link"
    link.symlink_to(target)
    for old in (stale, other, file, target, link):
        _age(old, workspace.SCRATCH_STALE_S + 1)
    assert workspace.sweep_scratch() == 1
    assert not stale.exists()
    assert (fresh.is_dir(), other.is_dir(), file.is_file(), target.is_dir()) == (
        True,
        True,
        True,
        True,
    )
    assert oct(fresh.stat().st_mode & 0o777) == "0o700"  # mkdtemp's mode


def _dated(repo: Path, days_ago: int, message: str) -> None:
    when = f"{int(time.time()) - days_ago * 86400} +0000"
    env = {
        "PATH": os.environ["PATH"],
        "GIT_CONFIG_GLOBAL": os.devnull,
        "GIT_CONFIG_NOSYSTEM": "1",
        "GIT_AUTHOR_NAME": "Old",
        "GIT_AUTHOR_EMAIL": "old@example.com",
        "GIT_COMMITTER_NAME": "Old",
        "GIT_COMMITTER_EMAIL": "old@example.com",
        "GIT_AUTHOR_DATE": when,
        "GIT_COMMITTER_DATE": when,
    }
    subprocess.run(  # noqa: S603 - a test fixture
        ["git", "commit", "-qam", message],  # noqa: S607
        cwd=repo,
        env=env,
        capture_output=True,
        check=True,
    )


def test_history_facts_from_a_fresh_blobless_clone_equal_a_full_clones(
    tmp_path: Path, remote: tuple[Path, str], monkeypatch: pytest.MonkeyPatch
) -> None:
    """ADR 0018 P.3 and P.10: ``churn_365d``, ``fix_commits_365d`` and ``top_authors``
    from ``workspace.clone`` at B equal those over a full, unfiltered clone at B, on a
    history with an old commit, fixes, a rename and a merge."""
    src, _ = remote
    (src / UTIL).write_text("# a year and more ago\n")
    _dated(src, 400, "fix: an old one")
    scripted(src)
    git(src, "mv", "app/commission/payout.py", "app/commission/payouts.py")
    git(src, "commit", "-qm", "refactor: rename payout")
    b = git(src, "rev-parse", "HEAD")
    git(src, "config", "uploadpack.allowFilter", "true")  # else file:// clones it all
    monkeypatch.setattr(workspace, "PROTOCOLS", ("https", "file"))
    fresh = workspace.clone(
        tmp_path / "scratch", clone_url=f"file://{src}", sha=b, auth_header=HEADER
    )
    missing = git(fresh, "rev-list", "--objects", "--all", "--missing=print")
    assert "\n?" in f"\n{missing}"  # a real blobless clone
    full = tmp_path / "full"
    git(tmp_path, "clone", "-q", "--no-local", str(src), str(full))
    git(full, "checkout", "-q", "--detach", b)
    got, want = (
        facts.file_attrs(
            index_of(tree), workspace.history(tree), CODEOWNERS, org_id=ORG
        )
        for tree in (fresh, full)
    )
    assert got == want
    assert got[UTIL].get("fix_commits_365d") == 0  # the dated fix is outside the year
    shutil.rmtree(full)


@pytest.mark.parametrize("value", ["acme\n", "a/b", "", ".", ".."])
def test_part_refuses_a_trailing_newline_and_traversal(value: str) -> None:
    with pytest.raises(workspace.WorkspaceError):
        workspace.part(value)
