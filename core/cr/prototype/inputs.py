"""What the simulate job hands PROTOLAB (ADR 0012 §3), read by code from the CR: the
request and card, the decisions in force (``rules.*`` ones as bound params), the open
questions with their options, exploration's chosen functions (the Explorer's
``unlikely`` ones left out) read from the code index, the planning line items
exploration chose (``link.plan``, read by ref; ADR 0016 §7 P4), and a connected
database's tables with the source that reads its rows (§3a)."""

import asyncio
import re
import uuid
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Literal

from pydantic import JsonValue

from core import llm
from core.agents.protolab.cells import number
from core.agents.protolab.inputs import DecisionIn, Inputs, Piece, QuestionIn, SystemIn
from core.agents.protolab.schemas import FromDecision, Param, Scalar, SystemRef
from core.agents.protolab.structure import Tried
from core.codetext import terms
from core.cr import explore_map, explore_read
from core.cr.bundle import CODE_KEY, Bundle, label
from core.cr.kept import Kept, from_bundle
from core.cr.options import GUESS_CHECK
from core.cr.prototype.inherited import Source
from core.cr.question_states import IN_FORCE, SETTLED
from core.cr.records import Connected, RecordSource
from core.cr.snapshot import (
    PlanChoice,
    link,
    mapped,
    notes,
    object_of,
    snapshot,
    systems,
    tried_of,
)
from core.db import session_scope
from core.db.cr_rows import QuestionRow, SlotRow
from core.db.repos import plan as plan_repo
from core.db.rows import ConnectionRow, PlanGraph
from core.integrations import table_read
from core.integrations.registry import Registry
from core.integrations.table_sync import StoredTable
from core.knowledge import impact, plan
from core.knowledge.impact import Impact
from inceptiq_sdk.tables import RowQuery, Rows

RULES = "rules."
MAX_PLAN_ITEMS = 40
"""Line items sent per simulation: the ranked 20, then what they touch that holds a
formula. Note: a measured cap after the first evals."""
type PlanBasis = Literal["link", "search"]


@dataclass(frozen=True)
class Read:
    inputs: Inputs
    read: list[str]
    """Every repo and model looked at, by name, for a "no logic" finding."""
    kept: tuple[Kept, ...] = ()
    """The CR's kept records (§4): fixed records for the frame, never regenerated."""
    sources: tuple[RecordSource, ...] = ()
    """The read sources, ranked (§3a): the connected database, when there is one."""
    inherited: tuple[Source, ...] = ()
    """The baselines whose signed scenarios run as regression cases (ADR 0015 §4),
    newest first: code adds them after the frame (``inherited.join``)."""
    tried: Tried | None = None
    """What exploration searched with and looked at, for a "no logic" finding."""
    plan_basis: PlanBasis | None = None
    """The planning line items: exploration's stored choice (``link``) or, with none,
    a fresh search (``search``); null with no planning model."""
    plan_dropped: int = 0
    """Stored refs the planning graph no longer holds."""


@dataclass(frozen=True)
class Planned:
    systems: list[SystemIn]
    read: list[str]
    basis: PlanBasis | None = None
    dropped: int = 0


def _options(q: QuestionRow) -> dict[str, str]:
    found: dict[str, str] = {}
    for o in q.options:
        if isinstance(o, Mapping):
            option: Mapping[str, JsonValue] = o
            if isinstance(oid := option.get("id"), str):
                found[oid] = str(option.get("text") or "")
    return found


def _typed(q: QuestionRow, value: str) -> Scalar:
    """A ``rules.*`` answer as its param's value: the chosen option's typed ``value``
    (the guess check stores one), else a number typed into a guess question's "other",
    else the text. A rate bound as ``"0.1"`` would fail check 7 or the code."""
    for o in q.options:
        if isinstance(o, Mapping) and o.get("text") == value and "value" in o:
            typed = o["value"]
            if typed is None or isinstance(typed, str | int | float | bool):
                return typed
    found = number(value) if q.detector == GUESS_CHECK else None
    if found is None:
        return value
    return int(found) if found == found.to_integral_value() else float(found)


