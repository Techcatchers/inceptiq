"""The change flow and its dry run (ADR 0012 §3c, G9), derived by code on read from an
``ok`` simulation's picked runs (``pick.picked``), each system's own: never a model's.
Pure: it reads row types only, never the loop, the contract, the views or a repository
(an import contract), so the Contract page's flow is the one its pinned simulation
gives.

- **Nodes:** the request; the record's fields, the params and the proposed objects a
  trace reaches; the cited functions and line items the traces name; every output.
  Each sits on its first feeder's row when that's free. A node today's logic never
  reaches is ``new``, never ``changed``.
- **Edges:** each trace step's ``uses``, the proposed foreign keys and dimensions, and
  the request to its data and to each system's first nodes. ``new`` when no as-is
  trace has it.
- **The dry run:** per scenario, each system's as-is and to-be trace merged in order,
  then the outputs. Values are the sandbox's, formatted by code: money from integer
  ``<ISO> cents``, exactly, never through a float.

``problems`` is ``flow_valid`` (§10): every trace node is in the graph, and every node
is reachable from the request.
"""

import re
from collections import deque
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import PurePosixPath

from pydantic import JsonValue, TypeAdapter, ValidationError

from core.agents.protolab.schemas import RunCell, Scalar, TraceStep
from core.agents.protolab.structure import ProposedColumn
from core.cr.conformance import Pinned
from core.cr.sim_schemas import Flow, FlowEdge, FlowNode, FlowScenario, FlowStep

REQUEST = "request"
NOT_COMPUTED = "Not computed"
_TRACE = TypeAdapter(list[TraceStep])
_MONEY = re.compile(r"^([A-Z]{3}) cents$")
_SYMBOLS = {"USD": "$", "EUR": "€", "GBP": "£", "INR": "₹", "XXX": ""}
"""A symbol where the web shows one; ``XXX`` (no currency stated) shows none."""
NO_CURRENCY = "XXX"
_SHAPES = {
    "int": "Whole number",
    "decimal": "Decimal",
    "str": "Text",
    "date": "Date",
    "bool": "Yes or no",
    "enum": "One of a list",
}


@dataclass(frozen=True)
class _Spec:
    kind: str
    column: int
    system_id: str | None
    system: str
    object: str | None
    shape: str | None = None
    unit: str | None = None
    new: bool = False


@dataclass
class _Graph:
    seen: list[str] = field(default_factory=list[str])
    labels: dict[bool, dict[str, str]] = field(
        default_factory=lambda: {True: {}, False: {}}
    )
    """Each node's first trace label, as-is (True) and to-be (False)."""
    edges: dict[tuple[str, str], bool] = field(
        default_factory=dict[tuple[str, str], bool]
    )
    """Each edge, and whether an as-is trace has it."""

    def see(self, node: str) -> None:
        if node not in self.seen:
            self.seen.append(node)

    def link(self, source: str, target: str, *, today: bool) -> None:
        self.edges[source, target] = self.edges.get((source, target), False) or today


def steps_of(trace: JsonValue) -> list[TraceStep]:
    """A stored trace as steps; none when it isn't one (an old or refused run)."""
    try:
        return _TRACE.validate_python(trace)
    except ValidationError:
        return []


def money(cents: int, currency: str) -> str:
    """``-21400`` USD cents as ``-$214.00``, as the web shows money: a symbol for
    USD, EUR, GBP and INR, none for ``XXX`` (no currency stated: ``-214.00``), else the
    code (``CHF 1,234.56``). Integer arithmetic only."""
    whole, part = divmod(abs(cents), 100)
    mark = _SYMBOLS.get(currency, f"{currency} ")
    return f"{'-' if cents < 0 else ''}{mark}{whole:,}.{part:02d}"


def shown(value: Scalar, unit: str | None) -> str:
    """A value as the outputs show it: money from integer cents, yes or no, text."""
    found = _MONEY.match(unit or "")
    if found and type(value) is int:
        return money(value, found.group(1))
    if isinstance(value, bool):
        return "Yes" if value else "No"
    return "Empty" if value is None else str(value)


