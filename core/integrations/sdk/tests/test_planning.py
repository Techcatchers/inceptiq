"""Planning nodes' typed attrs (ADR 0006 §2). Synthetic names only."""

from datetime import UTC, datetime

import pytest
from pydantic import JsonValue

from inceptiq_sdk import Edge, Node, NodeRef, PluginContractError, Provenance
from inceptiq_sdk.planning import (
    ActionAttrs,
    LineItemAttrs,
    ListAttrs,
    ReadAttrs,
    check,
    check_edge,
)

SEEN = Provenance(
    source_system="planner",
    source_ref="w1/m1",
    source_version="2026-11-10T14:03:00Z",
    observed_at=datetime(2026, 11, 12, tzinfo=UTC),
)


def node(kind: str, attrs: dict[str, JsonValue]) -> Node:
    return Node(
        kind=kind, ref=f"w1/m1:{kind}/1", name="X", attrs=attrs, provenance=SEEN
    )


def test_each_planning_kind_round_trips_its_attrs() -> None:
    line_item = LineItemAttrs(
        module="CALC Pay", formula="Rate * Base", format="NUMBER", applies_to=["Reps"]
    )
    listed = ListAttrs(item_count=20, properties=[{"name": "Team"}])  # type: ignore[list-item]
    action = ActionAttrs(action_type="import", subtype="MODULE_DATA")
    for kind, attrs in (("line_item", line_item), ("list", listed), ("action", action)):
        assert check(node(kind, attrs.model_dump(mode="json"))) == attrs


def test_kinds_without_typed_attrs_pass_as_they_are() -> None:
    assert check(node("model", {"anything": 1})) is None
    assert check(node("function", {})) is None


@pytest.mark.parametrize(
    ("kind", "attrs", "field"),
    [
        ("line_item", {"format": "NUMBER", "formula": "Base * 2"}, "module"),
        (
            "line_item",
            {"module": "M", "formula": "Base * 2"},
            "format",
        ),  # format required
        (
            "line_item",
            {"module": "M", "format": "NUMBER"},
            "formula",
        ),  # formula required
        ("list", {"item_count": "many"}, "item_count"),
        ("action", {"action_type": "delete"}, "action_type"),
        ("line_item", {"module": "M", "format": "N", "formula": None, "x": 1}, "x"),
    ],
)
def test_bad_attrs_name_the_field_never_the_value(
    kind: str, attrs: dict[str, JsonValue], field: str
) -> None:
    with pytest.raises(PluginContractError, match=f"attrs: {field}") as exc:
        check(node(kind, attrs))
    assert "Base * 2" not in str(exc.value)
    assert "many" not in str(exc.value)


def test_read_attrs_dump_only_what_was_set() -> None:
    found = ReadAttrs(roles=["lookup"], heuristic=True)
    assert found.model_dump(exclude_defaults=True) == {
        "roles": ["lookup"],
        "heuristic": True,
    }
    assert ReadAttrs.model_validate({"via": "referenced_by"}).roles == []


def edge(kind: str, attrs: dict[str, JsonValue]) -> Edge:
    return Edge(
        kind=kind,  # type: ignore[arg-type]
        src=NodeRef(system="planner", ref="w1/m1:line_item/1"),
        dst=NodeRef(system="planner", ref="w1/m1:line_item/2"),
        attrs=attrs,
        provenance=SEEN,
    )


def test_a_planning_reads_edge_carries_read_attrs() -> None:
    assert check_edge(edge("reads", {"roles": ["lookup"]}), "line_item") == ReadAttrs(
        roles=["lookup"]
    )
    with pytest.raises(PluginContractError, match="attrs: roles") as exc:
        check_edge(
            edge("reads", {"roles": ["guess"], "items": ["DL-4471"]}), "line_item"
        )
    assert "DL-4471" not in str(exc.value)


def test_other_edges_pass_as_they_are() -> None:
    assert check_edge(edge("reads", {"anything": 1}), "function") is None
    assert check_edge(edge("contains", {"anything": 1}), "module") is None
