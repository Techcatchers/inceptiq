"""The only module that runs the code indexer (ADR 0005 §2, PRD 13 §3).

Today it runs CodeGraph v1.2.0 (``codegraph init`` on the checkout, telemetry off,
``HOME`` a temporary directory), reads its ``codegraph.db`` read-only into our own
records, and deletes ``.codegraph/`` before and after, so a repo never supplies its own
index. Blocks: async callers use ``asyncio.to_thread``, inside :func:`slot`.
"""

import asyncio
import json
import os
import re
import secrets
import shutil
import sqlite3
import subprocess
import tempfile
from collections import Counter
from collections.abc import AsyncGenerator, Awaitable
from contextlib import asynccontextmanager
from dataclasses import dataclass, field
from pathlib import Path, PurePosixPath
from typing import cast

from core.redis import connect as redis_connect

INDEXER = "codegraph@1.2.0+text@2"
"""Recorded with each sync: a changed string re-indexes (ADR 0005 §5). ``+text@2``:
``text.db`` holds the root README (ADR 0016 §1), so every repo rebuilds once."""
_EDGE = {
    "contains": "contains",
    "calls": "calls",
    "instantiates": "calls",
    "imports": "imports",
    "implements": "implements",
    "extends": "implements",
    "overrides": "implements",
}
_HEURISTIC = {"fuzzy", "instance-method"}
TIMEOUT_S = 1500  # inside the sync job's 1800 s; the bench's 1.15M lines took 69 s
_TEST_SEGMENTS = {"test", "tests", "__tests__", "spec"}
_TEST_NAME = re.compile(r"^test_|_test\.|\.test\.|\.spec\.|^conftest\.py$")
SLOT_KEY = "iq:index:slot:{}"
SLOT_TTL_S = 2400
"""Longer than the sync job's 1800 s timeout, so a dead worker's slot frees itself."""
SLOT_POLL_S = 2.0
_RELEASE = (
    "if redis.call('get', KEYS[1]) == ARGV[1] then"
    " return redis.call('del', KEYS[1]) end return 0"
)


class IndexerError(Exception):
    """The indexer is missing or failed."""


def is_test(path: str) -> bool:
    """A test file, as ADR 0005 §6 defines it: a ``test``, ``tests``, ``__tests__`` or
    ``spec`` segment, or a name like ``test_*``, ``*_test.*``, ``*.test.*``, ``*.spec.*``
    or ``conftest.py``."""
    p = PurePosixPath(path)
    return bool(_TEST_SEGMENTS & set(p.parts[:-1])) or bool(_TEST_NAME.search(p.name))


@dataclass(frozen=True, slots=True)
class IndexedNode:
    """A file or a symbol. ``ref`` is ``<path>`` or ``<path>#<qualified_name>`` (a repeat
    in one file gets ``~2``, ``~3``); the loader prefixes ``<object>:``."""

    ref: str
    kind: str  # file | symbol
    name: str
    symbol_kind: str | None  # function, method, class…; None for a file
    path: str
    start_line: int
    end_line: int
    signature: str | None
    docstring: str | None
    language: str
    is_test: bool


@dataclass(frozen=True, slots=True)
class IndexedEdge:
    src: str  # an IndexedNode.ref
    dst: str
    kind: str  # calls | contains | imports | implements
    heuristic: bool  # CodeGraph resolved it by a fuzzy or instance-method guess


@dataclass(slots=True)
class Index:
    nodes: list[IndexedNode] = field(default_factory=list[IndexedNode])
    edges: list[IndexedEdge] = field(default_factory=list[IndexedEdge])
    dropped_edges: Counter[str] = field(default_factory=Counter[str])
    """By CodeGraph's kind: an unmapped kind, or an endpoint we don't keep."""


def _run(tree: Path) -> None:
    exe = shutil.which("codegraph")
    if exe is None:
        raise IndexerError("codegraph is not on the PATH")
    with tempfile.TemporaryDirectory() as home:
        env = {
            "PATH": os.environ.get("PATH", ""),
            "HOME": home,
            "DO_NOT_TRACK": "1",
            "CODEGRAPH_TELEMETRY": "0",
            "CODEGRAPH_NO_DAEMON": "1",
            "CODEGRAPH_NO_WATCH": "1",
        }
        try:
            res = subprocess.run(  # noqa: S603 - fixed argv, no shell
                [exe, "init", str(tree)],
                cwd=tree,
                env=env,
                capture_output=True,
                check=False,
                timeout=TIMEOUT_S,
            )
        except subprocess.TimeoutExpired:
            raise IndexerError(f"codegraph timed out after {TIMEOUT_S} s") from None
    if res.returncode:
        err = res.stderr.decode(errors="replace")[-500:]
        raise IndexerError(f"codegraph failed ({res.returncode}): {err}")


