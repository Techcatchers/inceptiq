"""Impact's planning side (ADR 0016 §7 P4, as amended 25 Nov: planning shows on Impact
the way code does). The snapshot's stored choice (``link.plan``) is read back by ref
(``plan.by_ref``, as PROTOLAB and the Explorer read it), so Impact, Simulate and the
premise check agree on the line items. Every figure is code's count over the graph;
no model states one. A line item shows only what the model map sends: never a list
item or a cell.

:func:`read` is the route's one read; the rest is pure."""

import uuid
from collections import defaultdict
from collections.abc import Mapping, Sequence
from dataclasses import dataclass

from core.agents.logiq.schemas import FunctionNote
from core.cr.bundle import Bundle
from core.cr.impact_areas import rolled_up
from core.cr.impact_plan_schemas import (
    UNMEASURED,
    PlanAreaOut,
    PlanItemOut,
    PlanNoteOut,
    PlanSizeOut,
    PlanState,
    PlanSystemOut,
    PlanTouchOut,
    PlanWhyOut,
)
from core.cr.snapshot import (
    Link,
    LinkedSystem,
    current,
    link,
    notes,
    planned,
    ruled_out,
    snapshot,
)
from core.db import Session
from core.db.cr_rows import ExplorationRow
from core.db.repos import connections
from core.db.repos import plan as plan_repo
from core.db.rows import PlanGraph, PlanItemRow, PlanModelRow
from core.integrations import service
from core.integrations.registry import Registry
from core.knowledge import model_map, plan
from core.knowledge.impact import WhyKind
from core.knowledge.system_map import SystemKind

KINDS: tuple[SystemKind, ...] = ("code", "planning")


@dataclass(frozen=True)
class Planning:
    """What the view reads beside the bundle: the kinds of system the project's
    connections hold, and, when the shown row chose line items, the chosen models'
    graph now and each one's connection and plugin."""

    connected: list[SystemKind]
    graph: PlanGraph | None = None
    sources: Mapping[str, tuple[uuid.UUID, str]] | None = None


def shown(explorations: Sequence[ExplorationRow]) -> tuple[ExplorationRow | None, bool]:
    """The row whose planning Impact shows, and whether it is the last run's while
    Explore again runs (``rereading``): the running row once it stored its choice,
    the snapshot's until then (as ``files`` keeps the snapshot's), else
    ``snapshot.current``."""
    now = current(explorations)
    if planned(now) or now is None or now.ended_at is not None:
        return now, False
    snap = snapshot(explorations)
    return (snap, True) if planned(snap) else (now, False)


async def read(session: Session, bundle: Bundle, registry: Registry) -> Planning:
    """The project's connected kinds, and the chosen models' graph when the shown
    row chose a line item. Note: those models whole per poll; cache by version
    if a model outgrows a 2-s poll."""
    project = bundle.cr.project_id
    held = await connections.list_connections(session, project)
    found = {service.category(registry, c.plugin_id) for c in held}
    connected: list[SystemKind] = [k for k in KINDS if k in found]
    chosen = planned(shown(bundle.explorations)[0])
    if chosen is None:
        return Planning(connected)
    sources = await plan_repo.model_sources(session, project, chosen.models)
    graph = await plan_repo.plan_graph(session, project, objects=chosen.models)
    return Planning(connected, graph, sources)


def area_items(out: Sequence[PlanSystemOut]) -> dict[int, list[str]]:
    """Each area's line items among ``out``'s, in their order."""
    found: dict[int, list[str]] = defaultdict(list)
    for model in out:
        for item in model.items:
            for n in item.areas:
                found[n].append(item.ref)
    return dict(found)


def _areas_of(stored: Link) -> dict[str, list[int]]:
    """ref → the ``n`` of each planning area whose entries resolved to it."""
    found: dict[str, list[int]] = defaultdict(list)
    for system in stored.systems:
        if system.kind != "planning":
            continue
        for area in system.areas:
            for ref in area.resolved:
                if area.n not in found[ref]:
                    found[ref].append(area.n)
    return found


@dataclass(frozen=True)
class _On:
    """What each line item is looked up in, built once per response."""

    reads: dict[int, set[int]]
    read_by: dict[int, set[int]]
    module: dict[int, str]
    areas: dict[str, list[int]]
    read: dict[str, FunctionNote]
    out: frozenset[str]

    @classmethod
    def of(cls, graph: PlanGraph, stored: Link, row: ExplorationRow) -> _On:
        reads: dict[int, set[int]] = defaultdict(set)
        for src, dst in graph.reads:
            reads[src].add(dst)
        module = {it.node_id: it.module for it in graph.items}
        return cls(
            reads,
            plan.readers(graph),
            module,
            _areas_of(stored),
            notes(row),
            ruled_out(row),
        )