def _shape(kind: str, unit: str | None, currency: str | None = None) -> str:
    """``Money (USD)`` for integer cents (``Money (currency not stated)`` for
    ``XXX``), else the type and any unit."""
    if found := _MONEY.match(unit or ""):
        code = found.group(1)
        if currency is not None:
            return "Money (each record's currency)"
        return f"Money ({'currency not stated' if code == NO_CURRENCY else code})"
    return _SHAPES.get(kind, kind) + (f", {unit}" if unit else "")


def _proposed(p: Pinned) -> dict[str, _Spec]:
    proposed = p.frame.proposed
    readers = {o: c.system for c in p.matrix.cells for o in c.waits_for}
    named = {f.proposed: f for f in p.frame.record_schema.fields if f.proposed}
    out: dict[str, _Spec] = {}
    for pid, obj in (proposed.fields() if proposed else {}).items():
        unit = named[pid].unit if pid in named else None
        if isinstance(obj, ProposedColumn):
            where, shape, column = f"New column of {obj.table}", obj.type, 1
        else:
            by = f", by {', '.join(obj.dimensions)}" if obj.dimensions else ""
            where, shape, column = f"New line item in {obj.module}", obj.format + by, 3
        sid = readers.get(pid)
        out[pid] = _Spec("data", column, sid, where, obj.name, shape, unit, new=True)
    return out


def catalog(p: Pinned) -> dict[str, _Spec]:
    """Everything a node may be: what was sent, declared or proposed."""
    f = p.frame
    out = {
        x.name: _Spec(
            "data", 1, None, "Record field", x.name, _shape(x.type, x.unit), x.unit
        )
        for x in f.record_schema.fields
        if not x.proposed
    }
    out |= {x.name: _Spec("data", 1, None, "Parameter", x.name) for x in f.params}
    out |= _proposed(p)
    for s in p.matrix.systems:
        for src in s.sources:
            if s.kind == "planning":
                module, _, name = src.path.partition(" / ")
                spec = _Spec("logic", 3, s.id, f"{s.label} · {module}", name or None)
            else:
                where = f"{s.label} · {PurePosixPath(src.path).name}"
                spec = _Spec("logic", 2, s.id, where, src.ref.rsplit("#", 1)[-1])
            out[src.ref] = spec
    for o in f.outputs:
        out[o.name] = _Spec(
            "output",
            4,
            None,
            "What changes",
            o.name,
            _shape(o.type, o.unit, o.currency),
            o.unit,
        )
    return out


def aliases(p: Pinned) -> dict[str, str]:
    """A proposed field's name → its proposed object: a trace may name either."""
    return {f.name: f.proposed for f in p.frame.record_schema.fields if f.proposed}


def picked_cells(p: Pinned) -> list[RunCell]:
    """Each system's picked run's cells that ran, scenario by scenario, system by
    system: one program per system, never a mixed cell (§12.7)."""
    order = {s.id: i for i, s in enumerate(p.matrix.systems)}
    scenarios = {s.id: i for i, s in enumerate(p.frame.scenarios)}
    mine = [
        c
        for system in p.picks
        if (run := p.run_of(system)) is not None
        for c in run.cells
        if c.system == system and not c.refused and c.scenario in scenarios
    ]
    return sorted(mine, key=lambda c: (scenarios[c.scenario], order.get(c.system, 0)))


def trace_nodes(p: Pinned) -> set[str]:
    """Every node the picked runs' traces name, proposed fields as their object."""
    alias = aliases(p)
    return {
        alias.get(s.node, s.node)
        for c in picked_cells(p)
        for t in (c.as_is.trace, c.to_be.trace)
        for s in steps_of(t)
    }


def _walk(p: Pinned, known: Mapping[str, _Spec]) -> _Graph:
    alias = aliases(p)
    g = _Graph()
    for c in picked_cells(p):
        for today, trace in ((True, c.as_is.trace), (False, c.to_be.trace)):
            steps = steps_of(trace)
            at = {s.step: alias.get(s.node, s.node) for s in steps}
            for s in steps:
                node = at[s.step]
                g.see(node)
                g.labels[today].setdefault(node, s.label)
                for use in s.uses:
                    src = at.get(use) if isinstance(use, int) else alias.get(use, use)
                    if src is not None and src != node and src in known:
                        g.see(src)
                        g.link(src, node, today=today)
    return g


