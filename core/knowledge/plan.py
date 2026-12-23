"""What a change reads in the project's planning models (ADR 0006 §6). Code computes
every rank; the model only reads the result.

1. **Find, by text:** every stored line item (rows exist for the models that were in
   scope when last synced) goes into an in-memory SQLite FTS5 table (``module``,
   ``name``, ``notes``, ``formula``, weighted 4, 4, 1, 2), split by
   :func:`core.codetext.terms` like the code search, ranked by ``bm25()``, ties by ref.
   The top ``K_ITEMS`` are kept.
1b. **Find, by meaning** (``embeddings=True``, from ``IQ_PLAN_EMBEDDINGS``): the query
   is embedded once and its cosine top ``K_FUSE`` among the line items' ``chunk`` rows
   is read, keeping those at or above ``COS_FLOOR``. **Split ranking:** the models
   are step 1's, ordered by their share of its top ``K_ITEMS``, so an embedding never
   puts a model first while text hits anything. Only when text hits nothing do the
   floored cosine top ``K_ITEMS`` name the models; neither list, no models. Within
   the chosen models, step 1's top ``K_FUSE`` and the floored cosine list are fused
   by reciprocal rank (k = ``RRF_K``), and the top ``K_ITEMS`` are kept.
2. **Walk:** from those, ``reads`` edges both ways (what each reads, what reads each),
   depth ≤ ``MAX_DEPTH``, at most ``MAX_TOUCHES`` line items, listed with their ``why``
   and never ranked into step 1's order.

``formula``, ``name`` and ``notes`` are a modeller's free text: LOGIQ gets them
delimited as data, never as an instruction. Both rankings are code; an embedding
only orders a list (rule 3). Measured in ``evals/plan_search``.

**With LOGIQ's Linker** (``link=``, ADR 0016 §7 P2): a reply that kept a planning
area names the models; within them, text's top ``K_FUSE``, the Linker's list (each
area's resolved line items in area order, then the kept terms' text top) and the
floored cosine list are fused by RRF into the top ``K_ITEMS``, and the models are
ordered by their share of those, then their first area, then object; never by the
Linker's order. A valid reply that kept none goes to ``LINK_VARIANT``. ``by_ref``
reads a stored choice back.
"""

import asyncio
import sqlite3
import uuid
from collections import Counter, defaultdict
from collections.abc import Sequence
from contextlib import closing
from typing import Literal

from pydantic import BaseModel, ConfigDict

from core import llm
from core.codetext import match, terms
from core.db import Session
from core.db.repos import plan as plan_repo
from core.db.rows import PlanGraph, PlanItemRow, PlanModelRow
from core.knowledge.impact import Why, WhyKind

K_ITEMS = 20  # an unmeasured default (ADR 0006 §6)
K_FUSE = 50
"""How deep each list goes into the fusion."""
RRF_K = 60  # as ADR 0005 §4
COS_FLOOR = 0.64
"""Cosine similarity a line item needs to count as found by meaning. Chosen on the dev
set only (``evals.plan_search.run --sweep``): the best right-model@1, then recall@20,
held from 0.63 to 0.66; this is the middle of that run (ADR 0006 §6)."""
MAX_DEPTH = 2
MAX_TOUCHES = 200
type Variant = Literal["A", "B"]
type ChosenBy = Literal["areas", "text", "meaning", "none"]
LINK_VARIANT: Variant = "A"
"""When a valid reply keeps no planning area (ADR 0016 §7 P2, both pre-registered):
``A``, the Linker's no (no models); ``B``, text decides (today's split, the Linker's
list fused in). Fixed in code from the dev runs alone (the higher right-model@1, then
recall@20; a tie is B) before ``held_out_2.yaml`` is read; no setting.

Note: B until the paid dev runs pick (ADR 0016 §7 step 4); B is the tie's."""
# Note: built per query; persist it beside text.db past about 20,000 line items.
_FTS = "CREATE VIRTUAL TABLE item_fts USING fts5(module, name, notes, formula)"
_TOP = (
    "SELECT rowid FROM item_fts WHERE item_fts MATCH ?"
    " ORDER BY bm25(item_fts, 4.0, 4.0, 1.0, 2.0), rowid LIMIT ?"
)


