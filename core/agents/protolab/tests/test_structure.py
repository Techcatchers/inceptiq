"""ADR 0012 §3 check 9: proposed structure is typed, points only at what was sent or
proposed, clashes with nothing, and the record schema and scenarios use it as
declared. And the money convention: an output that is money is ``int`` in
``<ISO 4217> cents``."""

from typing import Any

import pytest

from core.agents.protolab.figures import Sources, check_figures
from core.agents.protolab.output_checks import money_problems
from core.agents.protolab.structure_check import Known, structure_problems
from core.agents.protolab.tests.world import frame, frame_dict

PLAN = Known(
    models=frozenset({"ws/comp"}),
    modules=frozenset({"Payout"}),
    line_items=frozenset({"Payout.Rate"}),
    lists=frozenset({"Reps"}),
)
TABLES = Known(tables={"deal": frozenset({"id", "amount"})})


def framed(proposed: dict[str, Any], *extra: dict[str, Any], **changes: Any) -> Any:
    fields = [*frame_dict()["record_schema"]["fields"], *extra]
    return frame(
        record_schema={"entity": "deal", "fields": fields}, proposed=proposed, **changes
    )


def test_a_proposed_table_with_keys_and_a_foreign_key_passes() -> None:
    proposed = {"database": {
        "tables": [{"name": "deal_tier", "key": ["id"], "why": "Tiers", "decisions": ["D2"]}],
        "columns": [
            {"table": "deal_tier", "name": "id", "type": "integer", "why": "Key"},
            {"table": "deal_tier", "name": "deal_id", "type": "integer", "why": "Deal",
             "references": {"table": "deal", "column": "id"}},
            {"table": "deal_tier", "name": "tier", "type": "text", "why": "Tier"},
        ],
        "indexes": [{"table": "deal_tier", "columns": ["deal_id"], "why": "Lookups"}],
    }}  # fmt: skip
    field = {"name": "tier", "type": "str", "proposed": "deal_tier.tier"}
    assert structure_problems(framed(proposed, field), TABLES) == []


@pytest.mark.parametrize("ref", ["public.deal", "erp_demo.tabSales Invoice"])
def test_a_column_and_an_index_go_on_a_sent_table_by_its_ref(ref: str) -> None:
    """A connected table's ref has its schema, and the case and spaces its database
    gives it: a column on one was refused by its shape alone, so never proposed."""
    sent = Known(tables={ref: frozenset({"id"})})
    proposed = {"database": {
        "columns": [{"table": ref, "name": "tier", "type": "text", "why": "Tier"}],
        "indexes": [{"table": ref, "columns": ["id", "tier"], "why": "Lookups"}],
    }}  # fmt: skip
    field = {"name": "tier", "type": "str", "proposed": f"{ref}.tier"}
    assert structure_problems(framed(proposed, field), sent) == []


def test_an_index_on_a_table_nobody_sent_is_refused() -> None:
    proposed = {"database": {
        "indexes": [{"table": "public.nowhere", "columns": ["id"], "why": "Lost"}],
    }}  # fmt: skip
    assert structure_problems(framed(proposed), TABLES) == [
        "proposed index on public.nowhere: no column id"
    ]


def test_pointers_clashes_and_types_are_refused() -> None:
    proposed = {"database": {
        "tables": [{"name": "deal", "why": "Clash"}],
        "columns": [
            {"table": "nowhere", "name": "x", "type": "integer", "why": "No table"},
            {"table": "deal", "name": "amount", "type": "integer", "why": "Exists"},
            {"table": "deal", "name": "rep", "type": "integer", "why": "FK",
             "references": {"table": "rep", "column": "id"}},
            {"table": "deal", "name": "rep", "type": "integer", "why": "Twice"},
        ],
        "alter": [{"target": "invoice", "change": "Add a column", "why": "Not sent"}],
    }}  # fmt: skip
    field = {"name": "rep", "type": "date", "proposed": "deal.rep"}
    problems = structure_problems(framed(proposed, field), TABLES)
    for expected in (
        "proposed table deal already exists",
        "proposed column nowhere.x: no table nowhere",
        "proposed column deal.amount already exists",
        "proposed column deal.rep: rep.id doesn't exist",
        "ProposedColumn deal.rep is proposed twice",
        "alter names invoice, which wasn't sent",
        "field rep: its type doesn't fit deal.rep",
    ):
        assert expected in problems, problems


