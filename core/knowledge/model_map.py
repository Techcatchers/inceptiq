"""LOGIQ's Linker's model map (ADR 0016 §Planning P1): what each in-scope planning
model is made of, in its own words, built by code from the stored structure alone.
The counterpart of the repo map: one map per model, sent in the same Linker call.

Entries are ``<model> / <module>`` (resolves to the module's line items, in the
graph's order) and ``<model> / <module> / <line item>`` (resolves to its ref). Two
in-scope models with one name get `` (2)``, `` (3)`` in object order. Code picks
the richest tier that fits the model's share of the budget:

- ``full``: each module with what it applies to; each line item indented with its
  format, then its formula's first ``FORMULA_CHARS`` or its notes' first line;
- ``names``: each module's entry; each line item's name, indented;
- ``modules``: each module's entry and its line-item count.

Never a list item, a cell, notes past their first line, or an author: the graph this
reads holds no list items or cells, and a list item a formula names is masked
(``masked``). ``render``, ``resolve`` and the vocabulary are pure.
"""

import re
from collections.abc import Sequence
from typing import Literal

from core.codetext import terms
from core.db.rows import PlanGraph, PlanItemRow, PlanModelRow
from core.knowledge.system_map import SystemMap

PLAN_MAP_CHARS = 96_000
"""Every planning map of one Linker call (about 24K tokens), split evenly across the
models, with what one leaves passed on. On top of code's 96K, never inside it, so
connecting a model never shrinks a repo's map (open question 3). Raised from 64K on
20 Nov, measured on the local tenant (7 models, 3,158 line items): at 64K its
1,088-item model fell to ``modules``; at 96K every model reads at
``names`` or better (about 80K)."""
MAX_MAP_CHARS = 192_000
"""Code plus planning maps in one call (about 48K tokens, under one
cap): the planning budget is what code's maps leave under it, at most
``PLAN_MAP_CHARS``."""
FORMULA_CHARS = 80
NOTE_CHARS = 120
type Tier = Literal["full", "names", "modules"]
TIERS: tuple[Tier, ...] = ("full", "names", "modules")
type _Line = tuple[str, str | None]
"""A map line and the entry it shows, if any."""


def budget(code_chars: int) -> int:
    """The planning maps' characters beside code maps of ``code_chars``."""
    return max(0, min(PLAN_MAP_CHARS, MAX_MAP_CHARS - code_chars))


def labels(models: Sequence[PlanModelRow]) -> dict[str, str]:
    """object → the model's name, `` (2)``, `` (3)`` on a repeat, in object order."""
    seen: dict[str, int] = {}
    out: dict[str, str] = {}
    for m in sorted(models, key=lambda m: m.object):
        seen[m.name] = seen.get(m.name, 0) + 1
        out[m.object] = m.name if seen[m.name] == 1 else f"{m.name} ({seen[m.name]})"
    return out


def _modules(graph: PlanGraph, object_: str) -> dict[str, list[PlanItemRow]]:
    """A model's modules, each with its line items, both in the graph's order."""
    out: dict[str, list[PlanItemRow]] = {}
    for it in graph.items:
        if it.object == object_:
            out.setdefault(it.module, []).append(it)
    return out


def _one_line(text: str | None) -> str:
    return " ".join((text or "").split())


def _first_line(text: str | None) -> str:
    return next((ln.strip() for ln in (text or "").splitlines() if ln.strip()), "")


_ATOM = r"""'[^']*'|[^\s.,'"\[\]()+\-*/=<>:&^]+"""
_QUALIFIED = re.compile(rf"(?P<q>(?:{_ATOM})(?:[ \t]+(?:{_ATOM}))*)\.(?P<item>{_ATOM})")
"""``<qualifier>.<name>``: a qualifier's words before a dot, then one quoted name or
one word after it, as the planning plugin's formula reader scans them."""
BUILT_IN = frozenset({"Time", "Versions"})
"""Built-in dimensions: their items are periods and versions, never a tenant's."""