def _merge(today: Sequence[str], after: Sequence[str]) -> list[str]:
    """Both traces' nodes in one order: the to-be's, with the as-is's own nodes placed
    where the as-is reaches them."""
    a, b = list(dict.fromkeys(today)), list(dict.fromkeys(after))
    out: list[str] = []
    i = 0
    for node in b:
        if node in a[i:]:
            j = a.index(node, i)
            out += [x for x in a[i:j] if x not in out and x not in b]
            i = j + 1
        if node not in out:
            out.append(node)
    return out + [x for x in a[i:] if x not in out]


def _values(trace: JsonValue, alias: Mapping[str, str]) -> dict[str, Scalar]:
    return {alias.get(s.node, s.node): s.value for s in steps_of(trace)}


def _step(
    node: str,
    today: Mapping[str, Scalar],
    after: Mapping[str, Scalar],
    unit: str | None,
) -> FlowStep:
    return FlowStep(
        node=node,
        today=shown(today[node], unit) if node in today else NOT_COMPUTED,
        after=shown(after[node], unit) if node in after else NOT_COMPUTED,
    )


def _dry_run(
    p: Pinned, known: Mapping[str, _Spec], nodes: set[str]
) -> list[FlowScenario]:
    alias = aliases(p)
    outputs = [o.name for o in p.frame.outputs]
    targets = [
        s.id for s in p.matrix.systems if (lg := p.logic(s.id)) and lg.change.needed
    ]
    out: list[FlowScenario] = []
    for scenario in p.frame.scenarios:
        mine = [c for c in picked_cells(p) if c.scenario == scenario.id]
        if not mine:
            continue
        steps: list[FlowStep] = []
        for c in mine:
            today, after = _values(c.as_is.trace, alias), _values(c.to_be.trace, alias)
            order = _merge(list(today), list(after))
            steps += [
                _step(n, today, after, known[n].unit)
                for n in order
                if n in nodes and n not in outputs
            ]
        main = next((c for c in mine if c.system in targets), mine[0])
        ends = (main.as_is.outputs or {}, main.to_be.outputs or {})
        steps += [_step(o, ends[0], ends[1], known[o].unit) for o in outputs]
        out.append(FlowScenario(scenario=scenario.id, steps=steps))
    return out


def _ends(p: Pinned, outputs: set[str]) -> dict[str, bool]:
    """Each trace's last step that isn't an output (the line item or step that computes
    it), and whether an as-is trace ends there."""
    alias = aliases(p)
    ends: dict[str, bool] = {}
    for c in picked_cells(p):
        for today, trace in ((True, c.as_is.trace), (False, c.to_be.trace)):
            last = [n for s in steps_of(trace) if (n := alias.get(s.node, s.node))]
            last = [n for n in last if n not in outputs]
            if last:
                ends[last[-1]] = ends.get(last[-1], False) or today
    return ends


def _feed_outputs(p: Pinned, g: _Graph, ids: Sequence[str]) -> None:
    """An output no trace step links to (a planning trace that ends on its line item)
    is fed from each trace's last step in the graph, which computes it. One no trace
    reaches stays unreachable, for ``problems`` to say so."""
    outputs = {o.name for o in p.frame.outputs}
    entered = {t for _, t in g.edges}
    present = set(ids)
    ends = {n: t for n, t in _ends(p, outputs).items() if n in present}
    for o in outputs - entered:
        for n, today in ends.items():
            g.link(n, o, today=today)


def _extra_edges(p: Pinned, g: _Graph, nodes: Iterable[str]) -> None:
    """The proposed foreign keys and dimensions, between nodes in the graph."""
    proposed = p.frame.proposed.fields() if p.frame.proposed else {}
    present = set(nodes)
    for pid, obj in proposed.items():
        if pid not in present:
            continue
        if isinstance(obj, ProposedColumn):
            sources = (
                [f"{obj.references.table}.{obj.references.column}"]
                if obj.references
                else []
            )
        else:
            sources = list(obj.dimensions)
        for src in sources:
            if src in present and src != pid:
                g.link(src, pid, today=False)