def test_planning_structure_follows_the_sent_model() -> None:
    proposed = {"planning": {
        "lists": [{"name": "Tiers", "why": "New"}],
        "line_items": [
            {"module": "Payout", "name": "Tier", "format": "list:Tiers",
             "dimensions": ["Reps"], "why": "Per rep"},
            {"module": "Payout", "name": "Rate", "format": "number", "why": "Clash"},
            {"module": "Ghost", "name": "Bonus", "format": "list:Nope",
             "dimensions": ["Nope"], "why": "Nowhere"},
        ],
        "modules": [{"model": "ws/other", "name": "Extra", "why": "No model"}],
    }}  # fmt: skip
    field = {"name": "tier", "type": "enum", "values": ["a"], "proposed": "Payout.Tier"}
    problems = structure_problems(framed(proposed, field), PLAN)
    assert "proposed line item Payout.Rate already exists" in problems
    assert "proposed line item Ghost.Bonus: no module Ghost" in problems
    assert "proposed line item Ghost.Bonus: no list for list:Nope" in problems
    assert "proposed line item Ghost.Bonus: no list Nope" in problems
    assert "proposed module Extra: no model ws/other" in problems
    assert not any("Payout.Tier" in p for p in problems)


def test_sets_name_proposed_fields_with_valid_values_only() -> None:
    proposed = {"database": {
        "tables": [{"name": "tiers", "why": "New"}],
        "columns": [{"table": "tiers", "name": "level", "type": "integer", "why": "Level"}],
    }}  # fmt: skip
    field = {"name": "level", "type": "int", "proposed": "tiers.level"}
    scenarios = frame_dict()["scenarios"]
    scenarios[0] |= {"sets": {"level": "high", "amount_cents": 3}}
    problems = structure_problems(framed(proposed, field, scenarios=scenarios), TABLES)
    assert "scenario S1: level isn't a valid int" in problems
    assert "scenario S1 sets amount_cents, which isn't proposed" in problems


def test_at_most_twenty_proposed_objects() -> None:
    lists = [{"name": f"L{i}", "why": "Many"} for i in range(21)]
    problems = structure_problems(framed({"planning": {"lists": lists}}), PLAN)
    assert "at most 20 proposed objects, not 21" in problems


def test_money_is_an_int_in_currency_cents() -> None:
    def outputs(*given: dict[str, str]) -> list[str]:
        return money_problems(frame(outputs=list(given)))

    assert outputs({"name": "pay_cents", "type": "int", "unit": "USD cents"}) == []
    assert outputs({"name": "leave", "type": "decimal", "unit": "days"}) == []
    assert outputs({"name": "stock", "type": "int", "unit": "units"}) == []
    for wrong in (
        {"name": "pay", "type": "decimal", "unit": "USD"},
        {"name": "pay", "type": "int", "unit": "dollars"},
        {"name": "pay_cents", "type": "int", "unit": "cents"},
        {"name": "price", "type": "decimal", "unit": "EUR"},
    ):
        assert len(outputs(wrong)) == 1, wrong


def test_check_8_reads_no_figure_in_a_sent_objects_id_or_name() -> None:
    """CR-1075 (0.7.4): 59 refusals on the digits of the model a proposed module goes in
    (``0a1b2c…/ABCD12E3…``, "… v3.4.1 June 2020 (2)"); a new name is still the frame's."""
    model = "0a1b2c3d4e5f46789a0b1c2d3e4f5061/ABCD12E345678901F23A4B5C6D7E8F90"
    label = "Demand and Supply Planning v3.4.1 June 2020 (2)"
    proposed = {"planning": {"modules": [
        {"model": model, "name": "KG Conversion", "why": "Kilograms for Europe"},
        {"model": label, "name": "Volumes 2027", "why": "Kilograms for Europe"},
    ]}}  # fmt: skip
    built = framed(proposed)
    names = {model, label}
    found = check_figures(
        built, Sources(request="Use kilograms in Europe"), names=names
    )
    assert not any("'s model" in p for p in found), found
    assert any("'s name" in p and "2027" in p for p in found), found  # its own
    assert any("'s model" in p for p in check_figures(built, Sources(request="")))
    field = {"name": "model", "type": "enum", "values": [label, "Demand Input"]}
    valued = framed({}, field)
    assert check_figures(valued, Sources(request=""), names=names) == []
    assert any(
        "model's values" in p for p in check_figures(valued, Sources(request=""))
    )
