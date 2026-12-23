"""The only module that runs git (ADR 0005 §1, PRD 13 §3).

**No clone is kept (ADR 0018 phase 2).** Each changed-commit sync makes a fresh blobless
clone in a scratch directory of its own (``tempfile.mkdtemp(prefix=SCRATCH_PREFIX)``, in
the standard temporary directory, so ``TMPDIR`` moves it) and removes it on every exit;
:func:`sweep_scratch` removes what a killed worker left. :func:`repo_dir` and
:func:`connection_dir` give only the code index cache's layout (``index_store``). The
auth header reaches git only through ``GIT_CONFIG_*`` environment variables: never the
argv, a URL, ``.git/config`` or a log line. Every call blocks: async callers use
``asyncio.to_thread``.
"""

import hashlib
import os
import re
import shutil
import subprocess
import tempfile
import time
from collections.abc import Sequence
from dataclasses import dataclass, field
from pathlib import Path
from urllib.parse import urlsplit

_PART = re.compile(r"^[A-Za-z0-9._-]+$")
_UUID = re.compile(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}")
TIMEOUT_S = 600  # one git command; the sync job's own limit is 1800 s
CODEOWNERS_MAX_BYTES = 1 << 20
HISTORY_DAYS = 365
PROTOCOLS: tuple[str, ...] = ("https",)
"""Transports git may use. Tests add ``file`` for a local remote; nothing else does."""
SCRATCH_PREFIX = "iq-sync-"
"""A sync's scratch directory's name starts with this; :func:`sweep_scratch` matches
only it, so it never touches anything else in the temporary directory."""
SCRATCH_STALE_S = 3600
"""Twice the sync job's 1800-s limit: no live run's scratch is this old."""


class WorkspaceError(Exception):
    """A bad path part or URL, or a git command that failed. Never holds the header."""


def part(value: str) -> str:
    """``value`` if it is a safe path part (``[A-Za-z0-9._-]+``, not ``.`` or ``..``).

    Raises:
        WorkspaceError: It isn't.
    """
    if not _PART.fullmatch(value) or value in {".", ".."}:
        raise WorkspaceError(f"not a safe path part: {value!r}")
    return value


def connection_dir(root: Path, project_id: str, connection_id: str) -> Path:
    """Where one connection's repos' cached indexes live: removed whole on disconnect.

    Raises:
        WorkspaceError: A part isn't ``[A-Za-z0-9._-]+``.
    """
    return root / part(project_id) / part(connection_id)


def _safe(owner: str, name: str) -> bool:
    """Both are :func:`part` values, and ``owner`` can't start a digest directory."""
    try:
        part(owner)
        part(name)
    except WorkspaceError:
        return False
    return not owner.startswith("_")


def repo_dir(root: Path, project_id: str, connection_id: str, ref: str) -> Path:
    """Where one repo's cached indexes live, also its objects' key (ADR 0018). A safe
    ``owner/name`` is ``<owner>__<name>``; any other ref (more parts, a space) is
    ``_ref__<the first 32 hex of its sha256>`` (ADR 0019 §2), which no ``owner`` can
    start with. Either matches :func:`repos`' ``*__*``.

    Note: the digest is one-way; nothing parses a directory back into a ref.

    Raises:
        WorkspaceError: ``ref`` is empty, or a project or connection part isn't
            ``[A-Za-z0-9._-]+``.
    """
    if not ref:
        raise WorkspaceError("an empty ref")
    home = connection_dir(root, project_id, connection_id)
    owner, slash, name = ref.partition("/")
    if slash and _safe(owner, name):
        return home / f"{owner}__{name}"
    return home / f"_ref__{hashlib.sha256(ref.encode()).hexdigest()[:32]}"


def _safety() -> list[str]:
    """``-c`` options on every command: no hooks, submodules, LFS or redirects, and a
    symlink is checked out as a text file (ADR 0002 §7)."""
    opts = [
        "core.hooksPath=/dev/null",
        "core.symlinks=false",
        "core.fsmonitor=false",
        "submodule.recurse=false",
        "protocol.allow=never",
        *(f"protocol.{p}.allow=always" for p in PROTOCOLS),
        "http.followRedirects=false",
        "http.lowSpeedLimit=1000",  # bytes/s: a stalled transfer fails, it doesn't hang
        "http.lowSpeedTime=60",
        "filter.lfs.smudge=",
        "filter.lfs.required=false",
    ]
    return [arg for opt in opts for arg in ("-c", opt)]


def _local_env() -> dict[str, str]:
    """Built from scratch, so no ``GIT_TRACE*``, askpass or user config leaks in."""
    return {
        "PATH": os.environ.get("PATH", ""),
        "GIT_TERMINAL_PROMPT": "0",
        "GIT_CONFIG_NOSYSTEM": "1",
        "GIT_CONFIG_GLOBAL": os.devnull,
        "GIT_LFS_SKIP_SMUDGE": "1",
    }


def _env(clone_url: str, auth_header: str) -> dict[str, str]:
    """:func:`_local_env` plus the auth header, for the commands that reach the remote."""
    url = urlsplit(clone_url)
    return _local_env() | {
        "GIT_CONFIG_COUNT": "1",
        "GIT_CONFIG_KEY_0": f"http.{url.scheme}://{url.netloc}/.extraHeader",
        "GIT_CONFIG_VALUE_0": auth_header,
    }