def _rows(
    known: Mapping[str, _Spec], ids: Sequence[str], g: _Graph, d: Sequence[FlowScenario]
) -> dict[str, int]:
    """Each node's row: its first feeder's in dry-run order if free in its column, else
    the next free one below; the request's is 1. Columns place left to right."""
    order = dict.fromkeys([*(s.node for x in d for s in x.steps), *ids])
    rank = {REQUEST: -1} | {n: i for i, n in enumerate(order)}
    row, taken = {REQUEST: 1}, {(1, 1)}
    for n in sorted(ids, key=lambda n: (known[n].column, rank[n])):
        fed = [s for s, t in g.edges if t == n and s in row]
        at, col = row[min(fed, key=rank.__getitem__)] if fed else 1, known[n].column
        while (col, at) in taken:
            at += 1
        taken.add((col, at))
        row[n] = at
    return row


def derive(p: Pinned) -> Flow:
    """The flow of ``p``'s picked runs, each system's own."""
    known = catalog(p)
    g = _walk(p, known)
    ids = [n for n in g.seen if n in known and known[n].kind != "output"]
    ids += [o.name for o in p.frame.outputs]
    _extra_edges(p, g, ids)
    _feed_outputs(p, g, ids)
    steps = _dry_run(p, known, set(ids))  # reads the traces, never the edges
    moved = {s.node for d in steps for s in d.steps if s.today != s.after}
    ran = [(s.node, s.today) for d in steps for s in d.steps]
    absent = {n for n, _ in ran} - {n for n, t in ran if t != NOT_COMPUTED}
    entered = {t for _, t in g.edges}
    for n in ids:
        spec = known[n]
        if spec.column == 1 or (spec.system_id and n not in entered):
            # a node today never computes is fed by a new path, never a dashed one
            g.link(REQUEST, n, today=not (spec.new or n in absent))
    targets = {
        s.id for s in p.matrix.systems if (lg := p.logic(s.id)) and lg.change.needed
    }
    rows = _rows(known, ids, g, steps)
    known = {**known, REQUEST: _Spec("request", 1, None, "The change request", None)}
    g.labels[False][REQUEST] = "The request"
    nodes: list[FlowNode] = []
    for n in [REQUEST, *ids]:
        spec = known[n]
        changed = n in moved or (spec.kind == "logic" and spec.system_id in targets)
        change = "new" if spec.new or n in absent else ("changed" if changed else None)
        nodes.append(
            FlowNode(
                id=n,
                label=g.labels[False].get(n)
                or g.labels[True].get(n)
                or (spec.object or n).replace("_", " ").capitalize(),
                kind=spec.kind,  # pyright: ignore[reportArgumentType] - one of NodeKind
                system_id=spec.system_id,
                system=spec.system,
                object=spec.object,
                shape=spec.shape,
                column=spec.column,
                row=rows[n],
                change=change,
            )
        )
    present = {REQUEST, *ids}
    edges = [  # an edge to a trace node the graph can't place is dropped
        FlowEdge.model_validate({"from": s, "to": t, "new": not today})
        for (s, t), today in g.edges.items()
        if s in present and t in present
    ]
    return Flow(nodes=nodes, edges=edges, steps=steps)


def problems(flow: Flow, p: Pinned) -> list[str]:
    """``flow_valid``: empty when every trace node is in the graph and every node is
    reachable from the request."""
    ids = {n.id for n in flow.nodes}
    found = [f"trace node {n} isn't in the flow" for n in sorted(trace_nodes(p) - ids)]
    after: dict[str, list[str]] = {}
    for e in flow.edges:
        after.setdefault(e.source, []).append(e.target)
    reached, queue = {REQUEST}, deque([REQUEST])
    while queue:
        for n in after.get(queue.popleft(), []):
            if n not in reached:
                reached.add(n)
                queue.append(n)
    return found + [
        f"{n} isn't reachable from the request" for n in sorted(ids - reached)
    ]
