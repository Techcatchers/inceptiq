"""ADR 0006 §7's golden check, on the recorded sandbox models: CR-1042's text finds
``IQ Comp Plan``'s commission line items, and the walk reaches what reads them. In
memory, and through Postgres, where ``what_it_reads`` and ``plan_facts`` must agree."""

from datetime import UTC, datetime

import pytest

from core import llm
from core.db.repos import plan
from core.db.testing import Sessions
from core.db.tests.test_graph import seed
from core.knowledge.plan import PlanImpact, search, what_it_reads
from core.llm import fake
from evals.plan_search import vectors
from evals.plan_search.recorded import batches, graph_of

CR_1042 = (
    "Pay 8% commission on closed deals, net of customer credits, from next quarter."
)
COMP = "IQ Comp Plan"
FOUND = {"Comm Amt", "Comm Basis", "Comm %", "Plan Ver", "CM Netted"}


def _names(impact: PlanImpact, model: str) -> tuple[set[str], set[str]]:
    obj = next(m.object for m in impact.models if m.name == model)
    items = {i.name for i in impact.items if i.object == obj}
    return items, {t.name for t in impact.touches if t.object == obj}


def test_the_recorded_comp_plan_has_its_reads_edges() -> None:
    (comp,) = [b for _, b in batches() if any(n.name == COMP for n in b.nodes)]
    kinds = {n.ref: n.kind for n in comp.nodes}
    reads = [e for e in comp.edges if e.kind == "reads"]
    assert sum(kinds[e.dst.ref] == "line_item" for e in reads) == 20
    assert sum(kinds[e.dst.ref] == "list" for e in reads) == 1


def test_cr_1042_finds_the_commission_line_items_and_what_reads_them() -> None:
    got = search(graph_of(batches()), CR_1042)
    assert got.models[0].name == COMP
    items, touches = _names(got, COMP)
    assert items | touches >= FOUND
    assert items | touches >= {"Comm Paid", "Basis Closed"}  # read Comm Amt, Basis


@pytest.mark.integration
@pytest.mark.anyio
async def test_the_golden_check_through_postgres(db: Sessions) -> None:
    ids = await seed(db)
    other = await seed(db, "other")
    loaded = batches()
    async with db() as s:
        for ref, batch in loaded:
            await plan.load_batch(
                s,
                org_id=ids[0],
                project_id=ids[1],
                connection_id=ids[2],
                system="anaplan",
                object_=ref,
                batch=batch,
                observed_at=datetime.now(UTC),
            )
        await s.commit()
        stored = await what_it_reads(s, ids[1], CR_1042, embeddings=False)
        assert (await what_it_reads(s, other[1], CR_1042, embeddings=False)).items == []
        facts = await plan.plan_facts(s, ids[1], refs=[i.ref for i in stored.items])
        everything = await plan.plan_graph(s, ids[1])
        all_facts = await plan.plan_facts(
            s, ids[1], refs=[i.ref for i in everything.items]
        )
    memory = search(graph_of(loaded), CR_1042)

    def plain(impact: PlanImpact) -> list[object]:
        return [
            [i.model_dump(exclude={"node_id"}) for i in impact.items],
            sorted(t.ref for t in impact.touches),
            [m.model_dump() for m in impact.models],
        ]

    assert plain(stored) == plain(memory)
    by = {(f.object, f.name): f for f in all_facts}
    comp = next(m.object for m in stored.models if m.name == COMP)
    assert (
        by[comp, "Comm Basis"].referenced_by,
        by[comp, "Comm Basis"].downstream,
    ) == (
        2,
        4,
    )
    assert by[comp, "Amended Amount"].referenced_by == 0
    assert {f.ref for f in facts} == {i.ref for i in stored.items}


@pytest.mark.integration
@pytest.mark.anyio
async def test_the_fused_ranking_through_postgres_matches_the_evals(
    db: Sessions, monkeypatch: pytest.MonkeyPatch
) -> None:
    """pgvector's cosine order (``plan.nearest``) is the eval's in-memory one, so the
    fused run scores what ``what_it_reads`` returns. The fake embedder, no model."""
    monkeypatch.setattr(llm, "embed", fake.embed)
    ids = await seed(db)
    other = await seed(db, "other")
    loaded = batches()
    graph = graph_of(loaded)
    texts = [vectors.item_text(it) for it in graph.items]
    fresh = [
        (it.ref, t, "h", v)
        for it, t, v in zip(graph.items, texts, await fake.embed(texts), strict=True)
    ]
    async with db() as s:
        for ref, batch in loaded:
            await plan.load_batch(
                s,
                org_id=ids[0],
                project_id=ids[1],
                connection_id=ids[2],
                system="anaplan",
                object_=ref,
                batch=batch,
                observed_at=datetime.now(UTC),
            )
        await plan.put_chunks(s, ids[1], "anaplan", fresh)
        await s.commit()
        stored = await what_it_reads(s, ids[1], CR_1042, embeddings=True)
        theirs = await what_it_reads(s, other[1], CR_1042, embeddings=True)
    assert theirs.items == []  # another project's vectors are out of reach
    texts.append(CR_1042)
    near = vectors.nearest(
        graph, dict(zip(texts, await fake.embed(texts), strict=True)), CR_1042
    )
    memory = search(graph, CR_1042, near)
    assert [i.model_dump(exclude={"node_id"}) for i in stored.items] == [
        i.model_dump(exclude={"node_id"}) for i in memory.items
    ]
    assert stored.models == memory.models