def _qualifier(match: re.Match[str], modules: frozenset[str]) -> str:
    """``match`` as it was when its qualifier is one of ``modules`` (a line item),
    a built-in dimension, or a number; else only the qualifier, which is a list
    (``SELECT: Employees.'A Person'`` → ``SELECT: Employees``)."""
    atoms = re.findall(_ATOM, match["q"])
    if atoms[-1].isdigit() and match["item"].isdigit():
        return match[0]  # a decimal
    names = (
        " ".join(" ".join(atoms[-k:]).strip("'").split())
        for k in range(1, len(atoms) + 1)
    )
    kept = modules | BUILT_IN
    return match[0] if any(n in kept for n in names) else match["q"]


def masked(formula: str, modules: frozenset[str]) -> str:
    """``formula`` with every list item it names dropped, its list kept: a list item
    can be a person's name. The map's text only; the stored formula is unchanged.

    Note: core holds no lists, so ``List.Property`` loses its property too; read
    the lists' property names into ``PlanGraph`` if the Linker misses them."""
    return _QUALIFIED.sub(lambda m: _qualifier(m, modules), formula)


def module_names(graph: PlanGraph, object_: str) -> frozenset[str]:
    """A model's module names as ``masked`` matches them."""
    return frozenset(" ".join(m.split()) for m in _modules(graph, object_))


def formula_text(it: PlanItemRow, modules: frozenset[str]) -> str | None:
    """What the map shows of a formula: one line, its list items masked, its first
    ``FORMULA_CHARS``; None with no formula."""
    return masked(_one_line(it.formula), modules)[:FORMULA_CHARS] or None


def note_text(it: PlanItemRow) -> str | None:
    """What the map shows of the notes: their first line's first ``NOTE_CHARS``."""
    return _first_line(it.notes)[:NOTE_CHARS] or None


def _detail(it: PlanItemRow, modules: frozenset[str]) -> str:
    """``full``'s line item: the name, its format, then its formula's start (its list
    items masked) or else its notes' first line."""
    line = f"{it.name} · {it.format}"
    if formula := formula_text(it, modules):
        return f"{line} = {formula}"
    if note := note_text(it):
        return f"{line} — {note}"
    return line


def _applies(items: Sequence[PlanItemRow]) -> str:
    dims = list(dict.fromkeys(d for it in items for d in it.applies_to))
    return f" ({', '.join(dims)})" if dims else ""


def _lines(
    label: str, modules: dict[str, list[PlanItemRow]], tier: Tier
) -> list[_Line]:
    out: list[_Line] = []
    names = frozenset(" ".join(m.split()) for m in modules)
    for module, items in modules.items():
        head = f"{label} / {module}"
        if tier == "modules":
            out.append((f"{head} ({len(items)} line items)", head))
            continue
        out.append((head + (_applies(items) if tier == "full" else ""), head))
        for it in items:
            shown = _detail(it, names) if tier == "full" else it.name
            out.append((f"  {shown}", f"{head} / {it.name}"))
    return out


def _size(lines: Sequence[_Line]) -> int:
    return max(0, sum(len(text) + 1 for text, _ in lines) - 1)


def _fit(lines: list[_Line], room: int) -> list[_Line]:
    """Whole lines from the top, within ``room`` characters."""
    out: list[_Line] = []
    used = -1  # no newline before the first line
    for line in lines:
        used += len(line[0]) + 1
        if used > room:
            break
        out.append(line)
    return out


def _allot(sizes: list[list[int]], total: int) -> list[tuple[int, int]]:
    """``(tier index, room)`` per model: the richest tier under an even share, then
    one more pass that spends what the shares left, poorest model first, then the
    cheapest step up. Index ``len(TIERS)`` is "not even ``modules`` fits": the lines
    that fit, with what's left split among those models."""
    share = total // max(len(sizes), 1)
    none = len(TIERS)
    pick = [next((i for i, s in enumerate(sz) if s <= share), none) for sz in sizes]
    used = [sz[p] if p < none else share for sz, p in zip(sizes, pick, strict=True)]
    pool = total - sum(used)
    while True:
        steps = [
            (-pick[m], sizes[m][pick[m] - 1] - used[m], m)
            for m in range(len(sizes))
            if pick[m] > 0 and sizes[m][pick[m] - 1] - used[m] <= pool
        ]
        if not steps:
            break
        _, extra, m = min(steps)
        pick[m] -= 1
        used[m] += extra
        pool -= extra
    short = [m for m in range(len(sizes)) if pick[m] == none]
    for m in short:
        used[m] += pool // len(short)
    return list(zip(pick, used, strict=True))