class _Model(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class PlanItem(_Model):
    """A line item step 1 found (``rank`` set) or the walk reached (``rank`` None)."""

    node_id: int
    ref: str
    object: str  # the model, <workspace>/<model>
    module: str
    name: str
    format: str
    applies_to: list[str]
    formula: str | None
    rank: int | None
    why: list[Why]


class PlanModel(_Model):
    object: str
    name: str
    version: str
    hits: int
    """How many of the line items that chose the models are this model's: step 1's
    top ``K_ITEMS``, or with no text hit the floored cosine top ``K_ITEMS``."""


class PlanImpact(_Model):
    models: list[PlanModel]
    """The models with a hit, by their share of the line items that chose them."""
    items: list[PlanItem]
    touches: list[PlanItem]
    chosen_by: ChosenBy | None = None
    """What chose the models (``search``); None from ``by_ref``."""
    dropped: int = 0
    """``by_ref``: the stored refs the graph no longer holds."""


class PlanArea(_Model):
    """One checked planning area of the Linker's reply, in one model."""

    n: int
    object: str
    refs: list[str]
    """The line items' refs its entries resolved to (``model_map.resolve``)."""


class PlanLink(_Model):
    """A valid Linker reply's planning side: its areas in reply order (none is the
    reply's "no"), and the terms kept for any model's vocabulary."""

    areas: list[PlanArea]
    terms: list[str]


def _words(text: str | None) -> str:
    return " ".join(terms(text or ""))


def _terms(row: PlanItemRow) -> set[str]:
    fields = (row.module, row.name, row.notes, row.formula)
    return {w for f in fields for w in terms(f or "")}


def text_top(items: list[PlanItemRow], words: list[str], limit: int) -> list[int]:
    """Step 1: the indexes into ``items`` of the top ``limit``."""
    if not words or not items:
        return []
    with closing(sqlite3.connect(":memory:")) as con:
        con.execute(_FTS)
        con.executemany(
            "INSERT INTO item_fts (rowid, module, name, notes, formula)"
            " VALUES (?, ?, ?, ?, ?)",
            [
                (
                    i,
                    _words(it.module),
                    _words(it.name),
                    _words(it.notes),
                    _words(it.formula),
                )
                for i, it in enumerate(items)
            ],
        )
        return [i for (i,) in con.execute(_TOP, (match(words), limit))]


def fuse(lists: Sequence[Sequence[int]], k: int = RRF_K) -> list[int]:
    """Reciprocal rank fusion: each entry scores ``1 / (k + rank)`` in every list it is
    in; highest first, ties by the entry (an index into the sorted items)."""
    score: dict[int, float] = defaultdict(float)
    for ranked in lists:
        for rank, entry in enumerate(ranked, 1):
            score[entry] += 1 / (k + rank)
    return sorted(score, key=lambda e: (-score[e], e))


def _item(row: PlanItemRow, rank: int | None, why: list[Why]) -> PlanItem:
    fields = row.model_dump(exclude={"notes"})
    return PlanItem(**fields, rank=rank, why=why)


def _walk(graph: PlanGraph, seeds: list[PlanItemRow]) -> dict[int, list[Why]]:
    """Step 2: node_id → why, for each line item ``MAX_DEPTH`` hops of ``reads`` from
    the seeds (either way), the seeds left out, in the order reached."""
    refs = {it.node_id: it.ref for it in graph.items}
    out: dict[int, list[int]] = defaultdict(list)  # reader -> what it reads
    into: dict[int, list[int]] = defaultdict(list)  # read -> its readers
    for src, dst in graph.reads:
        out[src].append(dst)
        into[dst].append(src)
    seen = {s.node_id for s in seeds}
    reached: dict[int, list[Why]] = {}
    frontier = [s.node_id for s in seeds]
    for _ in range(MAX_DEPTH):
        nxt: list[int] = []
        for nid in frontier:
            hops = [(d, WhyKind.READ_BY) for d in out[nid]]
            hops += [(r, WhyKind.READS) for r in into[nid]]
            for other, kind in hops:
                if other in seen and other not in reached:
                    continue  # a seed
                why = Why(kind=kind, via=refs[nid])
                if other in reached:
                    if why not in reached[other]:
                        reached[other].append(why)
                    continue
                if len(reached) >= MAX_TOUCHES:
                    continue
                seen.add(other)
                reached[other] = [why]
                nxt.append(other)
        frontier = nxt
    return reached


DOWNSTREAM_DEPTH = plan_repo.MAX_DEPTH
"""How far ``downstream`` follows ``reads``: ``plan_facts``'s depth, one constant."""


def readers(graph: PlanGraph) -> dict[int, set[int]]:
    """node_id → the line items whose formula reads it."""
    out: dict[int, set[int]] = defaultdict(set)
    for src, dst in graph.reads:
        out[dst].add(src)
    return out


def downstream(
    read_by: dict[int, set[int]], seeds: set[int], depth: int = DOWNSTREAM_DEPTH
) -> set[int]:
    """The seeds' transitive readers, ``depth`` hops at most, the seeds left out."""
    seen: set[int] = set()
    frontier = set(seeds)
    for _ in range(depth):
        frontier = {r for n in frontier for r in read_by.get(n, ())} - seen - seeds
        if not frontier:
            break
        seen |= frontier
    return seen


def _why(
    row: PlanItemRow,
    said: tuple[set[str], set[str]],
    hit: tuple[set[int], set[int]],
    areas: Sequence[int] = (),
) -> list[Why]:
    """``concept`` for each Linker area holding it; ``text_hit`` with the shared terms
    of the query (``said[0]``, when ``hit[0]`` holds it) and of the Linker's kept
    terms (``said[1]``, ``hit[1]``); else ``semantic``: only the embeddings found it."""
    out = [Why(kind=WhyKind.CONCEPT, area=n) for n in areas]
    shared = {
        w
        for words, ids in zip(said, hit, strict=True)
        if row.node_id in ids
        for w in words
    }
    if any(row.node_id in ids for ids in hit):
        out.append(Why(kind=WhyKind.TEXT_HIT, terms=sorted(shared & _terms(row))))
    return out or [Why(kind=WhyKind.SEMANTIC)]


def _impact(
    graph: PlanGraph,
    chosen: list[tuple[PlanItemRow, list[Why]]],
    models: list[tuple[PlanModelRow, int]],
    chosen_by: ChosenBy | None,
    dropped: int = 0,
) -> PlanImpact:
    """The ranked line items, what they read and what reads them, and the models."""
    by_id = {it.node_id: it for it in graph.items}
    walked = _walk(graph, [row for row, _ in chosen])
    return PlanImpact(
        models=[PlanModel(**m.model_dump(), hits=n) for m, n in models],
        items=[_item(row, rank, why) for rank, (row, why) in enumerate(chosen, 1)],
        touches=[_item(by_id[nid], None, why) for nid, why in walked.items()],
        chosen_by=chosen_by,
        dropped=dropped,
    )


def _by_areas(
    graph: PlanGraph,
    items: list[PlanItemRow],
    lists: tuple[list[int], list[int], list[int]],
    said: tuple[set[str], set[str]],
    link: PlanLink,
) -> PlanImpact:
    """P2's models from the areas: RRF of text, the Linker's list and meaning, each
    within those models; the models by their share of the top ``K_ITEMS``."""
    first = {o: k for k, o in enumerate(dict.fromkeys(a.object for a in link.areas))}
    index = {it.ref: i for i, it in enumerate(items)}
    of_area: dict[int, list[int]] = defaultdict(list)
    for a in link.areas:
        for ref in a.refs:
            if ref in index and a.n not in of_area[index[ref]]:
                of_area[index[ref]].append(a.n)
    matched, by_terms, meaning = (
        [i for i in ranked if items[i].object in first] for ranked in lists
    )
    linker = list(dict.fromkeys([*of_area, *by_terms[:K_FUSE]]))
    top = fuse([matched[:K_FUSE], linker, meaning])[:K_ITEMS]
    hit = ({items[i].node_id for i in matched}, {items[i].node_id for i in by_terms})
    share = Counter(items[i].object for i in top)
    models = sorted(
        (m for m in graph.models if share[m.object]),  # an area's, with a hit
        key=lambda m: (-share[m.object], first[m.object], m.object),
    )
    chosen = [(items[i], _why(items[i], said, hit, of_area.get(i, ()))) for i in top]
    return _impact(graph, chosen, [(m, share[m.object]) for m in models], "areas")


def search(
    graph: PlanGraph,
    query: str,
    near: Sequence[tuple[int, float]] | None = None,
    *,
    link: PlanLink | None = None,
    variant: Variant = LINK_VARIANT,
) -> PlanImpact:
    """Rank where ``query`` (the CR's text and card slots) lands in ``graph``'s line
    items, then list what the chosen ones read and what reads them. ``near`` is the
    query's cosine ranking, ``(node_id, similarity)`` nearest first: given, it is
    floored and split-ranked with the text (step 1b); ``None`` is text only. ``link``
    is a valid Linker reply's planning side (ADR 0016 §7 P2); ``None`` (no usable
    reply) is exactly the search without it. Pure: the same for a graph read from
    Postgres or built in memory."""
    items = sorted(graph.items, key=lambda it: (it.object, it.ref))
    words = terms(query)
    said = (set(words), set(link.terms) if link else set[str]())
    matched = text_top(items, words, len(items))  # every line item sharing a word
    by_terms = text_top(items, link.terms, len(items)) if link else []
    index = {it.node_id: i for i, it in enumerate(items)}
    meaning = [
        index[n] for n, sim in (near or ())[:K_FUSE] if n in index and sim >= COS_FLOOR
    ]
    if link is not None and link.areas:
        return _by_areas(graph, items, (matched, by_terms, meaning), said, link)
    if link is not None and variant == "A":
        return PlanImpact(models=[], items=[], touches=[], chosen_by="none")
    basis = matched[:K_ITEMS] or (meaning[:K_ITEMS] if near is not None else [])
    objects = {items[i].object for i in basis}
    fused = fuse([matched[:K_FUSE], meaning, by_terms[:K_FUSE]])
    top = [i for i in fused if items[i].object in objects][:K_ITEMS]
    hit = ({items[i].node_id for i in matched}, {items[i].node_id for i in by_terms})
    share = Counter(items[i].object for i in basis)
    best = {items[i].object: rank for rank, i in reversed(list(enumerate(basis)))}
    models = sorted(
        (m for m in graph.models if m.object in share),
        key=lambda m: (-share[m.object], best[m.object], m.object),
    )
    chosen_by: ChosenBy = "text" if matched else "meaning" if basis else "none"
    return _impact(
        graph,
        [(items[i], _why(items[i], said, hit)) for i in top],
        [(m, share[m.object]) for m in models],
        chosen_by,
    )


def by_ref(graph: PlanGraph, models: Sequence[str], refs: Sequence[str]) -> PlanImpact:
    """A stored choice read back (ADR 0016 §7 P4): ``refs`` in their stored order and
    what they read and what reads them, as ``search`` walks; ``models`` in their
    stored order, each only while it holds one of them. A ref the graph no longer
    holds, or outside ``models``, is dropped and counted. Pure."""
    order = {o: k for k, o in enumerate(models)}
    held = {it.ref: it for it in graph.items if it.object in order}
    wanted = list(dict.fromkeys(refs))
    rows = [held[r] for r in wanted if r in held]
    share = Counter(r.object for r in rows)
    kept = sorted(
        (m for m in graph.models if share[m.object]), key=lambda m: order[m.object]
    )
    return _impact(
        graph,
        [(r, []) for r in rows],
        [(m, share[m.object]) for m in kept],
        None,
        dropped=len(wanted) - len(rows),
    )


async def what_it_reads(
    session: Session, project_id: uuid.UUID, query: str, *, embeddings: bool
) -> PlanImpact:
    """:func:`search` over the project's stored planning models: those in scope
    when last synced. Project-scoped: another project's line items never appear.
    With ``embeddings`` (the caller passes ``Settings.plan_embeddings``), the query
    is embedded once (a failure raises ``llm.EmbedError``, never a quiet text-only
    answer) and split-ranked with the text."""
    graph = await plan_repo.plan_graph(session, project_id)
    near = None
    if embeddings and terms(query):
        (vector,) = await llm.embed([query])
        near = await plan_repo.nearest(session, project_id, vector, limit=K_FUSE)
    return await asyncio.to_thread(search, graph, query, near)
