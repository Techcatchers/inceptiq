"""A draft's text as check 6 reads it (ADR 0012 §3b): the unified-diff grammar, and how
a number in a draft is read. Pure. Shared by check 6 (``draft_check.py``) and the
eval's ``drafts_valid``, so they agree; ``web/ui/text-diff.ts``'s ``parsePatch`` reads
the same grammar, so the page never shows a line this skipped:

- Lines break on ``\\n`` or ``\\r\\n`` only; any other line break refuses the draft.
- ``--- `` and ``+++ `` are file headers only before the first hunk header or body
  line, and each names the target's path (``a/`` or ``b/`` before it allowed).
- A hunk header is ``^@@ -\\d+(,\\d+)? \\+\\d+(,\\d+)? @@``; any text after it is read
  as an added line's would be (rule 3 checks it), and its line numbers aren't.
- ``\\ No newline at end of file``, exactly.
- Every other line, a blank one included, starts with ``-`` (removed), ``+`` (added)
  or a space (kept).
"""

import re
from collections.abc import Collection
from dataclasses import dataclass
from decimal import Decimal

HUNK = re.compile(r"@@ -\d+(?:,\d+)? \+\d+(?:,\d+)? @@")
NO_NEWLINE = "\\ No newline at end of file"
_BREAKS = re.compile("[\r\v\f\x1c\x1d\x1e\x85\u2028\u2029]")
IDENT = re.compile(r"\b[A-Za-z_]\w*")
_DIGITS = r"\d(?:_?\d)*"
NUMBER = (
    r"(?<![\w.])(?:0[xX][0-9a-fA-F](?:_?[0-9a-fA-F])*|0[oO][0-7](?:_?[0-7])*"
    rf"|0[bB][01](?:_?[01])*|(?:{_DIGITS}(?:\.(?:{_DIGITS})?)?|\.{_DIGITS})"
    rf"(?:[eE][+-]?{_DIGITS})?)(?![\w.])"
)
"""A number as code writes it, read whole: ``1e1``, ``15e-2``, ``0.0_8``, ``0x1F``."""
_OPERAND = rf"(?:\(\s*{NUMBER}\s*\)|{NUMBER})"
_COMPOSED = re.compile(rf"{_OPERAND}\s*(?:\*\*|//|[-+*/%^])\s*{_OPERAND}")
_QUOTED = re.compile(r'"(?:[^"\\\n]|\\.)*"|(?<![A-Za-z])\'(?:[^\'\\\n]|\\.)*\'')
"""A quoted string on one line (``"2027-02-01"``, ``'0.5'``): text, not arithmetic. An
apostrophe inside a word (``don't``) opens none."""
_COMMENT = ("#", "//", "--", "/*", "*")
_MAX_EXPONENT = 40


@dataclass(frozen=True)
class Patch:
    removed: tuple[str, ...]
    kept: tuple[str, ...]
    added: tuple[str, ...]
    """Added lines, and any text after a hunk header: what rule 3 reads."""
    problems: tuple[str, ...]


def _header(line: str, n: int, path: str) -> list[str]:
    named = line[4:].strip()
    if named in {path, f"a/{path}", f"b/{path}"}:
        return []
    return [f"draft line {n}: a --- or +++ line names {path}"]


def _hunk(line: str, n: int, added: list[str]) -> list[str]:
    head = HUNK.match(line)
    if head is None:
        return [f"draft line {n}: a hunk header reads @@ -12,2 +12,3 @@"]
    if rest := line[head.end() :].strip():
        added.append(rest)
    return []


def parse(text: str, path: str) -> Patch:
    """``text`` read as a unified diff against the file at ``path``."""
    text = text.replace("\r\n", "\n")
    if _BREAKS.search(text):
        return Patch((), (), (), ("draft: break lines with a newline only",))
    by_mark: dict[str, list[str]] = {"-": [], " ": [], "+": []}
    added: list[str] = []
    problems: list[str] = []
    body = False
    for n, line in enumerate(text.splitlines(), 1):
        if not body and line[:4] in {"--- ", "+++ "}:
            problems += _header(line, n, path)
        elif line.startswith("@@"):
            problems += _hunk(line, n, added)
            body = True
        elif line != NO_NEWLINE:
            body = True
            if (mark := line[:1]) in by_mark:
                by_mark[mark].append(line[1:])
            else:
                problems.append(f"draft line {n}: start it with '-', '+' or a space")
    removed, kept, plus = by_mark["-"], by_mark[" "], by_mark["+"]
    if not removed and not plus:
        problems.append("draft: a patch removes or adds at least one line")
    return Patch(tuple(removed), tuple(kept), (*plus, *added), tuple(problems))


def code_part(line: str) -> str:
    """A line's code, comments dropped: a comment-only line is empty, and a trailing
    ``#`` or ``//`` comment goes. Note: a ``#`` inside a string is cut too, so a
    figure there can't be lent (stricter, never looser)."""
    if line.strip().startswith(_COMMENT):
        return ""
    return re.split(r"#|//", line, maxsplit=1)[0]


def _value(token: str) -> str:
    """A number token normalised (``1e1`` → ``10``); one too large to read stays as
    written, so it never equals an allowed figure."""
    plain = token.replace("_", "")
    if plain[:2].lower() in {"0x", "0o", "0b"}:
        found = Decimal(int(plain, 0))
    else:
        found = Decimal(plain)
    if abs(found.adjusted()) > _MAX_EXPONENT:
        return token
    return format(found.normalize(), "f")


def numbers(text: str, known: Collection[str]) -> set[str]:
    """Every number ``text`` states, unsigned. Digits inside a name the target already
    uses (``known``) aren't one; a new name's are (``x2`` states 2)."""
    found = {
        _value(d)
        for name in IDENT.findall(text)
        if name not in known
        for d in re.findall(r"\d+", name)
    }
    # names padded, so a figure right after one (``v0.15``, ``_0.15``) still reads whole
    return found | {_value(t) for t in re.findall(NUMBER, IDENT.sub(" x ", text))}


def composed(text: str) -> bool:
    """Two numbers joined by an arithmetic operator (``1 + 1``, ``0.08 * 1e1``): a
    figure built from allowed ones, refused as ``core.sandbox`` refuses it in code. A
    quoted string is text (PROTOLAB 0.7.3: an ISO date, ``"2027-02-01"``, read as
    2027 minus 2 minus 1 and refused both runs' drafts on two live cases); its numbers
    are still each checked as figures (``numbers``)."""
    return bool(_COMPOSED.search(IDENT.sub("x", _QUOTED.sub('""', text))))
