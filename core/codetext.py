"""The code text search: SQLite FTS5 in ``text.db``, per commit (ADR 0005 §3, 0018).

``file_fts`` over each code file's text, ``symbol_fts`` over each of its functions' and
methods' own lines, ``model_fts`` over data-model JSON, all ranked by FTS5's ``bm25()``;
and ``file`` holding every included file's original text (tests too), so slices are read
from here and never from ``tree/``. Tests and JSON stay out of the code tables, so they
never shift the code files' word statistics (the bench's ``--no-tests`` corpus); nor does
the root README (kind ``doc``, ADR 0016 §1, for LOGIQ's Linker's map). Identifiers are
split on ``_`` and camelCase before indexing, and queries the same way (:func:`terms`).
Built as ``text.db.tmp`` and then renamed over it, so a query never sees half an index.
"""

import re
import sqlite3
from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path, PurePosixPath

from core.indexer import IndexedNode

# What is indexed, and as which kind. `code` and `test`: every non-JSON file the indexer
# gave a `file` node (tests by core.indexer.is_test). `data_model`: JSON that defines a
# data model, in model_fts only, never in the graph; the excludes are checked first.
MAX_BYTES = 1 << 20  # any file: larger, or holding a NUL byte, is skipped and counted
DATA_MODEL_INCLUDE = ("**/doctype/*/*.json", "**/*.schema.json", "**/schemas/**/*.json")
DATA_MODEL_EXCLUDE = ("**/fixtures/**", "**/test_records.json", "**/node_modules/**")
DATA_MODEL_MAX_BYTES = 256 << 10
_TEST_PART = re.compile(r"(^|[^a-z])test")  # `test` starting a word in any segment
FUNC_KINDS = ("function", "method")
SCHEMA = """
CREATE TABLE file(path TEXT PRIMARY KEY, kind TEXT NOT NULL, text TEXT NOT NULL);
CREATE VIRTUAL TABLE file_fts USING fts5(path UNINDEXED, body);
CREATE VIRTUAL TABLE model_fts USING fts5(path UNINDEXED, body);
CREATE VIRTUAL TABLE symbol_fts USING fts5(
  node_ref UNINDEXED, path UNINDEXED, name UNINDEXED, symbol_kind UNINDEXED,
  start_line UNINDEXED, end_line UNINDEXED, signature UNINDEXED, body);
"""
_FTS = {"code": "file_fts", "data_model": "model_fts"}  # tests, docs: `file` only
VOCAB_TABLES = ("file_fts", "symbol_fts")
"""Where a word counts as the repo's own (ADR 0016 §1): its code files and functions."""

_WORD = re.compile(r"[A-Za-z][a-z]+|[A-Z]+(?![a-z])|\d+")
_STOP_WORDS = "a an and are as at be but by can do does for from has have i if in is it its me my no not of on or our so that the then this to was we when which while with you your py js should would will there their them they get set"
_STOP = frozenset(_STOP_WORDS.split())


def terms(text: str) -> list[str]:
    """snake_case, camelCase and paths → lower-case words, stopwords dropped (the bench's
    tokenizer, so FTS5 scores the words ``hybrid-fn`` was measured on)."""
    words = (m.lower() for m in _WORD.findall(text))
    return [w for w in words if len(w) > 1 and w not in _STOP]


def _data_model(path: str) -> str | None:
    """``data_model`` if the rules include it, ``excluded`` if they exclude it, else None."""
    p = PurePosixPath(path)
    if not any(p.full_match(g) for g in DATA_MODEL_INCLUDE):
        return None
    tested = any(_TEST_PART.search(part.lower()) for part in p.parts)
    if tested or any(p.full_match(g) for g in DATA_MODEL_EXCLUDE):
        return "excluded"
    return "data_model"


def _json_files(tree: Path) -> list[str]:
    out: list[str] = []
    for top, dirs, files in tree.walk():
        dirs[:] = sorted(d for d in dirs if d not in {".git", "node_modules"})
        out += [
            (top / f).relative_to(tree).as_posix() for f in files if f.endswith(".json")
        ]
    return sorted(out)


def _read(tree: Path, path: str, limit: int) -> str | None:
    """The file's text, or None when it's too large, binary, a symlink or not a file."""
    f = tree / path
    if f.is_symlink():
        return None
    f = f.resolve()
    if not f.is_relative_to(tree.resolve()) or not f.is_file():
        return None
    if f.stat().st_size > limit:
        return None
    raw = f.read_bytes()
    return None if b"\0" in raw else raw.decode(errors="replace")


def _readme(tree: Path) -> str | None:
    """The tree's root ``README*``, the first by name; None without one."""
    found = sorted(
        f.name
        for f in tree.iterdir()
        if f.name.lower().startswith("readme") and not f.is_dir()
    )
    return found[0] if found else None