def _item(row: PlanItemRow, rank: int, on: _On, modules: frozenset[str]) -> PlanItemOut:
    below = plan.downstream(on.read_by, {row.node_id})
    formula = model_map.formula_text(row, modules)
    note = on.read.get(row.ref)
    return PlanItemOut(
        ref=row.ref,
        module=row.module,
        name=row.name,
        format=row.format,
        formula=formula,
        notes=None if formula else model_map.note_text(row),
        rank=rank,
        areas=on.areas.get(row.ref, []),
        in_impact_set=row.ref not in on.out,
        note=PlanNoteOut(changes=note.changes, why=note.why) if note else None,
        reads=len(on.reads.get(row.node_id, ())),
        read_by=len(on.read_by.get(row.node_id, ())),
        downstream=len(below),
        downstream_modules=len({on.module[n] for n in below if n in on.module}),
    )


def _size(items: Sequence[PlanItemRow], on: _On) -> PlanSizeOut:
    """Over ``items`` (the model's impact set): the readers outside it, direct and
    transitive."""
    held = {i.node_id for i in items}
    direct = {r for n in held for r in on.read_by.get(n, ())} - held
    return PlanSizeOut(
        line_items=len(items),
        line_items_unread=sum(i.ref not in on.read for i in items),
        modules=len({i.module for i in items}),
        readers=len(direct),
        reader_modules=sorted({on.module[r] for r in direct if r in on.module}),
        downstream=len(plan.downstream(on.read_by, held)),
    )


def _touch(t: plan.PlanItem) -> PlanTouchOut:
    why = [
        PlanWhyOut(kind="reads" if w.kind == WhyKind.READS else "read_by", via=w.via)
        for w in t.why
        if w.kind in (WhyKind.READS, WhyKind.READ_BY) and w.via is not None
    ]
    return PlanTouchOut(ref=t.ref, module=t.module, name=t.name, why=why)


def _state(version: str | None, latest: str | None, items: int) -> PlanState:
    """Removed with no line item left; an unpinned version reads ``done`` (nothing
    to compare it with, so Explore again isn't offered on a guess)."""
    if latest is None or not items:
        return "removed"
    return "stale" if version is not None and version != latest else "done"


def _areas(
    system: LinkedSystem | None, mine: Sequence[PlanItemOut], on: _On
) -> list[PlanAreaOut]:
    """Each area named in the model, its state over this model's line items alone."""
    named = sorted({a.n for a in system.areas}) if system else []
    return [
        PlanAreaOut(
            n=n, state=rolled_up([i.ref for i in mine if n in i.areas], on.read)
        )
        for n in named
    ]


@dataclass(frozen=True)
class _Read:
    """One response's reading: the row's choice read by ref, and its lookups."""

    row: ExplorationRow
    stored: Link
    graph: PlanGraph
    found: plan.PlanImpact
    on: _On
    sources: Mapping[str, tuple[uuid.UUID, str]]
    rereading: bool


def _model(obj: str, model: PlanModelRow | None, r: _Read) -> PlanSystemOut:
    rows = {it.ref: it for it in r.graph.items if it.object == obj}
    mine = [rows[i.ref] for i in r.found.items if i.ref in rows]
    items = [
        _item(i, k, r.on, model_map.module_names(r.graph, obj))
        for k, i in enumerate(mine, 1)
    ]
    version = r.stored.commits.get(obj)
    state = _state(version, model.version if model else None, len(mine))
    system = next((s for s in r.stored.systems if s.object == obj), None)
    source = r.sources.get(obj) if state != "removed" else None
    in_set = [i for i in mine if i.ref not in r.on.out]
    return PlanSystemOut(
        connection_id=source[0] if source else None,
        system=source[1] if source else None,
        object=obj,
        label=(system.label if system else None) or (model.name if model else obj),
        version=version,
        latest_version=model.version if model and state != "removed" else None,
        state=state,
        rereading=r.rereading,
        areas=_areas(system, items, r.on),
        items=items,
        touches=[_touch(t) for t in r.found.touches if t.object == obj],
        size=None if r.row.notes is None else _size(in_set, r.on),
        unmeasured=list(UNMEASURED),
    )


def planning_out(
    row: ExplorationRow | None, held: Planning | None, *, rereading: bool = False
) -> list[PlanSystemOut]:
    """Each model of the row's stored choice, in its order; empty with no choice (a
    row before ``link.plan`` keeps today's response) or no graph read."""
    chosen, stored = planned(row), link(row)
    if row is None or chosen is None or stored is None:
        return []
    if held is None or held.graph is None:
        return []
    graph = held.graph
    found = plan.by_ref(graph, chosen.models, chosen.items)
    r = _Read(
        row,
        stored,
        graph,
        found,
        _On.of(graph, stored, row),
        held.sources or {},
        rereading,
    )
    now = {m.object: m for m in graph.models}
    return [_model(obj, now.get(obj), r) for obj in chosen.models]


def drifted(plans: Sequence[PlanSystemOut]) -> bool:
    """A model synced since, or gone: Explore again re-ranks it."""
    return any(p.state in ("stale", "removed") for p in plans)