def render(graph: PlanGraph, total: int = PLAN_MAP_CHARS) -> list[SystemMap]:
    """One map per model of ``graph`` (the project's in-scope models, as last synced),
    in object order, each at the richest tier its part of ``total`` characters holds
    (pass ``budget(code_chars)``). A model that doesn't fit even ``modules`` gets the
    module lines that fit, from the top."""
    models = sorted(graph.models, key=lambda m: m.object)
    names = labels(models)
    held = [_modules(graph, m.object) for m in models]
    every = [
        [_lines(names[m.object], mods, t) for t in TIERS]
        for m, mods in zip(models, held, strict=True)
    ]
    plan = _allot([[_size(ls) for ls in tiers] for tiers in every], total)
    out: list[SystemMap] = []
    for m, tiers, (pick, room) in zip(models, every, plan, strict=True):
        lines = tiers[pick] if pick < len(TIERS) else _fit(tiers[-1], room)
        out.append(
            SystemMap(
                kind="planning",
                object=m.object,
                label=names[m.object],
                version=m.version,
                tier=TIERS[min(pick, len(TIERS) - 1)],
                text="\n".join(text for text, _ in lines),
                entries=frozenset(e for _, e in lines if e),
            )
        )
    return out


_SUFFIX = re.compile(r" \(")


def entry(found: SystemMap, ref: str) -> str | None:
    """The entry ``ref`` names, or None when ``found`` didn't send it. Exact, or a
    module line copied with its `` (…)`` suffix (applies to, or the count), or a line
    item whose module was copied with it (``Model / CALC Commission (Deals) / Comm
    Basis``: the 0.8.0 recording's misreading, 20 Nov)."""
    text = ref.strip()
    if text in found.entries:
        return text
    for cut in reversed([m.start() for m in _SUFFIX.finditer(text)]):
        if text.endswith(")") and text[:cut] in found.entries:
            return text[:cut]
        close = text.find(") / ", cut)
        if close > 0 and (item := text[:cut] + text[close + 1 :]) in found.entries:
            return item
    return None


def resolve(graph: PlanGraph, found: SystemMap, entries: Sequence[str]) -> list[str]:
    """Checked entries of ``found`` → its line items' refs, each once, in the order
    given: a module's in the graph's order, a line item's own (two line items of one
    module with one name: both).

    Raises:
        KeyError: An entry ``graph`` doesn't hold for the model: resolve against the
            graph the map was rendered from, with entries ``entry`` checked.
    """
    index: dict[str, list[str]] = {}
    for module, items in _modules(graph, found.object).items():
        head = f"{found.label} / {module}"
        index[head] = [it.ref for it in items]
        for it in items:
            index.setdefault(f"{head} / {it.name}", []).append(it.ref)
    return list(dict.fromkeys(ref for e in entries for ref in index[e]))


def vocabulary(graph: PlanGraph, object_: str) -> frozenset[str]:
    """A model's own words: its line items' module, name, notes and formula, split as
    the planning search splits them, so a kept term can match there."""
    fields = (
        f
        for it in graph.items
        if it.object == object_
        for f in (it.module, it.name, it.notes, it.formula)
    )
    return frozenset(w for f in fields for w in terms(f or ""))


def kept_terms(words: Sequence[str], vocab: frozenset[str]) -> tuple[list[str], int]:
    """The Linker's terms, split as the search splits them, that ``vocab`` holds, and
    how many were dropped. In memory, with no FTS table."""
    split = list(dict.fromkeys(w for t in words for w in terms(t)))
    kept = [w for w in split if w in vocab]
    return kept, len(split) - len(kept)