def _files(
    tree: Path, nodes: Sequence[IndexedNode], counts: Counter[str]
) -> dict[str, tuple[str, str]]:
    """path → (kind, text) for every file the rules include; counts the rest (the
    README is never counted: it isn't code)."""
    files: dict[str, tuple[str, str]] = {}
    wanted = [
        (n.path, "test" if n.is_test else "code", MAX_BYTES)
        for n in nodes
        if n.kind == "file" and not n.path.endswith(".json")  # JSON: data models only
    ]
    for path in _json_files(tree):
        kind = _data_model(path)
        if kind == "excluded":
            counts["excluded"] += 1
        elif kind:
            wanted.append((path, kind, DATA_MODEL_MAX_BYTES))
    for path, kind, limit in wanted:
        text = _read(tree, path, limit)
        if text is None:
            counts["too_large"] += 1
        else:
            files[path] = (kind, text)
            counts[kind] += 1
    readme = _readme(tree)
    if readme and readme not in files and (text := _read(tree, readme, MAX_BYTES)):
        files[readme] = ("doc", text)
    return files


def _write(
    tmp: Path, files: dict[str, tuple[str, str]], nodes: Sequence[IndexedNode]
) -> None:
    con = sqlite3.connect(tmp)
    try:
        con.executescript(SCHEMA)
        for path, (kind, text) in files.items():
            con.execute("INSERT INTO file VALUES (?, ?, ?)", (path, kind, text))
            if table := _FTS.get(kind):
                body = " ".join(terms(f"{path} {text}"))
                con.execute(f"INSERT INTO {table} VALUES (?, ?)", (path, body))  # noqa: S608 - a fixed table name
        lines = {p: t.splitlines() for p, (k, t) in files.items() if k == "code"}
        for n in nodes:
            if n.symbol_kind in FUNC_KINDS and n.path in lines:
                body = " ".join(
                    terms("\n".join(lines[n.path][n.start_line - 1 : n.end_line]))
                )
                con.execute(
                    "INSERT INTO symbol_fts VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                    (
                        n.ref,
                        n.path,
                        n.name,
                        n.symbol_kind,
                        n.start_line,
                        n.end_line,
                        n.signature,
                        body,
                    ),
                )
        con.commit()
    finally:
        con.close()


def build(tree: Path, dest: Path, nodes: Sequence[IndexedNode]) -> dict[str, int]:
    """Build ``dest`` (``text.db``) from the checkout and the indexer's nodes.

    Returns:
        The sync's ``text_files`` counts: ``code``, ``test``, ``data_model``,
        ``excluded`` (a data-model JSON an exclude rule dropped) and ``too_large``
        (over the cap, binary, a symlink, or not a regular file inside the tree).
    """
    counts: Counter[str] = Counter(
        dict.fromkeys(("code", "test", "data_model", "excluded", "too_large"), 0)
    )
    files = _files(tree, nodes, counts)
    tmp = dest.with_name(dest.name + ".tmp")
    tmp.unlink(missing_ok=True)
    try:
        _write(tmp, files, nodes)
        tmp.replace(dest)
    except BaseException:
        tmp.unlink(missing_ok=True)
        raise
    return dict(counts)


@dataclass(frozen=True, slots=True)
class FileHit:
    path: str
    terms: list[str]  # the query's words this file holds


@dataclass(frozen=True, slots=True)
class SymbolHit:
    ref: str
    path: str
    name: str
    symbol_kind: str
    start_line: int
    end_line: int
    signature: str | None
    terms: list[str]
    source: str  # its lines, at most the caller's max_lines


def match(words: Sequence[str]) -> str:
    """An FTS5 query matching any of :func:`terms`' ``words``."""
    # terms() leaves only [a-z0-9], so quoting each word is a safe FTS5 query
    # repeats kept: FTS5 scores a repeated query word again, as BM25Okapi did
    return " OR ".join(f'"{w}"' for w in words)


def _marks(n: int) -> str:
    return ", ".join("?" * n)


