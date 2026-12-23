"""``plan.search(link=)`` and ``plan.by_ref`` (ADR 0016 §7 P2, P4) on the small
synthetic graph: a checked area picks the model however the text leans, RRF orders
within it, the models go by their share of the top, never by the Linker's order; the
pre-registered variants differ only when a valid reply keeps no area; ``link=None``
is the search as it was; a stored choice reads back in its order."""

import pytest
from hypothesis import given
from hypothesis import strategies as st

from core.knowledge import plan
from core.knowledge.impact import Why, WhyKind
from core.knowledge.plan import PlanArea, PlanLink
from core.tests import plan_before
from core.tests.planning import ITEMS, A, B, graph

COMP, BUDGET = "Comp Model", "Budget Model"


def ref(id_: str) -> str:
    return f"{A}:line_item/{id_}"


NOTES = f"{B}:line_item/x"
CALC = [ref("i3"), ref("i4"), ref("i5")]  # CALC Commission: Basis, Rate, Payout
WORDS = sorted(
    {w for _, module, name, _ in ITEMS for w in f"{module} {name}".lower().split()}
    | {"credit", "notes", "provision", "budget", "warehouse"}
)


def area(n: int, object_: str, refs: list[str]) -> PlanArea:
    return PlanArea(n=n, object=object_, refs=refs)


def test_an_area_picks_its_model_when_the_text_leans_elsewhere() -> None:
    query = "notes provision budget"  # only the Budget Model's words
    assert [m.name for m in plan.search(graph(), query).models] == [BUDGET]
    link = PlanLink(areas=[area(0, A, CALC)], terms=[])
    got = plan.search(graph(), query, link=link)
    assert (got.chosen_by, [m.name for m in got.models]) == ("areas", [COMP])
    assert [i.name for i in got.items] == ["Basis", "Rate", "Payout"]
    assert all(i.why == [Why(kind=WhyKind.CONCEPT, area=0)] for i in got.items)
    assert got.models[0].hits == 3
    assert {t.name for t in got.touches} >= {"Amount at Close", "Paid"}  # the walk


def test_the_models_go_by_share_never_by_the_linkers_order() -> None:
    link = PlanLink(areas=[area(0, B, [NOTES]), area(1, A, CALC)], terms=[])
    got = plan.search(graph(), "change it", link=link)
    assert [(m.name, m.hits) for m in got.models] == [(COMP, 3), (BUDGET, 1)]
    tied = PlanLink(areas=[area(0, B, [NOTES]), area(1, A, [ref("i4")])], terms=[])
    got = plan.search(graph(), "change it", link=tied)
    assert [m.name for m in got.models] == [BUDGET, COMP]  # 1 each: the first area


