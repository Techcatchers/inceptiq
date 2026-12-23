"""The change flow (ADR 0012 §3c, G9), derived by code from the canonical run's traces:
its shape, the dry run's today and after strings (money from integer cents, exactly),
and ``flow_valid`` (every trace node in the graph, every node reachable)."""

from hypothesis import given
from hypothesis import strategies as st
from pydantic import JsonValue

from core.agents.protolab.output_checks import unit_in
from core.agents.protolab.schemas import (
    Execution,
    Frame,
    Matrix,
    OutputSpec,
    Run,
    RunCell,
    RunLogic,
    Scalar,
    StoredRecord,
    SystemRef,
)
from core.agents.protolab.structure import SourceSlice
from core.agents.protolab.tests.world import REF, SLICE, SYSTEM, frame, logic
from core.cr import flow
from core.cr.conformance import Pinned

HASH = "0" * 64
AS_IS: list[JsonValue] = [
    {"step": 1, "label": "Deal amount", "node": "amount_cents", "value": 10_000_000,
     "uses": ["amount_cents"]},
    {"step": 2, "label": "Commission at today's rate", "node": REF, "value": 600_000,
     "uses": [1, "current_rate"]},
]  # fmt: skip
TO_BE: list[JsonValue] = [
    {"step": 1, "label": "Amount the rate applies to", "node": "amount_cents",
     "value": 8_000_000, "uses": ["amount_cents", "credits_cents", "credit_basis"]},
    {"step": 2, "label": "Commission", "node": "commission_cents", "value": 640_000,
     "uses": [1, "rate"]},
]  # fmt: skip


def pinned(
    as_is: list[JsonValue] | None = None, to_be: list[JsonValue] | None = None
) -> Pinned:
    f = frame()
    f = f.model_copy(update={"scenarios": [s for s in f.scenarios if s.id == "S2"]})
    source = SourceSlice(
        ref=REF,
        path=SLICE.path,
        start_line=SLICE.start_line,
        text="\n".join(SLICE.lines),
    )
    system = SYSTEM.ref.model_copy(update={"sources": [source]})
    cell = RunCell(
        scenario="S2",
        system=system.id,
        as_is=Execution(outputs={"commission_cents": 600_000}, trace=as_is or AS_IS),
        to_be=Execution(outputs={"commission_cents": 640_000}, trace=to_be or TO_BE),
    )
    run = Run(
        model="workhorse",
        ok=True,
        code_hash=HASH,
        logic=[RunLogic(logic=logic(), code_hash=HASH)],
        cells=[cell],
    )
    records = {
        str(r["id"]): StoredRecord(id=str(r["id"]), source="generated", values=r)
        for r in f.records or []
    }
    matrix = Matrix(systems=[system], cells=[])
    return Pinned(
        frame=f, matrix=matrix, runs=[run], picks={system.id: 0}, records=records
    )


def test_the_graph_is_the_traces() -> None:
    p = pinned()
    got = flow.derive(p)
    nodes = {n.id: n for n in got.nodes}
    assert set(nodes) == {
        "request", "amount_cents", "credits_cents", "credit_basis", "current_rate",
        "rate", REF, "commission_cents",
    }  # fmt: skip
    fn = nodes[REF]
    assert (fn.kind, fn.column, fn.system_id) == ("logic", 2, SYSTEM.ref.id)
    assert (fn.system, fn.object, fn.change) == (
        "acme/comp · commission.py",
        "compute",
        "changed",  # its system's logic changes
    )
    assert (nodes["commission_cents"].column, nodes["commission_cents"].system_id) == (
        4,
        None,
    )
    assert nodes["amount_cents"].label == "Amount the rate applies to"  # the to-be's
    assert nodes["amount_cents"].shape == "Money (USD)"
    assert nodes["amount_cents"].system == "Record field"  # never the entity's words
    assert nodes["rate"].system == "Parameter"
    assert nodes["commission_cents"].shape == "Money (USD)"
    assert nodes["credits_cents"].change is None
    edges = {(e.source, e.target): e.new for e in got.edges}
    assert edges[("current_rate", REF)] is False  # today's path
    assert edges[("credits_cents", "amount_cents")] is True  # only the change adds it
    assert edges[("amount_cents", "commission_cents")] is True
    assert ("request", REF) not in edges  # the traces already reach it
    rows = [(n.column, n.row) for n in got.nodes]
    assert len(rows) == len(set(rows))
    assert (nodes["request"].row, nodes["amount_cents"].row) == (1, 2)
    assert nodes[REF].row == nodes["commission_cents"].row == 2  # beside amount_cents
    assert flow.problems(got, p) == []