def param_name(key: str) -> str:
    """A ``rules.*`` key as a param name: ``rules.credits.basis`` → ``credits_basis``."""
    name = re.sub(r"[^a-z0-9]+", "_", key.removeprefix(RULES).lower()).strip("_")
    return name if re.match(r"^[a-z]", name) else f"rule_{name}"


def decided(bundle: Bundle) -> tuple[list[DecisionIn], list[QuestionIn], list[Param]]:
    """The decisions in force, the open questions, and the bound params."""
    decisions: list[DecisionIn] = []
    questions: list[QuestionIn] = []
    bound: list[Param] = []
    for q in bundle.questions:
        if q.key.startswith(CODE_KEY):
            continue  # code facts, not behaviour (ADR 0007 §5)
        d = bundle.decisions.get(q.decision_id or "")
        if d is not None and d.status in IN_FORCE:
            decisions.append(DecisionIn(label(q), q.key, q.text, d.value, _options(q)))
            if q.key.startswith(RULES):
                source = FromDecision(decision=label(q))
                value = _typed(q, d.value)
                bound.append(Param(name=param_name(q.key), value=value, source=source))
        elif q.status not in SETTLED:
            questions.append(QuestionIn(label(q), q.text, _options(q)))
    return decisions, questions, bound


def _code_piece(s: explore_read.Slice) -> Piece:
    return Piece(ref=s.ref, path=s.path, start_line=s.start_line, lines=s.lines)


async def _code(bundle: Bundle) -> tuple[list[SystemIn], list[str]]:
    """Each explored repo's chosen functions, re-read by ref from its code index
    (Postgres keeps no source), less the ones the Explorer marked ``unlikely``. By ref,
    never by a fresh search: a search with the request's words loses every function
    the Linker found through the code's own (ADR 0016 §2). Read at the explored
    commit (ADR 0018 §4).

    Raises:
        index_store.IndexMissing: That commit's index is gone: explore again.
        BlobError: Storage failed.
    """
    row = snapshot(bundle.explorations)
    if row is None:
        return [], []
    skip = {ref for ref, n in notes(row).items() if n.changes == "unlikely"}
    ranks = {
        s.ref: s.rank
        for m in mapped(row)
        for s in m.impact.symbols
        if s.rank and s.ref not in skip
    }
    modelled = {f.object for m in mapped(row) for f in m.impact.data_models}
    out: list[SystemIn] = []
    read: list[str] = []
    for system in systems(row):
        read.append(system.object)
        if system.state != "done":
            continue
        db = await explore_map.text_db(bundle.cr.org_id, bundle.cr.project_id, system)
        refs = [r for r in ranks if object_of(r) == system.object]
        found = await impact.by_ref(db, refs, repo=system.object) if refs else []
        kept = [s.model_copy(update={"rank": ranks[s.ref]}) for s in found]
        held = Impact(
            commit=system.commit or "",
            files=[],
            symbols=kept,
            touches=[],
            data_models=[],
        )
        pieces, _ = explore_read.slices([(system, held)])
        if pieces:
            ref = SystemRef(
                id=f"code:{system.object}",
                label=system.object,
                kind="code",
                commit=system.commit or "",
            )
            pieced = tuple(_code_piece(p) for p in pieces)
            out.append(SystemIn(ref, pieced, data_model=system.object in modelled))
    return out, read


def _plan_piece(item: plan.PlanItem) -> Piece:
    return Piece(
        ref=item.ref,
        path=f"{item.module} / {item.name}",
        start_line=1,
        lines=(item.formula or "",),
        module=item.module,
        name=item.name,
        format=item.format,
        applies_to=tuple(item.applies_to),
        model=item.object,
    )


async def _search(
    graph: PlanGraph, project_id: uuid.UUID, query: str, *, embeddings: bool
) -> plan.PlanImpact:
    """``what_it_reads``' ranking, with no session held across the query's embedding
    (a model call). Note: its body, split around the embed; fold back if
    ``what_it_reads`` takes a vector."""
    near = None
    if embeddings and terms(query):
        (vector,) = await llm.embed([query])
        async with session_scope() as session:
            near = await plan_repo.nearest(
                session, project_id, vector, limit=plan.K_FUSE
            )
    return await asyncio.to_thread(plan.search, graph, query, near)


