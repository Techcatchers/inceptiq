"""``core.knowledge.model_map`` (ADR 0016 §Planning P1): the tiers, the budget and its
pass-on, what a map never shows, ``entry`` and ``resolve``, and the vocabulary filter,
on synthetic planning graphs. Made-up names only."""

from hypothesis import given, settings
from hypothesis import strategies as st

from core.agents.logiq import linker
from core.db.rows import PlanGraph, PlanItemRow, PlanModelRow
from core.knowledge import model_map
from core.knowledge.system_map import SystemMap

A, B = "w1/ma", "w1/mb"


def _item(
    n: int,
    obj: str,
    module: str,
    name: str,
    *,
    formula: str | None = None,
    notes: str | None = None,
) -> PlanItemRow:
    return PlanItemRow(
        node_id=n,
        ref=f"{obj}:li/{n:05d}",
        object=obj,
        module=module,
        name=name,
        format="Number",
        applies_to=["Reps", "Time"],
        formula=formula,
        notes=notes,
    )


def _comp() -> PlanGraph:
    items = [
        _item(1, A, "DAT Sales", "Amount at Close"),
        _item(
            2, A, "DAT Sales", "Credit Total", notes="Credits by deal\nAPPROVED BY X"
        ),
        _item(
            3, A, "CALC Commission", "Basis", formula="Amount at Close - Credit Total"
        ),
        _item(4, A, "CALC Commission", "Rate"),
        _item(5, A, "CALC Commission", "Payout", formula="Basis * Rate " + "x" * 200),
    ]
    model = PlanModelRow(object=A, name="Comp Model", version="v1")
    return PlanGraph(models=[model], items=items, reads=[(3, 1), (3, 2), (5, 3)])


def _names_size(graph: PlanGraph) -> int:
    """The least budget at which a one-model graph renders ``names`` or richer: what
    its ``names`` tier takes (a binary search; the pick is monotone in the budget)."""
    lo, hi = 0, 10**6
    while lo < hi:
        mid = (lo + hi) // 2
        if model_map.render(graph, mid)[0].tier in {"full", "names"}:
            hi = mid
        else:
            lo = mid + 1
    return lo


def test_full_shows_formats_formula_starts_and_notes_first_lines() -> None:
    (got,) = model_map.render(_comp())
    assert got.tier == "full"
    assert got.kind == "planning"
    assert (got.label, got.version) == ("Comp Model", "v1")
    assert got.text.splitlines() == [
        "Comp Model / DAT Sales (Reps, Time)",
        "  Amount at Close · Number",
        "  Credit Total · Number — Credits by deal",
        "Comp Model / CALC Commission (Reps, Time)",
        "  Basis · Number = Amount at Close - Credit Total",
        "  Rate · Number",
        "  Payout · Number = " + ("Basis * Rate " + "x" * 200)[:80],
    ]
    assert "APPROVED" not in got.text  # notes past their first line
    assert got.entries == {
        "Comp Model / DAT Sales",
        "Comp Model / DAT Sales / Amount at Close",
        "Comp Model / DAT Sales / Credit Total",
        "Comp Model / CALC Commission",
        "Comp Model / CALC Commission / Basis",
        "Comp Model / CALC Commission / Rate",
        "Comp Model / CALC Commission / Payout",
    }


def test_a_formula_names_its_lists_never_their_items() -> None:
    mods = frozenset({"DAT Deals", "CALC Commission"})
    cases = {
        "Rate * 1.5": "Rate * 1.5",
        "DAT Deals.Amount - 'DAT Deals'.'Credit Total'": (
            "DAT Deals.Amount - 'DAT Deals'.'Credit Total'"
        ),
        "Payout[SELECT: Employees.'Jo Smith']": "Payout[SELECT: Employees]",
        "IF ITEM(Regions) = Regions.North THEN 1 ELSE 0": (
            "IF ITEM(Regions) = Regions THEN 1 ELSE 0"
        ),
        "Basis[SUM: Employees.Region]": "Basis[SUM: Employees]",
        "Paid[SELECT: Time.All Periods] + Paid[SELECT: Versions.Actual]": (
            "Paid[SELECT: Time.All Periods] + Paid[SELECT: Versions.Actual]"
        ),
    }
    for formula, shown in cases.items():
        assert model_map.masked(formula, mods) == shown
    item = _item(1, A, "CALC Commission", "Payout", formula="Rate[SELECT: Reps.'Jo X']")
    graph = PlanGraph(models=_comp().models, items=[item], reads=[])
    (got,) = model_map.render(graph)
    assert "Jo X" not in got.text
    assert "  Payout · Number = Rate[SELECT: Reps]" in got.text.splitlines()