def _nodes(con: sqlite3.Connection, out: Index) -> dict[str, str]:
    """Read nodes; returns CodeGraph's ID → our ref. ``import`` placeholders are dropped."""
    refs: dict[str, str] = {}
    seen: Counter[str] = Counter()
    rows = con.execute(
        "SELECT id, kind, name, qualified_name, file_path, start_line, end_line,"
        " signature, docstring, language FROM nodes WHERE kind != 'import'"
        " ORDER BY file_path, start_line, id"
    )
    for nid, kind, name, qual, path, start, end, sig, doc, lang in rows:
        p = PurePosixPath(path)
        if p.is_absolute() or ".." in p.parts:
            raise IndexerError("codegraph returned a path outside the tree")
        base = path if kind == "file" else f"{path}#{qual}"
        seen[base] += 1
        ref = base if seen[base] == 1 else f"{base}~{seen[base]}"
        refs[nid] = ref
        out.nodes.append(
            IndexedNode(
                ref=ref,
                kind="file" if kind == "file" else "symbol",
                name=name,
                symbol_kind=None if kind == "file" else kind,
                path=path,
                start_line=start,
                end_line=end,
                signature=sig,
                docstring=doc,
                language=lang,
                is_test=is_test(path),
            )
        )
    return refs


def _edges(con: sqlite3.Connection, refs: dict[str, str], out: Index) -> None:
    edges: dict[tuple[str, str, str], bool] = {}
    for src, dst, kind, meta in con.execute(
        "SELECT source, target, kind, metadata FROM edges"
    ):
        mapped = _EDGE.get(kind)
        if mapped is None or src not in refs or dst not in refs or src == dst:
            out.dropped_edges[kind] += 1
            continue
        parsed: object = json.loads(meta) if meta else None
        by = (
            cast("dict[str, object]", parsed).get("resolvedBy")
            if isinstance(parsed, dict)
            else None
        )
        key = (refs[src], refs[dst], mapped)
        # one row per (src, dst, kind): heuristic only if every resolution was a guess
        edges[key] = edges.get(key, True) and by in _HEURISTIC
    out.edges.extend(IndexedEdge(s, d, k, h) for (s, d, k), h in edges.items())


def index(tree: Path) -> Index:
    """Index the checkout at ``tree`` into our records. Run it inside :func:`slot`.

    Raises:
        IndexerError: CodeGraph is missing, failed, timed out, or wrote a database we
            can't read or that names a path outside the tree.
    """
    dot = tree / ".codegraph"
    shutil.rmtree(dot, ignore_errors=True)
    try:
        _run(tree)
        out = Index()
        try:
            con = sqlite3.connect(
                f"{(dot / 'codegraph.db').absolute().as_uri()}?mode=ro", uri=True
            )
            try:
                con.execute("PRAGMA trusted_schema=OFF")
                _edges(con, _nodes(con, out), out)
            finally:
                con.close()
        except (sqlite3.Error, ValueError, AttributeError) as exc:
            raise IndexerError(
                f"codegraph.db unreadable: {type(exc).__name__}"
            ) from exc
        return out
    finally:
        shutil.rmtree(dot, ignore_errors=True)


@asynccontextmanager
async def slot(redis_url: str, limit: int) -> AsyncGenerator[None]:
    """Hold one of ``limit`` indexer slots shared by every worker on ``redis_url``
    (``IQ_INDEX_CONCURRENCY``, ADR 0005 §7); wait, polling, until one is free. Each
    slot is a key set ``NX`` with a TTL, released only by its holder's token.

    Note: polls every ``SLOT_POLL_S``, so no queue order among waiters; a cancelled
    job frees its slot while its indexer thread runs on to its own timeout.

    Raises:
        core.redis.RedisUnavailableError: Redis didn't answer.
    """
    client = await redis_connect(redis_url)
    token = secrets.token_hex(16)
    try:
        held: str | None = None
        while held is None:
            for i in range(limit):
                key = SLOT_KEY.format(i)
                taken = client.set(key, token, nx=True, ex=SLOT_TTL_S)
                if await cast("Awaitable[bool | None]", taken):
                    held = key
                    break
            else:
                await asyncio.sleep(SLOT_POLL_S)
        try:
            yield
        finally:
            freed = client.eval(_RELEASE, 1, held, token)
            await cast("Awaitable[int]", freed)
    finally:
        await client.aclose()
