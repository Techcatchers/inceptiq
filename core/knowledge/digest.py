"""The project's graph, digested for LOGIQ's Suggester (ADR 0009 §2): pure, built by
code, at most ``MAX_CHARS`` characters. Each entry is one JSON line with a short handle
(``n1``…) the model cites; code keeps handle → node, so a cite is checked, never
trusted.

Sections are filled in order (planning models, modules, line items, files, functions),
each ranked and capped, and an entry that would pass ``MAX_CHARS`` is left out whole.
The highest-risk entries are tagged in words (``widely used``, ``often changed``), never
with their counts, so there is no figure to quote. Never sent: cell values, list
items, notes, function bodies, authors, owners, emails, commit messages.

Names, formulas and signatures are someone's free text: the Suggester gets them
delimited as data.
"""

import json
import math
import re
from collections import defaultdict
from collections.abc import Iterator
from dataclasses import dataclass

from core.db.rows import CodeFileRow, PlanGraph
from core.knowledge.plan import downstream, readers

MAX_CHARS = 24_000
"""About 6,000 tokens."""
MAX_MODELS, MAX_MODULES, MAX_ITEMS, MAX_FILES, MAX_FUNCTIONS = 8, 30, 60, 20, 20
EXCERPT = 160
"""A formula's or a signature's characters sent."""
MIN_ENTRIES = 5
"""Fewer citable entries than this: no model call, Home keeps its static examples."""
TOP_SHARE = 5
"""The top fifth of a section is tagged."""
WIDELY_USED, OFTEN_CHANGED = "widely used", "often changed"


@dataclass(frozen=True)
class Entry:
    """One digest entry: ``ref`` is its node; ``label`` and ``parent`` are what Home
    shows ("IQ Comp Plan · Comm Basis"); ``quotable`` is the text a suggestion citing
    it may take a number from (its name, a line item's module and formula excerpt, a
    function's signature), besides ``parent``."""

    handle: str
    ref: str
    kind: str
    label: str
    parent: str | None
    quotable: str


@dataclass(frozen=True)
class Digest:
    text: str
    entries: dict[str, Entry]
    """By handle."""


@dataclass(frozen=True)
class _Candidate:
    ref: str
    kind: str
    label: str
    parent: str | None
    quotable: str
    fields: dict[str, object]


def _excerpt(text: str | None) -> str | None:
    return re.sub(r"\s+", " ", text).strip()[:EXCERPT] if text else None


def _top(count: int) -> int:
    return math.ceil(count / TOP_SHARE)


def _usage(graph: PlanGraph) -> dict[int, tuple[int, int]]:
    """node_id → (downstream, referenced_by): its transitive readers (depth ≤
    ``DOWNSTREAM_DEPTH``) and its direct ones, from the graph's ``reads`` edges.

    Note: one walk per line item, O(items x edges); fine to about 20,000."""
    read_by = readers(graph)
    return {
        item.node_id: (
            len(downstream(read_by, {item.node_id})),
            len(read_by[item.node_id]),
        )
        for item in graph.items
    }


def _plan(plan: PlanGraph) -> Iterator[_Candidate]:
    names = {m.object: m.name for m in plan.models}
    for model in sorted(plan.models, key=lambda m: (m.name, m.object))[:MAX_MODELS]:
        fields: dict[str, object] = {"kind": "planning model", "name": model.name}
        yield _Candidate(model.object, "model", model.name, None, model.name, fields)
    usage = _usage(plan)
    weight: dict[tuple[str, str], int] = defaultdict(int)
    for item in plan.items:
        weight[item.object, item.module] += usage[item.node_id][1]
    modules = sorted(plan.modules, key=lambda m: (-weight[m.object, m.name], m.ref))
    for mod in modules[:MAX_MODULES]:
        model = names.get(mod.object)
        fields = {"kind": "module", "name": mod.name, "model": model}
        yield _Candidate(mod.ref, "module", mod.name, model, mod.name, fields)
    items = sorted(
        plan.items, key=lambda i: (-usage[i.node_id][0], -usage[i.node_id][1], i.ref)
    )[:MAX_ITEMS]
    for rank, item in enumerate(items):
        formula = _excerpt(item.formula)
        model = names.get(item.object)
        fields = {
            "kind": "line item",
            "name": item.name,
            "module": item.module,
            "model": model,
            "format": item.format,
            "formula": formula,
        }
        if rank < _top(len(items)) and any(usage[item.node_id]):
            fields["tags"] = [WIDELY_USED]
        quotable = f"{item.name}\n{item.module}\n{formula or ''}"
        yield _Candidate(item.ref, "line_item", item.name, model, quotable, fields)


def _code(files: list[CodeFileRow]) -> Iterator[_Candidate]:
    chosen = sorted(
        files,
        key=lambda f: (-(f.churn_365d or 0), -(f.fix_commits_365d or 0), f.ref),
    )[:MAX_FILES]
    for rank, f in enumerate(chosen):
        fields: dict[str, object] = {"kind": "file", "repo": f.object, "path": f.path}
        if rank < _top(len(chosen)) and (f.churn_365d or 0) > 0:
            fields["tags"] = [OFTEN_CHANGED]
        yield _Candidate(f.ref, "file", f.path, f.object, f.path, fields)
    homes = {s.ref: f for f in chosen for s in f.symbols}
    symbols = sorted(
        (s for f in chosen for s in f.symbols),
        key=lambda s: (-(s.call_sites or 0), s.ref),
    )[:MAX_FUNCTIONS]
    for s in symbols:
        name = s.ref.rpartition("#")[2]
        signature = _excerpt(s.signature)
        path = homes[s.ref].path
        fields = {"kind": "function", "path": path, "name": name}
        if signature:
            fields["signature"] = signature
        quotable = f"{name}\n{signature or ''}"
        yield _Candidate(s.ref, "function", name, path, quotable, fields)


def build(plan: PlanGraph, files: list[CodeFileRow]) -> Digest | None:
    """The digest of one project's planning graph and code files, or ``None`` when it
    has fewer than ``MIN_ENTRIES`` entries. The same graph always gives the same
    digest."""
    lines: list[str] = []
    entries: dict[str, Entry] = {}
    size = 0
    for c in [*_plan(plan), *_code(files)]:
        handle = f"n{len(entries) + 1}"
        shown = {k: v for k, v in c.fields.items() if v is not None}
        line = json.dumps({"h": handle, **shown}, ensure_ascii=False)
        if size + len(line) + 1 > MAX_CHARS:
            continue  # cut whole: a later, shorter entry may still fit
        size += len(line) + 1
        lines.append(line)
        entries[handle] = Entry(handle, c.ref, c.kind, c.label, c.parent, c.quotable)
    if len(entries) < MIN_ENTRIES:
        return None
    return Digest(text="\n".join(lines), entries=entries)
