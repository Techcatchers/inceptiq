"""Ground truth for E4 pairs: changed files, and the functions each diff hunk touches.

The functions come from Python's `ast` on the file at the base commit, so the gold does
not depend on any indexer under test. JS files count for file recall only.
"""

import ast
import re
from dataclasses import dataclass

_HUNK = re.compile(r"^@@ -(\d+)(?:,(\d+))? \+\d+(?:,\d+)? @@")
_TEST_PART = re.compile(r"(^|/)(tests?|cypress)/|(^|/)test_[^/]*$|_test\.(py|js)$")


@dataclass(frozen=True, slots=True)
class Hunk:
    old_start: int  # 1-based; for a pure insertion, the line it is inserted after
    old_count: int  # 0 = pure insertion
    added_indent: int | None  # indentation of the first non-blank added line


@dataclass(frozen=True, slots=True)
class FuncSpan:
    qualname: str
    name: str
    start: int  # first decorator line, else the `def` line
    end: int
    col: int  # the `def` column


def is_code(path: str) -> bool:
    return path.endswith((".py", ".js"))


def is_test(path: str) -> bool:
    return bool(_TEST_PART.search(path))


def parse_hunks(diff: str) -> dict[str, list[Hunk]]:
    """`git diff -U0` text → old-side hunks per pre-image path (new files are skipped)."""
    out: dict[str, list[Hunk]] = {}
    path: str | None = None
    pending: tuple[int, int] | None = None
    indent: int | None = None

    def flush() -> None:
        if path is not None and pending is not None:
            out.setdefault(path, []).append(Hunk(pending[0], pending[1], indent))

    for line in diff.splitlines():
        if line.startswith("--- "):
            flush()
            pending = None
            path = line[6:] if line.startswith("--- a/") else None
        elif m := _HUNK.match(line):
            flush()
            pending = (int(m[1]), 1 if m[2] is None else int(m[2]))
            indent = None
        elif line.startswith("+") and not line.startswith("+++") and indent is None:
            body = line[1:]
            if body.strip():
                indent = len(body) - len(body.lstrip())
    flush()
    return out


def function_spans(source: str) -> list[FuncSpan]:
    """Every `def` (nested ones too), with a dotted qualname like `Class.method`."""
    spans: list[FuncSpan] = []

    def walk(node: ast.AST, prefix: str) -> None:
        for child in ast.iter_child_nodes(node):
            if isinstance(child, ast.FunctionDef | ast.AsyncFunctionDef):
                qual = f"{prefix}{child.name}"
                start = min([d.lineno for d in child.decorator_list] + [child.lineno])
                end = child.end_lineno or child.lineno
                spans.append(FuncSpan(qual, child.name, start, end, child.col_offset))
                walk(child, qual + ".")
            elif isinstance(child, ast.ClassDef):
                walk(child, f"{prefix}{child.name}.")
            else:
                walk(child, prefix)

    walk(ast.parse(source), "")
    return spans


def _innermost(spans: list[FuncSpan], line: int) -> FuncSpan | None:
    inside = [s for s in spans if s.start <= line <= s.end]
    return max(inside, key=lambda s: s.start, default=None)


def touched_functions(source: str, hunks: list[Hunk]) -> list[FuncSpan]:
    """The innermost function around each hunk's removed lines.

    A pure insertion after line `a` counts for the innermost function holding `a`
    only when the added code is indented deeper than that `def`, so code appended to
    the end of a body counts and a new top-level function after it does not.
    """
    spans = function_spans(source)
    hit: dict[str, FuncSpan] = {}
    for h in hunks:
        if h.old_count:
            lines = range(h.old_start, h.old_start + h.old_count)
            found = [f for ln in lines if (f := _innermost(spans, ln))]
        else:
            f = _innermost(spans, h.old_start)
            deeper = (
                f is not None and h.added_indent is not None and h.added_indent > f.col
            )
            found = [f] if f is not None and deeper else []
        for f in found:
            hit.setdefault(f.qualname, f)
    return sorted(hit.values(), key=lambda s: s.start)