def test_a_trace_ending_on_its_line_item_feeds_the_output() -> None:
    """A planning trace's last step is the line item, never the output: the output is
    fed from it, so it's reachable (``flow_valid``)."""
    ends_on_item: list[JsonValue] = [
        TO_BE[0],
        {"step": 2, "label": "Commission", "node": REF, "value": 640_000,
         "uses": [1, "rate"]},
    ]  # fmt: skip
    p = pinned(as_is=AS_IS, to_be=ends_on_item)
    got = flow.derive(p)
    edges = {(e.source, e.target): e.new for e in got.edges}
    assert edges[(REF, "commission_cents")] is False  # today's trace ends there too
    assert flow.problems(got, p) == []


def test_the_dry_run_formats_run_values_as_the_outputs() -> None:
    (scenario,) = flow.derive(pinned()).steps
    assert scenario.scenario == "S2"
    assert [(s.node, s.today, s.after) for s in scenario.steps] == [
        ("amount_cents", "$100,000.00", "$80,000.00"),
        (REF, "600000", flow.NOT_COMPUTED),
        ("commission_cents", "$6,000.00", "$6,400.00"),
    ]


def test_the_edge_wire_shape_is_from_and_to() -> None:
    edge = flow.derive(pinned()).edges[0].model_dump(by_alias=True)
    assert set(edge) == {"from", "to", "new"}


def test_flow_valid_refuses_an_unknown_node_and_an_unreachable_one() -> None:
    stray: list[JsonValue] = [
        {"step": 1, "label": "Amount", "node": "mystery", "value": 1, "uses": []}
    ]
    p = pinned(as_is=stray, to_be=stray)  # no trace reaches the output
    found = flow.problems(flow.derive(p), p)
    assert "trace node mystery isn't in the flow" in found
    assert "commission_cents isn't reachable from the request" in found


@given(st.integers(min_value=-(10**15), max_value=10**15))
def test_money_is_exact(cents: int) -> None:
    text = flow.money(cents, "CHF")
    sign, rest = ("-", text[5:]) if cents < 0 else ("", text[4:])
    assert text.startswith(f"{sign}CHF ")
    whole, part = rest.replace(",", "").split(".")
    assert (-1 if sign else 1) * (int(whole) * 100 + int(part)) == cents


def test_money_reads_as_the_web_shows_it() -> None:
    assert flow.money(406_600, "USD") == "$4,066.00"
    assert flow.money(-21_400, "USD") == "-$214.00"
    assert flow.money(406_600, "INR") == "₹4,066.00"
    assert flow.money(-21_400, "XXX") == "-214.00"  # no currency stated: no symbol


def test_money_in_each_records_own_currency_reads_its_code_per_call() -> None:
    """0.6.5, CR-1055: an entity in EUR shows euros, one in INR rupees."""
    spec = OutputSpec(name="cash", type="int", unit="XXX cents", currency="ccy")
    assert unit_in(spec, {"cash": 100, "ccy": "EUR"}) == "EUR cents"
    assert unit_in(spec, {"cash": 100, "ccy": "eur"}) == "XXX cents"  # no code
    assert unit_in(spec, None) == "XXX cents"
    plain = OutputSpec(name="pay", type="int", unit="GBP cents")
    assert unit_in(plain, {"pay": 1}) == "GBP cents"
    assert flow.money(5, "EUR") == "€0.05"
    assert flow.money(100_000_000, "GBP") == "£1,000,000.00"
    assert flow.money(-123_456, "CHF") == "-CHF 1,234.56"