class TextIndex:
    """Read side of one ``text.db``, opened read-only. Use with ``contextlib.closing``."""

    def __init__(self, db: Path) -> None:
        self._con = sqlite3.connect(f"{db.absolute().as_uri()}?mode=ro", uri=True)

    def close(self) -> None:
        self._con.close()

    def _top(self, table: str, words: Sequence[str], limit: int) -> list[FileHit]:
        if not words:
            return []
        rows = self._con.execute(
            f"SELECT path, body FROM {table} WHERE {table} MATCH ?"  # noqa: S608 - a fixed table name
            " ORDER BY rank, path LIMIT ?",
            (match(words), limit),
        )
        q = set(words)
        return [FileHit(p, sorted(q & set(b.split()))) for p, b in rows]

    def files(
        self, words: Sequence[str], limit: int, under: str | None = None
    ) -> list[FileHit]:
        """The top ``limit`` code files by bm25, ties by path; with ``under``, only the
        files below that directory (``a/b`` or ``a/b/``)."""
        if under is None:
            return self._top("file_fts", words, limit)
        if not words:
            return []
        prefix = under.rstrip("/") + "/"
        rows = self._con.execute(
            "SELECT path, body FROM file_fts WHERE file_fts MATCH ?"
            " AND substr(path, 1, ?) = ? ORDER BY rank, path LIMIT ?",
            (match(words), len(prefix), prefix, limit),
        )
        q = set(words)
        return [FileHit(p, sorted(q & set(b.split()))) for p, b in rows]

    def vocabulary(self, words: Sequence[str]) -> set[str]:
        """The ``words`` (as :func:`terms` splits them) that a code file or function
        of this repo holds, read from FTS5's own vocabulary (``fts5vocab``)."""
        wanted = sorted(set(words))
        if not wanted:
            return set()
        found: set[str] = set()
        for table in VOCAB_TABLES:
            view = f"vocab_{table}"
            self._con.execute(
                f"CREATE VIRTUAL TABLE IF NOT EXISTS temp.{view}"
                f" USING fts5vocab(main, {table}, row)"
            )
            rows = self._con.execute(
                f"SELECT term FROM temp.{view} WHERE term IN ({_marks(len(wanted))})",  # noqa: S608 - a fixed name, placeholders
                wanted,
            )
            found |= {r[0] for r in rows}
        return found

    def readme(self, max_chars: int) -> str | None:
        """The root README's first ``max_chars`` characters; None without one (or in
        a ``text.db`` built before ``doc`` existed)."""
        row = self._con.execute(
            "SELECT text FROM file WHERE kind = 'doc' ORDER BY path LIMIT 1"
        ).fetchone()
        return None if row is None else str(row[0])[:max_chars]

    def models(self, words: Sequence[str], limit: int) -> list[FileHit]:
        """The top ``limit`` data-model files by bm25, ties by path."""
        return self._top("model_fts", words, limit)

    def symbols(
        self, words: Sequence[str], paths: Sequence[str], limit: int, max_lines: int
    ) -> list[SymbolHit]:
        """The top ``limit`` functions and methods in ``paths`` by bm25, ties by ref,
        each with its first ``max_lines`` lines read from the stored text."""
        if not words or not paths:
            return []
        rows = self._con.execute(
            "SELECT s.node_ref, s.path, s.name, s.symbol_kind, s.start_line, s.end_line,"  # noqa: S608 - placeholders only
            f" s.signature, s.body, f.text FROM symbol_fts s JOIN file f ON f.path = s.path"
            f" WHERE symbol_fts MATCH ? AND s.path IN ({_marks(len(paths))})"
            " ORDER BY s.rank, s.node_ref LIMIT ?",
            (match(words), *paths, limit),
        ).fetchall()
        q, out = set(words), list[SymbolHit]()
        for ref, path, name, kind, start, end, sig, body, text in rows:
            lines = text.splitlines()[start - 1 : min(end, start - 1 + max_lines)]
            out.append(
                SymbolHit(
                    ref,
                    path,
                    name,
                    kind,
                    start,
                    end,
                    sig,
                    sorted(q & set(body.split())),
                    "\n".join(lines),
                )
            )
        return out

    def lookup(self, refs: Sequence[str], max_lines: int) -> list[SymbolHit]:
        """The functions and methods under ``refs`` (``<path>#<qualified_name>``), by
        ref, once each, with its first ``max_lines`` lines; a ref this index doesn't
        hold is left out. Act 6 reads the same symbols at a newer commit (ADR 0012 §6)."""
        wanted = list(dict.fromkeys(refs))
        if not wanted:
            return []
        rows = self._con.execute(
            "SELECT s.node_ref, s.path, s.name, s.symbol_kind, s.start_line, s.end_line,"  # noqa: S608 - placeholders only
            f" s.signature, f.text FROM symbol_fts s JOIN file f ON f.path = s.path"
            f" WHERE s.node_ref IN ({_marks(len(wanted))}) ORDER BY s.node_ref",
            tuple(wanted),
        ).fetchall()
        once = {r[0]: r for r in reversed(rows)}  # a ref held twice: its first row
        return [
            SymbolHit(
                ref,
                path,
                name,
                kind,
                start,
                end,
                sig,
                [],
                "\n".join(
                    text.splitlines()[start - 1 : min(end, start - 1 + max_lines)]
                ),
            )
            for ref, path, name, kind, start, end, sig, text in sorted(once.values())
        ]