def test_each_tier_at_its_size_then_the_lines_that_fit() -> None:
    graph = _comp()
    full = len(model_map.render(graph, 10**6)[0].text)
    names = "\n".join(
        [
            "Comp Model / DAT Sales",
            "  Amount at Close",
            "  Credit Total",
            "Comp Model / CALC Commission",
            "  Basis",
            "  Rate",
            "  Payout",
        ]
    )
    modules = "Comp Model / DAT Sales (2 line items)\nComp Model / CALC Commission (3 line items)"
    assert model_map.render(graph, full)[0].tier == "full"
    at = model_map.render(graph, full - 1)[0]
    assert (at.tier, at.text) == ("names", names)
    assert model_map.render(graph, len(names))[0].tier == "names"
    at = model_map.render(graph, len(names) - 1)[0]
    assert (at.tier, at.text) == ("modules", modules)
    assert at.entries == {"Comp Model / DAT Sales", "Comp Model / CALC Commission"}
    at = model_map.render(graph, len(modules) - 1)[0]  # the module lines that fit
    assert (at.tier, at.text) == ("modules", "Comp Model / DAT Sales (2 line items)")
    assert at.entries == {"Comp Model / DAT Sales"}
    assert model_map.render(graph, 0)[0].text == ""


def _big(obj: str, name: str, n: int, start: int = 0) -> list[PlanItemRow]:
    return [
        _item(start + i, obj, f"MOD {i % 10}", f"Line Item {i:04d}", formula="A + B")
        for i in range(n)
    ]