def test_shown_formats_only_integer_cents_as_money() -> None:
    assert flow.shown(1_800_000, "USD cents") == "$18,000.00"
    assert flow.shown(-5, "EUR cents") == "-€0.05"
    assert flow.shown(0.5, "USD cents") == "0.5"  # not integer cents: as given
    assert flow.shown(True, "USD cents") == "Yes"
    assert flow.shown(None, None) == "Empty"
    assert flow.shown("net", None) == "net"


def test_no_edge_points_at_a_node_the_graph_lacks() -> None:
    stray: list[JsonValue] = [
        {"step": 1, "label": "Amount", "node": "amount_cents", "value": 1, "uses": []},
        {"step": 2, "label": "Odd", "node": "mystery", "value": 1, "uses": [1]},
    ]
    got = flow.derive(pinned(to_be=stray))
    ids = {n.id for n in got.nodes}
    assert all(e.source in ids and e.target in ids for e in got.edges)


def test_shape_reads_money_and_keeps_other_units() -> None:
    assert flow._shape("int", "EUR cents") == "Money (EUR)"  # pyright: ignore[reportPrivateUsage]
    assert flow._shape("int", "XXX cents") == "Money (currency not stated)"  # pyright: ignore[reportPrivateUsage]
    each = flow._shape("int", "XXX cents", "ccy")  # pyright: ignore[reportPrivateUsage]
    assert each == "Money (each record's currency)"
    assert flow._shape("decimal", "%") == "Decimal, %"  # pyright: ignore[reportPrivateUsage]
    assert flow._shape("bool", None) == "Yes or no"  # pyright: ignore[reportPrivateUsage]


# CR-1048's shape (synthetic): one planning model's balance sheet, three totals as the
# outputs, and a balance check only the change computes.
PLAN = SystemRef(id="plan:ws/bs", label="IQ Revenue Plan", kind="planning", commit="r1")
ITEMS = ("Current Assets", "Total Assets", "Total Liabilities", "Total Equity", "Check")
CUR, TA, TL, TE, CHECK = (f"ws/bs:BS01#{i}" for i in ITEMS)
TOTALS = ("total_assets_cents", "total_liabilities_cents", "total_equity_cents")
FIELDS = ("cash_cents", "receivables_cents", "payables_cents", "capital_cents")


def _bs_step(n: int, node: str, uses: list[str | int]) -> JsonValue:
    return {"step": n, "label": node.rsplit("#", 1)[-1], "node": node, "value": n,
            "uses": list[JsonValue](uses)}  # fmt: skip


BS_TODAY = [
    _bs_step(1, CUR, ["cash_cents", "receivables_cents"]),
    _bs_step(2, TA, [1]),
    _bs_step(3, TL, ["payables_cents"]),
    _bs_step(4, TE, ["capital_cents"]),
    _bs_step(5, TOTALS[0], [2]),
    _bs_step(6, TOTALS[1], [3]),
    _bs_step(7, TOTALS[2], [4]),
]
BS_AFTER = [
    *BS_TODAY,
    _bs_step(8, "tolerance_cents", ["tolerance_cents"]),
    _bs_step(9, CHECK, [2, 3, 4, 8]),
    _bs_step(10, "balanced", [9]),
]


