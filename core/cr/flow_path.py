"""The code path, derived by code from a pinned simulation
and the index's edges among its slices: never a model's words or numbers. Pure, as
``core.cr.flow``. The edges are each system's ``links``, recorded as the run was
stored; a row from before them takes the route's ``fallback`` (``core.cr.flow_links``).

- **Rows:** each system's cited functions (code and plain-language cites of its picked
  run, and the draft's target), in call order: a depth-first walk of the ``calls``
  edges between them, callees by the line their caller first calls them at. Planning
  walks the ``reads`` edges the same way, a reader before what it reads, and what it
  reads by where its formula names it.
- **Changed:** each hunk of the picked run's ``code`` draft is placed in today's file
  by its ``-`` and kept lines as one block (check 6 made them the target slice's own),
  then mapped to the innermost cited function holding its first change;
  ``changed_at`` are the after-file lines. A ``planning_formula`` draft changes its
  target line item.
- **New steps:** a Python draft's added calls to a name no sent slice defines or calls
  today, listed under the function the hunk changes, after its callees.
- **Rule links:** the 1-based ``today`` and ``after`` lines whose cites name the row.
"""

import builtins
import keyword
import math
import re
from collections.abc import Collection, Mapping
from dataclasses import dataclass, field

from core.agents.protolab import patch
from core.agents.protolab.schemas import Draft, Line, SystemRef
from core.agents.protolab.structure import SourceSlice
from core.cr import flow, flow_trace
from core.cr.conformance import Pinned
from core.cr.sim_schemas import DraftLands, Flow, PathRow, RuleSteps, SystemPath

type Link = tuple[str, str]
"""``(caller, callee)`` for code, ``(reader, read)`` for planning: two slice refs."""
_CALL = re.compile(r"(?:(?<![.\w])|(?<=\bself\.)|(?<=\bcls\.))([A-Za-z_]\w*)\s*\(")
"""A bare call, ``self.`` or ``cls.``: an attribute call (``deal.notes.append``) isn't
one of the code's own steps."""
_DEFINES = re.compile(r"\b(?:def|function|func|fn)\s+([A-Za-z_]\w*)")
_STRING = re.compile(r"\"[^\"]*\"|'[^']*'")
# Note: new steps only for a ``.py`` target, from its added lines' code with strings
# and comments dropped; Python's keywords, builtins and Capitalised names (classes)
# aren't steps. Another language, or a call split over lines, waits for a parser.
_NOT_STEPS = frozenset(keyword.kwlist) | frozenset(dir(builtins))


@dataclass
class _Change:
    first: int
    """Today's line of the hunk's first change: where it maps to a function."""
    changed: list[int] = field(default_factory=list[int])
    added: list[tuple[int, str]] = field(default_factory=list[tuple[int, str]])
    removed: list[str] = field(default_factory=list[str])


@dataclass
class _System:
    ref: SystemRef
    draft: Draft | None
    sources: dict[str, SourceSlice]
    cited: list[str]
    edges: set[Link]
    reads: list[str]
    changes: dict[str, list[_Change]] = field(default_factory=dict[str, list[_Change]])
    news: dict[str, dict[str, list[int]]] = field(
        default_factory=dict[str, dict[str, list[int]]]
    )

    @property
    def code(self) -> bool:
        return self.ref.kind == "code"


def _lines(src: SourceSlice) -> list[str]:
    return src.text.split("\n")


def _end(src: SourceSlice) -> int:
    return src.start_line + len(_lines(src)) - 1


def _name(src: SourceSlice, *, code: bool) -> str:
    if not code:
        return src.path.partition(" / ")[2] or src.path
    return re.split(r"::|\.", src.ref.rsplit("#", 1)[-1])[-1]


def _call_lines(src: SourceSlice, name: str) -> list[int]:
    called = re.compile(rf"\b{re.escape(name)}\s*\(")
    return [
        src.start_line + i
        for i, line in enumerate(_lines(src))
        if called.search(patch.code_part(line))
    ]


def _hunks(text: str) -> list[list[tuple[str, str]]]:
    """A stored draft (check 6 passed it) as hunks of body lines, each its mark and
    text. A header's numbers are the model's, so they're never read."""
    out: list[list[tuple[str, str]]] = []
    for line in text.replace("\r\n", "\n").splitlines():
        if not out and line[:4] in {"--- ", "+++ "}:
            continue
        if patch.HUNK.match(line):
            out.append([])
        elif line != patch.NO_NEWLINE:
            if not out:
                out.append([])
            out[-1].append((line[:1], line[1:]))
    return out


def _find(have: list[str], line: str, pos: int) -> int:
    """``line``'s slice index: its next copy at or after ``pos``, else its first; a
    blank line (or one check 6 let through unmatched) takes ``pos``."""
    want = line.rstrip()
    if want:
        for i in [*range(pos, len(have)), *range(pos)]:
            if have[i] == want:
                return i
    return min(pos, len(have) - 1)