def _git(env: dict[str, str], *args: str, cwd: Path | None = None) -> bytes:
    git = shutil.which("git")
    if git is None:
        raise WorkspaceError("git is not on the PATH")
    argv = [git, *_safety(), *args]
    try:
        res = subprocess.run(  # noqa: S603 - fixed argv, no shell
            argv, cwd=cwd, env=env, capture_output=True, check=False, timeout=TIMEOUT_S
        )
    except subprocess.TimeoutExpired:
        raise WorkspaceError(f"git {args[0]} timed out after {TIMEOUT_S} s") from None
    if res.returncode:
        err = res.stderr.decode(errors="replace")[-500:]
        raise WorkspaceError(f"git {args[0]} failed ({res.returncode}): {err}")
    return res.stdout


def clone(dest: Path, *, clone_url: str, sha: str, auth_header: str) -> Path:
    """A fresh blobless clone into ``dest/tree``, checked out at ``sha`` detached.

    Args:
        dest: The sync's scratch directory, which its caller removes on every exit.
        clone_url: ``https://`` only (``PROTOCOLS``); no credentials in it.
        sha: The commit to check out.
        auth_header: A complete ``Authorization: …`` header line.

    Returns:
        The checked-out ``tree/``.

    Raises:
        WorkspaceError: A bad URL or SHA, or git failed or timed out.
    """
    url = urlsplit(clone_url)
    if url.scheme not in PROTOCOLS or url.username or url.password:
        raise WorkspaceError("clone_url must be https:// with no credentials")
    if not re.fullmatch(r"[0-9a-f]{40}|[0-9a-f]{64}", sha):
        raise WorkspaceError("sha must be a full commit ID")
    env, tree = _env(clone_url, auth_header), dest / "tree"
    # Note: every branch's commits; a fetch by commit ID (``git init``, then
    # ``git fetch --filter=blob:none origin <sha>``) is the upgrade if clone time
    # matters (ADR 0018 P.3).
    _git(
        env,
        "clone",
        "--filter=blob:none",
        "--no-checkout",
        "--quiet",
        "--",
        clone_url,
        str(tree),
    )
    _git(env, "checkout", "--force", "--detach", "--quiet", sha, cwd=tree)
    return tree


def sweep_scratch(max_age_s: float = SCRATCH_STALE_S) -> int:
    """Remove every ``SCRATCH_PREFIX`` directory in the temporary directory older than
    ``max_age_s`` (a killed worker's, whose ``finally`` never ran); returns how many."""
    stale = time.time() - max_age_s
    gone = 0
    for path in Path(tempfile.gettempdir()).glob(f"{SCRATCH_PREFIX}*"):
        try:
            if path.is_symlink() or not path.is_dir() or path.stat().st_mtime >= stale:
                continue
        except FileNotFoundError:
            continue
        shutil.rmtree(path, ignore_errors=True)
        gone += not path.exists()
    return gone


@dataclass(frozen=True, slots=True)
class Commit:
    """One non-merge commit. ``author_email`` stays in memory: never store or log it."""

    subject: str
    author_name: str
    author_email: str = field(repr=False)
    paths: tuple[str, ...]


def history(tree: Path) -> list[Commit]:
    """The checkout's non-merge commits of the last ``HISTORY_DAYS`` days, newest first.

    Local only: no header, and no lazy fetch (``--no-renames`` reads trees, never blobs,
    which a blobless clone lacks).

    Note: records split on ``\\x1e``, so one in a subject, name or path garbles or
    drops that one commit, and only that one. Switch to one ``git log`` per field if a
    repo ever does that.

    Raises:
        WorkspaceError: git failed or timed out.
    """
    out = _git(
        _local_env() | {"GIT_NO_LAZY_FETCH": "1"},
        "log",
        f"--since={HISTORY_DAYS}.days",
        "--no-merges",
        "--no-renames",
        "--name-only",
        "-z",
        "--format=%x1e%s%x00%an%x00%ae",
        cwd=tree,
    ).decode(errors="replace")
    commits: list[Commit] = []
    for record in out.split("\x1e")[1:]:
        parts = record.split("\0", 3)
        if len(parts) < 4:
            continue  # a stray \x1e cut this record short
        subject, name, email, rest = parts
        paths = tuple(p for p in rest.removeprefix("\n").split("\0") if p)
        commits.append(Commit(subject, name, email, paths))
    return commits


def codeowners(tree: Path, paths: Sequence[str]) -> str | None:
    """The first CODEOWNERS at ``paths`` that is a regular file inside the checkout,
    at most ``CODEOWNERS_MAX_BYTES``; a symlink is never followed."""
    for path in paths:
        f = tree / path
        if f.is_symlink() or not f.resolve().is_relative_to(tree.resolve()):
            continue
        if f.is_file() and f.stat().st_size <= CODEOWNERS_MAX_BYTES:
            return f.read_text(encoding="utf-8", errors="replace")
    return None


def repos(root: Path) -> list[Path]:
    """Every repo directory under ``root``, the cache sweep's: only
    ``<project uuid>/<connection uuid>/<owner>__<name>`` (or ``_ref__<digest>``),
    so nothing else that shares the directory is ever swept (ADR 0018 D3)."""
    return sorted(
        p
        for p in root.glob("*/*/*__*")
        if _UUID.fullmatch(p.parent.name)
        and _UUID.fullmatch(p.parent.parent.name)
        and p.is_dir()
        and not p.is_symlink()
    )