def balance_sheet(*, s2_today: list[JsonValue] | None = None) -> Pinned:
    """S1 runs both traces; S2 (when given) runs ``s2_today`` as its as-is."""
    cents = {"type": "int", "unit": "USD cents"}
    f = Frame.model_validate({
        "record_schema": {
            "entity": "Entity balance sheet for a reporting period",
            "fields": [{"name": n, **cents} for n in FIELDS],
        },
        "outputs": [*({"name": n, **cents} for n in TOTALS),
                    {"name": "balanced", "type": "bool"}],
        "params": [{"name": "tolerance_cents", "value": 0,
                    "source": {"request": "balanced"}}],
        "records": [{"id": "BS-1", **dict.fromkeys(FIELDS, 1)}],
        "scenarios": [{"id": s, "kind": "normal", "title": s, "record_id": "BS-1",
                       "exercises": []} for s in ("S1", "S2")],
        "statement": "Flag an entity whose balance sheet doesn't balance.",
        "cites": [],
    })  # fmt: skip
    sources = [
        SourceSlice(ref=r, path=f"BS01 / {i}", start_line=1, text="")
        for r, i in zip((CUR, TA, TL, TE, CHECK), ITEMS, strict=True)
    ]
    system = PLAN.model_copy(update={"sources": sources})
    ends: dict[str, Scalar] = dict.fromkeys(TOTALS, 1)

    def cell(scenario: str, today: list[JsonValue]) -> RunCell:
        return RunCell(
            scenario=scenario,
            system=PLAN.id,
            as_is=Execution(outputs=ends, trace=list[JsonValue](today)),
            to_be=Execution(outputs={**ends, "balanced": True}, trace=BS_AFTER),
        )

    cells = [cell("S1", BS_TODAY)]
    if s2_today is not None:
        cells.append(cell("S2", s2_today))
    run = Run(
        model="workhorse",
        ok=True,
        code_hash=HASH,
        logic=[RunLogic(logic=logic(system=PLAN.id), code_hash=HASH)],
        cells=cells,
    )
    matrix = Matrix(systems=[system], cells=[])
    return Pinned(frame=f, matrix=matrix, runs=[run], picks={system.id: 0}, records={})


def test_each_output_sits_on_its_feeders_row() -> None:
    """CR-1048: Total assets beside the Total Assets line item, and so on, instead
    of the outputs stacked from row 1; a taken row moves a node down to a free one."""
    p = balance_sheet()
    got = flow.derive(p)
    row = {n.id: n.row for n in got.nodes}
    assert [row[o] for o in TOTALS] == [row[TA], row[TL], row[TE]] == [4, 5, 6]
    assert row["request"] == 1
    assert row[CHECK] == 7  # its first feeder's row (Total Assets, 4) is taken
    assert row["balanced"] == row[CHECK]
    places = [(n.column, n.row) for n in got.nodes]
    assert len(places) == len(set(places))
    assert flow.problems(got, p) == []


def test_a_node_today_never_reaches_is_new_never_changed() -> None:
    got = flow.derive(balance_sheet())
    nodes = {n.id: n for n in got.nodes}
    edges = {(e.source, e.target): e.new for e in got.edges}
    assert edges[("request", "tolerance_cents")] is True  # a new node's path is new
    assert nodes[CHECK].change == "new"  # a target system's line item, all not computed
    assert nodes["tolerance_cents"].change == "new"  # a parameter only the change reads
    assert nodes["balanced"].change == "new"  # an output today doesn't give
    assert nodes[TA].change == "changed"  # its system's logic changes, and it has today
    assert nodes["cash_cents"].change is None  # no step: never new by the rule


def test_one_scenarios_not_computed_stays_as_given() -> None:
    no_equity = [s for s in BS_TODAY if s not in (BS_TODAY[3], BS_TODAY[6])]
    got = flow.derive(balance_sheet(s2_today=no_equity))
    nodes = {n.id: n for n in got.nodes}
    assert nodes[TE].change == "changed"  # S1 computes it today
    s2 = next(d for d in got.steps if d.scenario == "S2")
    assert next(s.today for s in s2.steps if s.node == TE) == flow.NOT_COMPUTED