def test_an_areas_model_with_no_line_item_in_the_top_is_left_out(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(plan, "K_ITEMS", 1)
    link = PlanLink(areas=[area(0, B, [NOTES]), area(1, A, [ref("i4")])], terms=[])
    got = plan.search(graph(), "change it", link=link)
    assert [(m.name, m.hits) for m in got.models] == [(BUDGET, 1)]


def test_a_linker_term_is_a_text_hit_and_both_ways_carry_both_whys() -> None:
    link = PlanLink(areas=[area(0, A, [ref("i4")])], terms=["headline", "rate"])
    got = plan.search(graph(), "the policy", link=link)
    why = {i.name: i.why for i in got.items}
    assert why["Headline"] == [Why(kind=WhyKind.TEXT_HIT, terms=["headline"])]
    assert why["Rate"] == [
        Why(kind=WhyKind.CONCEPT, area=0),
        Why(kind=WhyKind.TEXT_HIT, terms=["rate"]),
    ]
    assert got.items[0].name == "Rate"  # in both lists, first


def test_meaning_ranks_within_the_areas_models_and_never_adds_one() -> None:
    g = graph()
    ids = {i.name: i.node_id for i in g.items}
    near = [(ids["Credit Notes"], 0.99), (ids["Headline"], 0.9)]
    link = PlanLink(areas=[area(0, A, [ref("i4")])], terms=[])
    got = plan.search(g, "the policy", near, link=link)
    assert [m.name for m in got.models] == [COMP]
    assert [(i.name, i.why[0].kind) for i in got.items] == [
        ("Rate", WhyKind.CONCEPT),
        ("Headline", WhyKind.SEMANTIC),
    ]


def test_a_valid_no_goes_to_the_variant() -> None:
    no = PlanLink(areas=[], terms=["headline"])
    a = plan.search(graph(), "basis", link=no, variant="A")
    assert (a.chosen_by, a.models, a.items, a.touches) == ("none", [], [], [])
    b = plan.search(graph(), "basis", link=no, variant="B")
    today = plan.search(graph(), "basis")
    assert (b.chosen_by, b.models) == ("text", today.models)  # text decides
    # Headline is the Linker list's first: 1/61, as Basis is text's; ties by ref
    assert [i.name for i in b.items] == ["Basis", "Headline", "Payout"]
    assert b.items[1].why == [Why(kind=WhyKind.TEXT_HIT, terms=["headline"])]
    assert plan.LINK_VARIANT in {"A", "B"}


def test_b_never_lets_the_linkers_terms_alone_pick_a_model() -> None:
    no = PlanLink(areas=[], terms=["headline"])
    got = plan.search(graph(), "warehouse parcels", link=no, variant="B")
    assert (got.chosen_by, got.models, got.items) == ("none", [], [])


@given(
    st.lists(st.sampled_from(WORDS), min_size=1, max_size=4),
    st.lists(st.floats(0.5, 1.0), max_size=8),
)
def test_no_link_is_mains_search_and_b_with_no_terms_is_too(
    words: list[str], sims: list[float]
) -> None:
    g = graph()
    near = [
        (it.node_id, s)
        for it, s in zip(g.items, sorted(sims, reverse=True), strict=False)
    ]
    query = " ".join(words)
    for given_near in (None, near):
        today = plan.search(g, query, given_near)
        before = plan_before.search(g, query, given_near)  # main's, frozen
        assert (today.models, today.items, today.touches) == (
            before.models,
            before.items,
            before.touches,
        )
        b = plan.search(
            g, query, given_near, link=PlanLink(areas=[], terms=[]), variant="B"
        )
        assert (b.models, b.items, b.touches) == (
            today.models,
            today.items,
            today.touches,
        )
        assert today.chosen_by in {"text", "meaning", "none"}
        assert bool(today.models) == (today.chosen_by != "none")


@given(st.lists(st.sampled_from(WORDS), max_size=3))
def test_with_an_area_the_models_are_the_areas_and_go_by_their_hits(
    words: list[str],
) -> None:
    link = PlanLink(areas=[area(0, B, [NOTES]), area(1, A, [ref("i7")])], terms=words)
    got = plan.search(graph(), " ".join(words), link=link)
    assert {m.object for m in got.models} == {A, B}  # both areas' line items made it
    hits = [m.hits for m in got.models]
    assert hits == sorted(hits, reverse=True)
    assert all(hits)
    assert sum(hits) == len(got.items) <= plan.K_ITEMS


def test_by_ref_reads_the_stored_order_and_counts_what_is_gone() -> None:
    gone = f"{A}:line_item/deleted"
    got = plan.by_ref(graph(), [A, B], [ref("i5"), gone, ref("i3"), ref("i5")])
    assert [i.name for i in got.items] == ["Payout", "Basis"]
    assert [i.rank for i in got.items] == [1, 2]
    assert [(m.name, m.hits) for m in got.models] == [(COMP, 2)]  # B holds none
    assert got.dropped == 1
    assert got.chosen_by is None
    assert {t.name for t in got.touches} >= {"Rate", "Paid", "Credit Total"}
    assert all(t.rank is None for t in got.touches)


def test_by_ref_keeps_the_stored_model_order_and_its_models_only() -> None:
    got = plan.by_ref(graph(), [B, A], [ref("i4"), NOTES])
    assert [m.name for m in got.models] == [BUDGET, COMP]
    outside = plan.by_ref(graph(), [B], [ref("i4"), NOTES])
    assert ([i.name for i in outside.items], outside.dropped) == (["Credit Notes"], 1)
    assert plan.by_ref(graph(), [], []).models == []