async def _planning(
    project_id: uuid.UUID, query: str, chosen: PlanChoice | None, *, embeddings: bool
) -> Planned:
    """Exploration's stored choice read by ref (``plan.by_ref``: no search and no
    embedding), as ``_code`` reads its functions; with none (an exploration before
    ADR 0016 §7, or planning connected after it), today's search, which ``read``
    logs as ``plan_basis: search``."""
    async with session_scope() as session:
        graph = await plan_repo.plan_graph(session, project_id)
    if not graph.models:
        return Planned([], [])
    if chosen is not None:
        found = plan.by_ref(graph, chosen.models, chosen.items)
    else:
        found = await _search(graph, project_id, query, embeddings=embeddings)
    items = [*found.items, *(t for t in found.touches if t.formula)][:MAX_PLAN_ITEMS]
    out: list[SystemIn] = []
    for model in found.models:
        pieces = tuple(_plan_piece(i) for i in items if i.object == model.object)
        if pieces:
            ref = SystemRef(
                id=f"plan:{model.object}",
                label=model.name,
                kind="planning",
                commit=model.version,
            )
            out.append(SystemIn(ref, pieces))
    basis: PlanBasis = "link" if chosen is not None else "search"
    return Planned(out, [m.name for m in found.models], basis, found.dropped)


def source_label(registry: Registry, row: ConnectionRow) -> str:
    """The label of "From <label>": the catalog's name and the database's
    (``Database · erp_demo``) or an uploaded file's; never the host (ADR 0013 seam 7)."""
    name = next(
        (m.name for m in registry.manifests() if m.id == row.plugin_id), row.plugin_id
    )
    database = row.config.get("database")
    if not isinstance(database, str) and row.details and row.details.file:
        database = row.details.file.name
    return f"{name} · {database}" if isinstance(database, str) and database else name


async def _database(
    project_id: uuid.UUID, query: str
) -> tuple[tuple[StoredTable, ...], tuple[RecordSource, ...]]:
    """The tables the frame may map and the source that reads them, when the project
    has a switched-on, healthy database with tables in scope; none otherwise."""
    async with session_scope() as session:
        tables = await table_read.table_list(session, project_id, text=query)
        if not tables:
            return (), ()
        registry = explore_map.registry()
        try:
            row = await table_read.connection(session, registry, project_id)
        except table_read.ReadRefused:
            return (), ()  # unhealthy: its page says so, and records are generated

    async def reader(built: RowQuery) -> Rows:
        async with session_scope() as session:
            return await table_read.read_rows(session, registry, project_id, built)

    source = Connected(
        name=f"connection:{row.id}",
        label=source_label(registry, row),
        tables={t.ref: t for t in tables},
        reader=reader,
    )
    return tuple(tables), (source,)


async def read(bundle: Bundle, slots: Sequence[SlotRow], *, embeddings: bool) -> Read:
    """Everything PROTOLAB reads for ``bundle``'s CR. No session is held: the planning
    read opens its own around the query's embedding, and a database read its own per
    scenario."""
    query = " ".join([bundle.cr.text, *(s.value for s in slots if s.value)])
    card = explore_map.explorer_card(bundle, slots)
    decisions, questions, bound = decided(bundle)
    code, code_read = await _code(bundle)
    stored = link(snapshot(bundle.explorations))
    planned = await _planning(
        bundle.cr.project_id,
        query,
        stored.plan if stored else None,
        embeddings=embeddings,
    )
    tables, sources = await _database(bundle.cr.project_id, query)
    kept = tuple(from_bundle(bundle))
    inputs = Inputs(
        request=bundle.cr.text,
        card=card.text,
        decisions=tuple(decisions),
        questions=tuple(questions),
        bound=tuple(bound),
        systems=(*code, *planned.systems),
        kept=tuple(k.record() for k in kept),
        tables=tables,
    )
    tried = Tried(**tried_of(stored).model_dump()) if stored else None
    return Read(
        inputs,
        [*code_read, *planned.read],
        kept,
        sources,
        tried=tried,
        plan_basis=planned.basis,
        plan_dropped=planned.dropped,
    )
