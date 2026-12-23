"""``core.knowledge.model_map`` on the five recorded sandbox models (ADR 0016
§Planning P1): at 46 line items every model fits ``full``, every entry resolves, and
every line item is some entry's, and a formula's list items stay home."""

from core.knowledge import model_map
from evals.plan_search.recorded import batches, graph_of


def test_the_recorded_models_render_full_and_every_entry_resolves() -> None:
    graph = graph_of(batches())
    maps = model_map.render(graph)
    assert [m.object for m in maps] == sorted(m.object for m in graph.models)
    assert {m.tier for m in maps} == {"full"}
    reached: set[str] = set()
    for m in maps:
        for e in m.entries:
            reached |= set(model_map.resolve(graph, m, [e]))
    assert reached == {it.ref for it in graph.items}


def test_a_generic_word_stays_with_the_model_that_uses_it() -> None:
    graph = graph_of(batches())
    vocab = {m.name: model_map.vocabulary(graph, m.object) for m in graph.models}
    assert "commission" in vocab["IQ Comp Plan"]
    assert "commission" not in vocab["IQ Capex"]


def test_the_plan_ver_formula_keeps_its_lists_and_drops_their_items() -> None:
    graph = graph_of(batches())
    (plan_ver,) = [it for it in graph.items if it.name == "Plan Ver"]
    assert plan_ver.formula is not None
    assert "[SELECT: Policies.v2]" in plan_ver.formula  # the recorded formula
    found = next(m for m in model_map.render(graph) if m.object == plan_ver.object)
    (line,) = [ln for ln in found.text.splitlines() if ln.startswith("  Plan Ver ")]
    assert line == (
        "  Plan Ver · LIST = IF DAT Deals.Booking Date >= SYS Policy.Effective"
        " From[SELECT: Policies] THEN Po"  # masked, then cut at 80
    )
    assert "Policies.v" not in found.text
    assert plan_ver.formula.count("Policies.v") == 3  # the stored formula is unchanged
