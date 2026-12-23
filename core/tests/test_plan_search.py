"""``core.knowledge.plan.search`` on a small synthetic planning graph (ADR 0006 §6):
text finds the line items, the walk lists what they read and what reads them, two
hops, never ranked into step 1."""

import pytest

from core.db.rows import PlanGraph, PlanModelRow
from core.knowledge import plan
from core.knowledge.impact import WhyKind
from core.tests.planning import A, B
from core.tests.planning import graph as _graph


def test_text_finds_the_items_and_ranks_the_model_by_its_share() -> None:
    got = plan.search(_graph(), "Pay commission net of credit")
    names = [i.name for i in got.items]
    assert {"Basis", "Payout", "Rate", "Credit Notes"} <= set(names)
    assert [m.name for m in got.models] == ["Comp Model", "Budget Model"]
    assert got.models[0].hits == sum(i.object == A for i in got.items)
    assert [i.rank for i in got.items] == list(range(1, len(got.items) + 1))
    basis = next(i for i in got.items if i.name == "Basis")
    assert basis.why[0].kind is WhyKind.TEXT_HIT
    assert "commission" in basis.why[0].terms


def test_the_walk_goes_both_ways_two_hops_and_skips_the_seeds() -> None:
    got = plan.search(_graph(), "headline")
    assert [i.name for i in got.items] == ["Headline"]
    touched = {t.name: {(w.kind, w.via) for w in t.why} for t in got.touches}
    assert touched == {
        "Paid": {(WhyKind.READ_BY, f"{A}:line_item/i7")},
        "Payout": {(WhyKind.READ_BY, f"{A}:line_item/i6")},
    }  # Headline reads Paid, which reads Payout; depth 2 stops there
    assert all(t.rank is None for t in got.touches)

    got = plan.search(_graph(), "finance")  # only Rate's notes say it
    assert [i.name for i in got.items] == ["Rate"]
    touched = {t.name: {(w.kind, w.via) for w in t.why} for t in got.touches}
    assert touched == {
        "Payout": {(WhyKind.READS, f"{A}:line_item/i4")},  # Payout reads Rate
        "Paid": {(WhyKind.READS, f"{A}:line_item/i5")},  # Paid reads Payout
        "Basis": {(WhyKind.READ_BY, f"{A}:line_item/i5")},  # Payout reads Basis
    }  # Headline is three hops up


def test_no_words_or_no_match_finds_nothing() -> None:
    assert plan.search(_graph(), "the of and").items == []
    empty = plan.search(_graph(), "warehouse parcels")
    assert (empty.models, empty.items, empty.touches) == ([], [], [])


def test_at_most_k_items_and_max_touches(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(plan, "K_ITEMS", 1)
    monkeypatch.setattr(plan, "MAX_TOUCHES", 1)
    got = plan.search(_graph(), "basis")
    assert [i.name for i in got.items] == ["Basis"]
    assert len(got.touches) == 1


def test_fts_special_characters_in_query_do_not_crash() -> None:
    """ADR 0006 §6: FTS syntax chars in a CR's query must not raise; terms() strips
    them before the query reaches SQLite FTS5."""
    for q in ('commission "net of" deal', "rate OR bonus", "comm*", "comm AND %"):
        got = plan.search(_graph(), q)
        # may find nothing, but must not raise
        assert isinstance(got.items, list)


def test_a_graph_with_no_line_items_returns_empty() -> None:
    """ADR 0006 §6: a model with no line items yet (just the model node) gives
    empty results for any query; the walk has nothing to seed."""
    empty = PlanGraph(
        models=[PlanModelRow(object=A, name="Empty Model", version="v0")],
        items=[],
        reads=[],
    )
    got = plan.search(empty, "commission rate")
    assert (got.models, got.items, got.touches) == ([], [], [])


def test_results_are_only_from_the_graphs_models() -> None:
    """search() is pure: it only sees the graph passed in; project isolation is
    core/knowledge/plan.what_it_reads()'s job via plan_repo.plan_graph()."""
    # B has 'Credit Notes'; A has 'Credit Total' in its formula column.
    # Both must be reachable through the graph's own items only.
    got = plan.search(_graph(), "credit")
    objects = {i.object for i in got.items}
    assert objects <= {A, B}  # never an item from outside the graph


def test_fuse_is_reciprocal_rank_with_ties_by_entry() -> None:
    # 3: 1/63 + 1/61 just beats 2: 1/62 + 1/62; 1 and 9 have one list each
    assert plan.fuse([[1, 2, 3], [3, 2, 9]]) == [3, 2, 1, 9]
    assert plan.fuse([[5, 4], [4, 5]]) == [4, 5]  # a tie, by entry
    assert plan.fuse([[], []]) == []


def test_split_text_picks_the_models_and_fusion_ranks_within_them() -> None:
    """With text hits, the models are text's: a nearer line item of another model is
    left out, never put first. One only meaning found comes in, ``semantic``."""
    graph = _graph()
    ids = {i.name: i.node_id for i in graph.items}
    near = [(ids["Credit Notes"], 0.99), (ids["Headline"], 0.9), (ids["Basis"], 0.8)]
    text_only = plan.search(graph, "basis")
    split = plan.search(graph, "basis", near)
    assert [i.name for i in text_only.items] == ["Basis", "Payout"]  # its formula
    assert [m.name for m in split.models] == ["Comp Model"]
    assert split.models == text_only.models
    assert [i.name for i in split.items] == ["Basis", "Payout", "Headline"]
    kinds = {i.name: [w.kind for w in i.why] for i in split.items}
    assert kinds["Headline"] == [WhyKind.SEMANTIC]
    assert kinds["Basis"] == kinds["Payout"] == [WhyKind.TEXT_HIT]
    assert plan.search(graph, "basis", []).items == text_only.items
    assert plan.search(graph, "basis", [(999, 0.99)]).items == text_only.items


def test_below_the_floor_meaning_finds_nothing() -> None:
    graph = _graph()
    ids = {i.name: i.node_id for i in graph.items}
    low = plan.COS_FLOOR - 0.01
    got = plan.search(graph, "basis", [(ids["Headline"], low)])
    assert [i.name for i in got.items] == ["Basis", "Payout"]
    nothing = plan.search(graph, "warehouse parcels", [(ids["Credit Notes"], low)])
    assert (nothing.models, nothing.items, nothing.touches) == ([], [], [])


def test_with_no_text_hit_the_floored_meaning_names_the_models() -> None:
    graph = _graph()
    ids = {i.name: i.node_id for i in graph.items}
    high = plan.COS_FLOOR
    near = [(ids["Credit Notes"], high + 0.2), (ids["Headline"], high)]
    got = plan.search(graph, "warehouse parcels", near)
    assert [m.name for m in got.models] == ["Budget Model", "Comp Model"]
    assert [m.hits for m in got.models] == [1, 1]
    assert [i.name for i in got.items] == ["Credit Notes", "Headline"]
    assert all(i.why[0].kind is WhyKind.SEMANTIC for i in got.items)


def test_split_keeps_at_most_k_items(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(plan, "K_ITEMS", 2)
    graph = _graph()
    near = [(i.node_id, 1.0) for i in graph.items]
    got = plan.search(graph, "commission", near)
    assert len(got.items) == 2