def _places(have: list[str], old: list[str], pos: int) -> list[int]:
    """Where a hunk's ``-`` and kept lines (``old``, rstripped) sit in the slice: as
    one consecutive block, first at or after ``pos``, else anywhere; with no block,
    each line at its next copy (``_find``). Note: a block repeated in the slice
    takes the first copy after the hunk before it."""
    k = len(old)
    starts = range(len(have) - k + 1)
    for i in [*(i for i in starts if i >= pos), *(i for i in starts if i < pos)]:
        if k and have[i : i + k] == old:
            return list(range(i, i + k))
    out: list[int] = []
    for line in old:
        out.append(i := _find(have, line, pos))
        pos = i + 1
    return out


def _changes(text: str, target: SourceSlice) -> list[_Change]:
    """Each hunk's changed lines, numbered from the target slice: its ``-`` and kept
    lines placed together (``_places``), an added line after the line before it;
    after-file numbers shift by the lines added and removed so far."""
    have = [x.rstrip() for x in _lines(target)]
    out: list[_Change] = []
    pos, delta = 0, 0
    for body in _hunks(text):
        at = iter(_places(have, [t.rstrip() for m, t in body if m != "+"], pos))
        change: _Change | None = None
        for mark, line in body:
            if mark == "+":
                n = target.start_line + pos + delta
                change = change or _Change(first=target.start_line + max(pos - 1, 0))
                change.added.append((n, line))
                change.changed.append(n)
                delta += 1
                continue
            i = next(at)
            pos = i + 1
            if mark == "-":
                change = change or _Change(first=target.start_line + i)
                change.removed.append(line)
                change.changed.append(target.start_line + i + delta)
                delta -= 1
        if change is not None:
            out.append(change)
    return out


def _owner(s: _System, target: SourceSlice, line: int) -> str:
    """The innermost cited function of the target's file holding ``line``."""
    holding = [
        src
        for ref in s.cited
        if (src := s.sources[ref]).path == target.path
        and src.start_line <= line <= _end(src)
    ]
    best = min(holding, key=lambda x: _end(x) - x.start_line, default=target)
    return best.ref


def _calls(line: str) -> list[str]:
    """The names a line's code calls (``_CALL``), its strings and comment dropped."""
    return _CALL.findall(patch.code_part(_STRING.sub('""', line)))


def _place_draft(s: _System) -> None:
    draft = s.draft
    if not s.code or draft is None or draft.kind != "code":
        return
    target = s.sources.get(draft.target_ref)
    if target is None:
        return
    found = _changes(draft.text, target)
    py = target.path.endswith(".py")
    known = {_name(src, code=True) for src in s.sources.values()}
    for src in s.sources.values():
        known |= {n for line in _lines(src) for n in _DEFINES.findall(line)}
        known |= {n for line in _lines(src) for n in _calls(line)}
    defined = {d for c in found for _, line in c.added for d in _DEFINES.findall(line)}
    for c in found:
        owner = _owner(s, target, c.first)
        s.changes.setdefault(owner, []).append(c)
        for n, line in c.added if py else ():
            for name in _calls(line):
                if name in known or name in defined or name in _NOT_STEPS:
                    continue
                if not name[0].isupper():
                    s.news.setdefault(owner, {}).setdefault(name, []).append(n)


def _top_level(args: str) -> list[str]:
    """``args`` split on its commas outside brackets."""
    parts: list[str] = []
    depth, part = 0, ""
    for ch in args:
        depth += (ch in "([{") - (ch in ")]}")
        if ch == "," and depth == 0:
            parts.append(part)
            part = ""
        else:
            part += ch
    return [*parts, part]


def _params(lines: list[str], name: str) -> list[str] | None:
    """The parameter names on the first line naming ``name(``, each the name before
    its ``:`` or ``=``; None when no line names it."""
    called = re.compile(rf"\b{re.escape(name)}\s*\((.*)\)")
    for line in lines:
        if found := called.search(line):
            heads = (
                re.split(r"[:=]", part, maxsplit=1)[0] for part in _top_level(found[1])
            )
            return [m[0] for head in heads if (m := patch.IDENT.search(head))]
    return None


def _takes(changes: list[_Change], name: str) -> list[str]:
    before = _params([x for c in changes for x in c.removed], name)
    after = _params([x for c in changes for _, x in c.added], name)
    if before is None or after is None:
        return []
    return [x for x in after if x not in before]


def _rule_steps(lines: Mapping[str, list[Line]], ref: str) -> RuleSteps:
    def hit(half: str) -> list[int]:
        return [
            i
            for i, line in enumerate(lines[half], 1)
            if any(c.ref == ref for c in line.cites)
        ]

    return RuleSteps(today=hit("today"), after=hit("after"))


