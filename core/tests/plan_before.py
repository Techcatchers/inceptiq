"""A frozen copy of ``plan.search`` as main had it before ADR 0016 §7 (ebe218c), so
the tests can check that ``link=None`` is still exactly that search. Never edit it to
make a test pass: it is the reference."""
# pyright: reportPrivateUsage=false

from collections import Counter
from collections.abc import Sequence

from core.codetext import terms
from core.db.rows import PlanGraph, PlanItemRow
from core.knowledge.impact import Why, WhyKind
from core.knowledge.plan import (
    COS_FLOOR,
    K_FUSE,
    K_ITEMS,
    PlanImpact,
    PlanModel,
    _item,
    _terms,
    _walk,
    fuse,
    text_top,
)


def _why(row: PlanItemRow, q: set[str], by_text: set[int]) -> list[Why]:
    if row.node_id in by_text:
        return [Why(kind=WhyKind.TEXT_HIT, terms=sorted(q & _terms(row)))]
    return [Why(kind=WhyKind.SEMANTIC)]


def search(
    graph: PlanGraph, query: str, near: Sequence[tuple[int, float]] | None = None
) -> PlanImpact:
    items = sorted(graph.items, key=lambda it: (it.object, it.ref))
    words = terms(query)
    q = set(words)
    matched = text_top(items, words, len(items))
    top = basis = matched[:K_ITEMS]
    if near is not None:
        index = {it.node_id: i for i, it in enumerate(items)}
        meaning = [
            index[n] for n, sim in near[:K_FUSE] if n in index and sim >= COS_FLOOR
        ]
        basis = basis or meaning[:K_ITEMS]
        objects = {items[i].object for i in basis}
        fused = fuse([matched[:K_FUSE], meaning])
        top = [i for i in fused if items[i].object in objects][:K_ITEMS]
    by_text = {items[i].node_id for i in matched}
    chosen = [items[i] for i in top]
    hits = [
        _item(row, rank, _why(row, q, by_text)) for rank, row in enumerate(chosen, 1)
    ]
    by_id = {it.node_id: it for it in items}
    touches = [
        _item(by_id[nid], None, why) for nid, why in _walk(graph, chosen).items()
    ]
    share = Counter(items[i].object for i in basis)
    best = {items[i].object: rank for rank, i in reversed(list(enumerate(basis)))}
    models = sorted(
        (m for m in graph.models if m.object in share),
        key=lambda m: (-share[m.object], best[m.object], m.object),
    )
    return PlanImpact(
        models=[PlanModel(**m.model_dump(), hits=share[m.object]) for m in models],
        items=hits,
        touches=touches,
    )
