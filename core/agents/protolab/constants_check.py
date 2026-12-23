"""Check 11 (PROTOLAB 0.5.0): the constants the cited code computes with are the frame's
params. A Logic program may hold no number but 0, 1 and -1 (``core.sandbox.check``) and
can't add a param, so a constant the frame leaves out refuses every run that reproduces
it (``pricing-rule``'s tiers, 21 Nov). Pure: no model, no sandbox.

Only the pieces the frame rests on (``frame.cites``) are read. A ``.py`` slice is parsed
(``textwrap.dedent``) and walked with the sandbox lint's own rule: an int or float other
than 0 and 1, or a number in a string passed to ``Decimal``, ``Fraction``, ``float``,
``int`` or ``complex``. Never counted: a subscript's index (``x[2]``, ``x[:3]``),
``range(...)``'s arguments, a keyword argument's value, a comparison with a status code,
a version or a tuple of literals, and scientific notation. Any other piece, or a slice
that doesn't parse, is read as text, more narrowly: its comments (by the path's suffix)
and strings blanked, a number counts when an arithmetic, comparison or augmented
operator touches it, a line assigns it to a plain name (alone or in a literal list,
tuple or dict), or it is a planning formula's whole line.

A ``cite`` or ``contract`` param of that value, sign aside, covers a constant; the
change's own values (request, decision, question, assumed) don't, since today's logic
keeps today's figure. Waived on the last reply (``derive.frame``), as check 10 is: the
frame stands, and a run that needed the constant is refused on its own.
Note: one parser (Python) and a lexical reader for the rest; a multi-line literal
outside Python is missed. A parser per language if refusals show the need.
"""

import ast
import re
import textwrap

from core.agents.protolab.figures import displayed
from core.agents.protolab.pieces import Piece
from core.agents.protolab.schemas import Frame, FromCite, FromContract

MAX_LISTED = 8
"""Constants named per frame; the rest are counted."""
# core.sandbox holds the same two (only the simulate job imports it; a test keeps them equal)
NUMBER_CALLS = frozenset({"Decimal", "Fraction", "complex", "float", "int"})
ALLOWED_NUMBERS = (0, 1)
_SKIP_NAMES = ("status", "version")
"""A comparison with one of these reads a status code or a version, not a rule."""

_BLOCK = re.compile(r'""".*?"""|\'\'\'.*?\'\'\'', re.DOTALL)
_STRING = re.compile(r'"(?:[^"\\\n]|\\.)*"|\'(?:[^\'\\\n]|\\.)*\'')
_HASH = re.compile(r"#.*")
_SLASHES = re.compile(r"//.*")
_C_BLOCK = re.compile(r"/\*.*?\*/", re.DOTALL)
_COMMENTS = {
    ".py": (_HASH,),
    ".js": (_C_BLOCK, _SLASHES),
    ".ts": (_C_BLOCK, _SLASHES),
    ".php": (_C_BLOCK, _SLASHES, _HASH),
}
"""Comment syntax by the path's suffix: never ``//`` in Python, its floor division."""
_INDEX = re.compile(r"(?<=[\w)\]])\[[\s\d:+-]*\]")
_RANGE = re.compile(r"\brange\s*\([\s\d,+-]*\)")
_NUMBER = re.compile(r"(?<![\w.])(?<![eE]-)(?<![eE]\+)\d+(?:\.\d+)?(?![\w.])")
_BEFORE = re.compile(r"(?:[-+*/%<>]|[-+*/%=!<>]=)\s*\(*\s*-?\s*$")
_AFTER = re.compile(r"^\s*\)*\s*(?:[-+*/%<>]|[=!]=)")
_ASSIGN = re.compile(
    r"^\s*(?:(?:const|let|var)\s+)?\$?[A-Za-z_][\w.]*\s*(?::[^=]+)?=(?!=)(?P<rhs>.*)$"
)
_LITERAL = re.compile(r"[\s\d.,:;\"'+\-\[\](){}]*")
_LONE = re.compile(r"\s*-?\d+(?:\.\d+)?\s*")


def _suffix(path: str) -> str:
    return path[path.rfind(".") :].casefold() if "." in path else ""


def _named(node: ast.AST) -> str:
    match node:
        case ast.Name(id=name) | ast.Attribute(attr=name):
            return name.casefold()
        case _:
            return ""


def _skipped(tree: ast.AST) -> set[int]:
    """The constants under a subscript, ``range(...)``, a keyword argument, or a
    comparison with a status, a version or a tuple of literals."""
    roots: list[ast.AST] = []
    for node in ast.walk(tree):
        match node:
            case ast.Subscript(slice=index):
                roots.append(index)
            case ast.Call(func=ast.Name(id="range"), args=args):
                roots += args
            case ast.Call(keywords=keywords):
                roots += [k.value for k in keywords]
            case ast.Compare(left=left, comparators=rest) if any(
                isinstance(o, ast.Tuple) or any(s in _named(o) for s in _SKIP_NAMES)
                for o in (left, *rest)
            ):
                roots.append(node)
            case _:
                pass
    return {id(n) for root in roots for n in ast.walk(root)}