def _row(s: _System, ref: str, depth: int, parent: str | None) -> PathRow:
    src, code, draft = s.sources[ref], s.code, s.draft
    name = _name(src, code=code)
    mine = s.changes.get(ref, [])
    formula = (
        draft is not None
        and draft.kind == "planning_formula"
        and draft.target_ref == ref
        and not code
    )
    return PathRow(
        ref=ref,
        name=name,
        file=src.path if code else src.path.partition(" / ")[0],
        lines=[src.start_line, _end(src)] if code else None,
        depth=depth,
        called_at=_call_lines(s.sources[parent], name) if code and parent else [],
        today="called" if parent else "entry",
        after="changed" if mine or formula else "same",
        changed_at=sorted({n for c in mine for n in c.changed}),
        takes=_takes(mine, name),
        defined=True,
        reads=[],
        rule_steps=_rule_steps({"today": s.ref.today, "after": s.ref.after}, ref),
        formula_today=None if code else src.text or None,
        formula_after=draft.text if formula and draft else None,
    )


def _new_rows(s: _System, caller: str, depth: int) -> list[PathRow]:
    return [
        PathRow(
            ref=None,
            name=name,
            file=None,
            lines=None,
            depth=depth,
            called_at=sorted(set(at)),
            today="absent",
            after="new",
            changed_at=[],
            takes=[],
            defined=False,
            reads=s.reads,
            rule_steps=RuleSteps(today=[], after=[]),
        )
        for name, at in s.news.get(caller, {}).items()
    ]


def _rows(s: _System) -> list[PathRow]:
    """Depth first from each function no other cited one calls (then any left in a
    cycle), callees by where their caller first calls them, new steps last."""
    index = {r: i for i, r in enumerate(s.cited)}

    def first_call(parent: str, child: str) -> float:
        """Code: the line ``parent`` first calls ``child`` at; planning: where its
        formula first names it."""
        name = _name(s.sources[child], code=s.code)
        if not s.code:
            found = s.sources[parent].text.find(name)
            return math.inf if found < 0 else found
        return min(_call_lines(s.sources[parent], name), default=math.inf)

    kids = {
        r: sorted(
            (b for a, b in s.edges if a == r),
            key=lambda b, r=r: (first_call(r, b), index[b]),
        )
        for r in s.cited
    }
    out: list[PathRow] = []
    seen: set[str] = set()

    def visit(ref: str, depth: int, parent: str | None) -> None:
        if ref in seen:
            return
        seen.add(ref)
        out.append(_row(s, ref, depth, parent))
        for kid in kids[ref]:
            visit(kid, depth + 1, ref)
        out.extend(_new_rows(s, ref, depth + 1))

    called = {b for _, b in s.edges}
    for ref in [*(r for r in s.cited if r not in called), *s.cited]:
        visit(ref, 0, None)
    return out


def _proposed_reads(p: Pinned, system: str) -> list[str]:
    proposed = set(p.frame.proposed.fields()) if p.frame.proposed else set[str]()
    alias = flow.aliases(p)
    named = [
        alias.get(x, x)
        for c in flow.picked_cells(p)
        if c.system == system
        for step in flow.steps_of(c.to_be.trace)
        for x in [step.node, *(u for u in step.uses if isinstance(u, str))]
    ]
    return [x for x in dict.fromkeys(named) if x in proposed]


def _system(p: Pinned, ref: SystemRef, fallback: Collection[Link]) -> SystemPath | None:
    logic = p.logic(ref.id)
    if logic is None or ref.kind == "database":
        return None
    sources = {src.ref: src for src in ref.sources}
    cites = [
        *logic.as_is.cites,
        *logic.to_be.cites,
        *(c for line in [*ref.today, *ref.after] for c in line.cites),
    ]
    named = [c.ref for c in cites] + ([logic.draft.target_ref] if logic.draft else [])
    cited = [r for r in dict.fromkeys(named) if r in sources]
    links = ref.links if ref.links is not None else fallback
    s = _System(
        ref=ref,
        draft=logic.draft,
        sources=sources,
        cited=cited,
        edges={(a, b) for a, b in links if a != b and a in cited and b in cited},
        reads=_proposed_reads(p, ref.id),
    )
    _place_draft(s)
    target = sources.get(logic.draft.target_ref) if logic.draft else None
    lands = None
    if target is not None:
        at = {n for cs in s.changes.values() for c in cs for n in c.changed}
        lands = DraftLands(
            ref=target.ref,
            name=_name(target, code=s.code),
            file=target.path if s.code else target.path.partition(" / ")[0],
            at=sorted(at),
        )
    return SystemPath(
        system_id=ref.id,
        label=ref.label,
        today=ref.today,
        after=ref.after,
        kind="code" if s.code else "planning",
        commit=ref.commit,
        rows=_rows(s),
        lands=lands,
        reads=s.reads,
    )


def paths(p: Pinned, fallback: Collection[Link] = ()) -> list[SystemPath]:
    """Each code or planning system's path on its picked run, in the matrix's order;
    ``fallback`` the edges for a system that recorded no ``links`` (an older row)."""
    return [
        found
        for ref in p.matrix.systems
        if (found := _system(p, ref, fallback)) is not None
    ]


def flow_of(p: Pinned, fallback: Collection[Link] = ()) -> Flow:
    """The whole flow both pages show: the graph, the path and the trace."""
    return flow.derive(p).model_copy(
        update={"paths": paths(p, fallback), "trace": flow_trace.trace(p)}
    )