def test_a_model_passes_on_what_its_share_leaves() -> None:
    small = [_item(1, A, "DAT Rates", "Rate")]
    graph = PlanGraph(
        models=[
            PlanModelRow(object=A, name="Small", version="v1"),
            PlanModelRow(object=B, name="Big", version="v2"),
        ],
        items=small + _big(B, "Big", 200, start=100),
        reads=[],
    )
    alone = PlanGraph(models=graph.models[1:], items=graph.items[1:], reads=[])
    names = _names_size(alone)
    small_full = len(model_map.render(graph, 10**6)[0].text)
    total = names + small_full  # Big's share alone (total // 2) is far short of names
    assert total // 2 < names
    got = model_map.render(graph, total)
    assert [(m.label, m.tier) for m in got] == [("Small", "full"), ("Big", "names")]
    assert sum(len(m.text) for m in got) <= total
    # with nothing passed on, Big's share holds only its modules
    assert model_map.render(alone, total // 2)[0].tier == "modules"


def _one(obj: str, name: str, n: int, start: int = 0) -> PlanGraph:
    model = PlanModelRow(object=obj, name=name, version="v1")
    return PlanGraph(models=[model], items=_big(obj, name, n, start), reads=[])


def test_the_poorest_model_steps_up_before_a_richer_one() -> None:
    one, two = _one(A, "One", 100), _one(B, "Two", 30, start=1000)
    graph = PlanGraph(
        models=one.models + two.models, items=one.items + two.items, reads=[]
    )
    one_names = _names_size(one)
    one_mods = len(model_map.render(one, one_names - 1)[0].text)
    two_names = _names_size(two)
    two_full = len(model_map.render(two, 10**6)[0].text)
    total = one_names + two_names + 20
    # the shares: One only its modules, Two its names; what's left buys one step
    assert one_mods <= total // 2 < one_names
    assert two_names <= total // 2 < two_full
    assert two_full - two_names < one_names - one_mods <= total - one_mods - two_names
    got = model_map.render(graph, total)
    assert [m.tier for m in got] == ["names", "names"]  # not Two at full, One short


def test_the_budget_is_what_code_leaves_under_the_cap() -> None:
    assert model_map.budget(0) == model_map.PLAN_MAP_CHARS == 96_000
    assert model_map.budget(96_000) == 96_000  # code's full share: the planning share
    assert model_map.budget(120_000) == 72_000
    assert model_map.budget(200_000) == 0
    assert model_map.MAX_MAP_CHARS == 96_000 + 96_000


def test_two_models_with_one_name_get_numbered_in_object_order() -> None:
    graph = PlanGraph(
        models=[
            PlanModelRow(object=B, name="Plan", version="v2"),
            PlanModelRow(object=A, name="Plan", version="v1"),
        ],
        items=[_item(1, A, "M", "X"), _item(2, B, "M", "X")],
        reads=[],
    )
    got = model_map.render(graph)
    assert [(m.object, m.label) for m in got] == [(A, "Plan"), (B, "Plan (2)")]
    assert "Plan (2) / M / X" in got[1].entries
    assert model_map.resolve(graph, got[1], ["Plan (2) / M / X"]) == [f"{B}:li/00002"]


def test_resolve_a_module_to_its_line_items_and_a_line_item_to_its_ref() -> None:
    graph = _comp()
    (found,) = model_map.render(graph)
    got = model_map.resolve(
        graph,
        found,
        [
            "Comp Model / CALC Commission / Rate",
            "Comp Model / CALC Commission",
            "Comp Model / DAT Sales / Credit Total",
        ],
    )
    assert got == [f"{A}:li/{n:05d}" for n in (4, 3, 5, 2)]  # once each, given order


def test_entry_is_exact_or_a_module_line_copied_with_its_suffix() -> None:
    (found,) = model_map.render(_comp())
    assert (
        model_map.entry(found, " Comp Model / DAT Sales ") == "Comp Model / DAT Sales"
    )
    copied = "Comp Model / DAT Sales (Reps, Time)"
    assert model_map.entry(found, copied) == "Comp Model / DAT Sales"
    assert model_map.entry(found, "Comp Model / DAT Sales / Rate") is None
    assert model_map.entry(found, "Comp Model / Invented") is None
    assert model_map.entry(found, "Comp Model / Invented (Time)") is None
    assert linker.entry(found, copied) == "Comp Model / DAT Sales"  # the Linker's check
    item = "Comp Model / CALC Commission / Rate"
    assert model_map.entry(found, "Comp Model / CALC Commission (Reps) / Rate") == item
    assert model_map.entry(found, "Comp Model / CALC Commission (Reps) / Nope") is None


def test_a_term_is_kept_only_in_the_models_own_words() -> None:
    graph = PlanGraph(
        models=[*_comp().models, PlanModelRow(object=B, name="Capex", version="v3")],
        items=[*_comp().items, _item(9, B, "DAT Assets", "Net Book Value")],
        reads=[],
    )
    vocab = model_map.vocabulary(graph, A)
    assert {"commission", "credit", "credits", "deal", "basis"} <= vocab
    assert "value" not in vocab  # another model's word
    kept, dropped = model_map.kept_terms(
        ["Credit total", "net book value", "rate"], vocab
    )
    assert (kept, dropped) == (["credit", "total", "rate"], 3)
    assert model_map.kept_terms(["value"], model_map.vocabulary(graph, B)) == (
        ["value"],
        0,
    )


# The local scale (ADR 0016 §Planning, 19 Nov): 7 models, 367 modules, 3,158 line items,
# the largest 1,088; line-item names average 14 characters. Module names (16) and model
# names (12) are assumed.
_LOCAL = [(1088, 126), (580, 67), (580, 67), (580, 67), (327, 38), (2, 1), (1, 1)]


def _local() -> PlanGraph:
    models: list[PlanModelRow] = []
    items: list[PlanItemRow] = []
    for k, (n, mods) in enumerate(_LOCAL):
        obj = f"w1/m{k}"
        models.append(PlanModelRow(object=obj, name=f"IQ Model {k:03d}", version="v1"))
        items += [
            _item(
                len(items) + 1,
                obj,
                f"CALC {i % mods:03d} Module",
                f"Line Item {i:04d}",
                formula="Basis * Rate",
            )
            for i in range(n)
        ]
    return PlanGraph(models=models, items=items, reads=[])


def test_the_local_scale_fits_the_budget_with_every_model_at_names_or_better() -> None:
    graph = _local()
    assert len(graph.items) == 3_158
    assert len({(it.object, it.module) for it in graph.items}) == 367
    got = model_map.render(graph)
    assert sum(len(m.text) for m in got) <= model_map.PLAN_MAP_CHARS
    tiers = [m.tier for m in got]
    assert "modules" not in tiers  # at 64K the 1,088-item model fell to `modules`
    assert tiers[4:] == ["full"] * 3
    for m in got:
        assert model_map.resolve(graph, m, sorted(m.entries))


_names = (
    st.text(alphabet="abcdefg XY%", min_size=1, max_size=12).map(str.strip).filter(bool)
)


@settings(max_examples=60, deadline=None)
@given(
    rows=st.lists(
        st.tuples(st.sampled_from([A, B, "w1/mc"]), _names, _names),
        min_size=1,
        max_size=40,
    ),
    total=st.integers(min_value=0, max_value=3_000),
)
def test_maps_stay_in_the_budget_and_every_entry_resolves(
    rows: list[tuple[str, str, str]], total: int
) -> None:
    items = [_item(i, obj, mod, name) for i, (obj, mod, name) in enumerate(rows, 1)]
    models = [PlanModelRow(object=o, name="Same", version="v") for o in (A, B, "w1/mc")]
    graph = PlanGraph(models=models, items=items, reads=[])
    got = model_map.render(graph, total)
    assert sum(len(m.text) for m in got) <= total
    held = {it.ref for it in items}
    for m in got:
        assert isinstance(m, SystemMap)
        for e in m.entries:
            assert model_map.entry(m, e) == e
            assert set(model_map.resolve(graph, m, [e])) <= held
            assert model_map.resolve(graph, m, [e])