def _python(piece: Piece) -> dict[str, list[int]] | None:
    """The numbers a Python slice computes with, by the sandbox lint's rule; None when
    the slice doesn't parse."""
    source = textwrap.dedent("\n".join(piece.lines))
    try:
        tree = ast.parse(source)
    except SyntaxError, ValueError, RecursionError, MemoryError:
        return None
    skip = _skipped(tree)
    found: dict[str, list[int]] = {}
    for node in ast.walk(tree):
        value: str | None = None
        match node:
            case ast.Constant(value=int() | float() as v) if (
                id(node) not in skip
                and not isinstance(v, bool)
                and v not in ALLOWED_NUMBERS
                and "e" not in (ast.get_source_segment(source, node) or "").casefold()
            ):
                value = displayed(v)
            case ast.Call(
                func=ast.Name(id=name) | ast.Attribute(attr=name),
                args=[ast.Constant(value=str() as text), *_],
            ) if name in NUMBER_CALLS and id(node) not in skip:
                value = displayed(text)
            case _:
                pass
        if value is not None and value not in {"0", "1", "-1"}:
            line = piece.start_line + getattr(node, "lineno", 1) - 1
            found.setdefault(value.removeprefix("-"), []).append(line)
    return {v: sorted(set(lines)) for v, lines in found.items()}


def _blank(match: re.Match[str]) -> str:
    return re.sub(r"[^\n]", " ", match.group())


def _code_lines(piece: Piece) -> list[str]:
    """The piece's lines with strings and comments blanked, line for line."""
    suffix = _suffix(piece.path)
    text = "\n".join(piece.lines)
    if suffix == ".py":
        text = _BLOCK.sub(_blank, text)
    text = _STRING.sub('""', text)
    for comment in _COMMENTS.get(suffix, ()):
        text = comment.sub(_blank, text)
    return [_RANGE.sub(_blank, _INDEX.sub(_blank, line)) for line in text.split("\n")]


def _assigned(line: str) -> bool:
    """A line that sets a plain name to literals only; not a keyword argument on its own
    line (``timeout=30,``), nor the tail of a call (``rate=3)``)."""
    m = _ASSIGN.match(line)
    rhs = m.group("rhs").strip() if m else ""
    closers = sum(rhs.count(c) for c in ")]}")
    openers = sum(rhs.count(c) for c in "([{")
    return (
        bool(rhs)
        and not rhs.endswith(",")
        and closers <= openers
        and bool(_LITERAL.fullmatch(rhs))
    )


def _lexical(piece: Piece) -> dict[str, list[int]]:
    found: dict[str, list[int]] = {}
    for i, line in enumerate(_code_lines(piece)):
        if "version" in line.casefold():
            continue
        whole = piece.module is not None and bool(_LONE.fullmatch(line))
        assigned = whole or _assigned(line)
        status = "status" in line.casefold()
        for m in _NUMBER.finditer(line):
            value = displayed(m.group())
            touched = _BEFORE.search(line[: m.start()]) or _AFTER.match(line[m.end() :])
            if value in (None, "0", "1") or not (assigned or touched):
                continue
            if status and value.isdigit() and 100 <= int(value) <= 599:
                continue
            lines = found.setdefault(value, [])
            if piece.start_line + i not in lines:
                lines.append(piece.start_line + i)
    return found


def constants(piece: Piece) -> dict[str, list[int]]:
    """Each number the piece computes with (as ``displayed`` gives it, unsigned), with
    its file line numbers."""
    if _suffix(piece.path) == ".py" and (parsed := _python(piece)) is not None:
        return parsed
    return _lexical(piece)


def _covered(frame: Frame) -> set[str]:
    return {
        d.removeprefix("-")
        for p in frame.params
        if isinstance(p.source, FromCite | FromContract)
        and (d := displayed(p.value)) is not None
    }


def problems(frame: Frame, pieces: dict[str, Piece]) -> list[str]:
    """Check 11 on the pieces the frame cites: each constant no ``cite`` or
    ``contract`` param holds, at most ``MAX_LISTED`` named; empty when it covers all."""
    covered = _covered(frame)
    found = [
        f"constant {value} on {ref} line {lines[0]} has no param: if the logic reads"
        f" or keeps it, add a param with the code's value {value} and the source"
        f' {{"cite": "{ref}", "lines": {lines}}}, beside any new value the change'
        " sets, since a program holds no number but 0, 1 and -1"
        for ref in dict.fromkeys(frame.cites)
        if (piece := pieces.get(ref)) is not None
        for value, lines in constants(piece).items()
        if value not in covered
    ]
    if len(found) > MAX_LISTED:
        more = len(found) - MAX_LISTED
        found = [*found[:MAX_LISTED], f"and {more} more constants of the sent code"]
    return found
