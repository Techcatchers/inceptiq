"""LOGIQ's Linker's repo map (ADR 0016 §1): what a repo is made of, in its own words,
built by code from the index alone. Code files (tests left out) with their classes,
functions and methods as ``path#qualified_name(signature)``, each followed by its
docstring's first line, and the root README's first 4 KB. Never a body, a row or an
author.

Code picks the richest tier that fits the repo's share of ``MAP_CHARS``: ``full``,
``symbols`` (no docstrings), ``files``, then ``dirs`` (directories with file counts, as deep
as fits). ``entries`` are exactly what the text shows, so a ref the Linker returns is
checked against what it was sent. ``render`` and ``resolve`` are pure; ``load`` reads.
"""

import uuid
from collections import Counter
from collections.abc import Iterable, Sequence
from contextlib import closing
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from typing import Literal

from core.codetext import TextIndex
from core.db import Session
from core.db.cr_rows import MapNode
from core.db.repos import explorations
from core.knowledge.system_map import SystemMap

MAP_CHARS = 96_000
"""All the maps of one Linker call, about 24K tokens; split evenly across repos."""
DOC_CHARS = 120
README_CHARS = 4_096
FUNCTIONS = frozenset({"function", "method"})
MAX_DEPTH = 6
type Tier = Literal["full", "symbols", "files", "dirs"]


def _doc(text: str | None) -> str:
    first = next((ln.strip() for ln in (text or "").splitlines() if ln.strip()), "")
    return f" — {first[:DOC_CHARS]}" if first else ""


def _symbol(n: MapNode, docs: bool) -> str:
    line = f"{n.ref}{n.signature or ''}" if n.symbol_kind in FUNCTIONS else f"{n.ref}"
    return line + (_doc(n.docstring) if docs else "")


def _files(nodes: Sequence[MapNode]) -> list[str]:
    return sorted({n.path for n in nodes if n.ref is None})


def _symbols(nodes: Sequence[MapNode], docs: bool) -> tuple[list[str], set[str]]:
    lines: list[str] = []
    shown: set[str] = set()
    held: dict[str, list[MapNode]] = {}
    for n in nodes:
        if n.ref:
            held.setdefault(n.path, []).append(n)
    for path in _files(nodes):
        lines.append(path)
        shown.add(path)
        for n in held.get(path, []):
            lines.append(f"  {_symbol(n, docs)}")
            shown.add(n.ref or "")
    return lines, shown


def _dirs(paths: Iterable[str], depth: int) -> tuple[list[str], set[str]]:
    counts: Counter[str] = Counter()
    for path in paths:
        parts = PurePosixPath(path).parts[:-1]
        for d in range(1, min(depth, len(parts)) + 1):
            counts["/".join(parts[:d]) + "/"] += 1
    lines = [f"{d} ({n} files)" for d, n in sorted(counts.items())]
    return lines, set(counts)


def _fit(lines: list[str], budget: int) -> list[str]:
    """Whole lines from the top, within ``budget`` characters."""
    out, used = list[str](), 0
    for line in lines:
        used += len(line) + 1
        if used > budget:
            break
        out.append(line)
    return out


def _tiers(nodes: Sequence[MapNode]) -> Iterable[tuple[Tier, list[str], set[str]]]:
    yield "full", *_symbols(nodes, docs=True)
    yield "symbols", *_symbols(nodes, docs=False)
    files = _files(nodes)
    yield "files", files, set(files)
    for depth in range(MAX_DEPTH, 0, -1):
        yield "dirs", *_dirs(files, depth)


def _map(
    repo: str,
    commit: str,
    tier: Tier,
    text: str,
    shown: Iterable[str],
    kinds: dict[str, str],
) -> SystemMap:
    return SystemMap(
        kind="code",
        object=repo,
        label=repo,
        version=commit,
        tier=tier,
        text=text,
        entries=frozenset(shown),
        kinds=kinds,
    )


def render(
    repo: str, commit: str, nodes: Sequence[MapNode], readme: str | None, budget: int
) -> SystemMap:
    """The richest tier of ``repo``'s map that fits ``budget`` characters, the README
    first. When even the shallowest directories don't fit, the lines that fit."""
    head = f"README (start):\n{readme[:README_CHARS]}\n\n" if readme else ""
    room = budget - len(head)
    kinds = {n.ref: n.symbol_kind or "" for n in nodes if n.ref}
    last: tuple[Tier, list[str], set[str]] = ("dirs", [], set())
    for tier, lines, shown in _tiers(nodes):
        last = (tier, lines, shown)
        if sum(len(ln) + 1 for ln in lines) <= room:
            return _map(repo, commit, tier, head + "\n".join(lines), shown, kinds)
    tier, lines, _ = last
    kept = _fit(lines, room)
    shown = {ln.partition(" (")[0] for ln in kept}
    return _map(repo, commit, tier, head + "\n".join(kept), shown, kinds)


def normalise(ref: str) -> str:
    """A ref as the Linker may write it: copied with its signature or a doc dash."""
    text = ref.strip().partition(" — ")[0].strip()
    if "#" in text:
        text = text.partition("(")[0]
    return text.strip()


def entry(found: SystemMap, ref: str) -> str | None:
    """The map entry ``ref`` names, or None when it isn't one that was sent."""
    text = normalise(ref)
    for candidate in (text, text.rstrip("/") + "/"):
        if candidate in found.entries:
            return candidate
    return None


@dataclass(frozen=True)
class Resolved:
    files: list[str]
    functions: list[str]
    """``path#qualified_name`` of a function or method."""
    dirs: list[str]


def _once(items: list[str]) -> list[str]:
    return list(dict.fromkeys(items))


def resolve(found: SystemMap, refs: Sequence[str]) -> Resolved:
    """Checked entries → files (a file, or a class's file), functions, and
    directories, each once, in the order given."""
    files: list[str] = []
    functions: list[str] = []
    dirs: list[str] = []
    for ref in refs:
        if ref.endswith("/"):
            dirs.append(ref)
        elif "#" in ref and found.kinds.get(ref) in FUNCTIONS:
            functions.append(ref)
        else:
            files.append(ref.partition("#")[0])
    return Resolved(_once(files), _once(functions), _once(dirs))


def readme(text_db: Path) -> str | None:
    with closing(TextIndex(text_db)) as ix:
        return ix.readme(README_CHARS)


async def load(
    session: Session, project_id: uuid.UUID, connection_id: uuid.UUID, repo: str
) -> list[MapNode]:
    """One repo's map nodes, from the ``node`` rows (milliseconds). Note: derived on
    every read; cache it per commit if a large repo's read shows up in the timings."""
    return await explorations.map_nodes(session, project_id, connection_id, repo)
