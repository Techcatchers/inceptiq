"""Table nodes, row queries and cells (ADR 0013 §6 and §8)."""

from datetime import UTC, date, datetime, time
from decimal import Decimal

import pytest
from hypothesis import given
from hypothesis import strategies as st
from pydantic import JsonValue, ValidationError

from inceptiq_sdk import Node, PluginContractError, Provenance, QueryRefused
from inceptiq_sdk.tables import (
    MAX_ROWS,
    MAX_TEXT,
    ColumnType,
    Filter,
    RowQuery,
    Rows,
    TableAttrs,
    bind,
    cell,
    check,
    split_ref,
    table_version,
)

SEEN = Provenance(
    source_system="db",
    source_ref="main.invoice",
    source_version="v1",
    observed_at=datetime(2026, 11, 15, tzinfo=UTC),
)
NAME: dict[str, JsonValue] = {
    "name": "name",
    "type": "str",
    "db_type": "TEXT",
    "nullable": False,
}
ATTRS: dict[str, JsonValue] = {
    "schema": "main",
    "name": "tab Sales.Invoice",
    "view": False,
    "comment": None,
    "rows_estimate": 3,
    "primary_key": ["name"],
    "columns": [
        NAME,
        {
            "name": "status",
            "type": "str",
            "db_type": "TEXT",
            "nullable": True,
            "values": ["paid", "on_account"],
        },
        {
            "name": "customer",
            "type": "str",
            "db_type": "TEXT",
            "nullable": True,
            "references": {"table": "main.customer", "column": "name"},
        },
    ],
    "sample": [{"name": "SI-1", "status": "paid", "customer": None}],
}
COL: JsonValue = {"table": "main.invoice", "column": "total"}


def node(kind: str, attrs: dict[str, JsonValue]) -> Node:
    return Node(
        kind=kind, ref="main.invoice", name="invoice", attrs=attrs, provenance=SEEN
    )


def test_a_table_node_round_trips_and_names_its_schema() -> None:
    attrs = check(node("table", ATTRS))
    assert isinstance(attrs, TableAttrs)
    assert attrs.ref == "main.tab Sales.Invoice"
    assert attrs.model_dump(mode="json") == TableAttrs.model_validate(ATTRS).model_dump(
        mode="json"
    )
    assert attrs.model_dump(mode="json")["schema"] == "main"
    assert check(node("issue", {})) is None
    assert len(table_version(attrs)) == 64


@pytest.mark.parametrize(
    ("change", "field"),
    [
        ({"sample": [{"a": 1}] * 6}, "sample"),
        ({"columns": [NAME] * 201}, "columns"),
        ({"comment": "x" * 301}, "comment"),
        ({"sample": [{"amount": 1.5}]}, "sample"),  # never a float
        ({"columns": [NAME | {"values": ["v"] * 21}]}, "values"),
    ],
)
def test_bad_attrs_name_the_field_never_the_value(
    change: dict[str, JsonValue], field: str
) -> None:
    with pytest.raises(PluginContractError, match=field) as caught:
        check(node("table", ATTRS | change))
    assert "SI-1" not in str(caught.value)


def test_a_query_is_capped() -> None:
    query: dict[str, JsonValue] = {
        "table": "main.invoice",
        "columns": [COL],
        "limit": MAX_ROWS,
    }
    assert RowQuery.model_validate(query).limit == MAX_ROWS
    bads: list[dict[str, object]] = [
        {"limit": MAX_ROWS + 1},
        {"limit": 0},
        {"columns": []},
        {"columns": [COL] * 51},
        {"joins": [{"column": COL, "to": COL}] * 4},
        {"where": [{"column": COL, "op": "is_null"}] * 11},
    ]
    for bad in bads:
        with pytest.raises(ValidationError):
            RowQuery.model_validate(query | bad)


@pytest.mark.parametrize(
    ("op", "value", "ok"),
    [
        ("eq", 1, True),
        ("eq", None, False),
        ("eq", [1], False),
        ("in", [1, 2], True),
        ("in", [], False),
        ("in", list(range(51)), False),
        ("in", 1, False),
        ("is_null", None, True),
        ("not_null", 1, False),
    ],
)
def test_a_filters_value_fits_its_op(op: str, value: JsonValue, ok: bool) -> None:
    raw = {"column": COL, "op": op, "value": value}
    if ok:
        assert Filter.model_validate(raw).op == op
    else:
        with pytest.raises(ValidationError):
            Filter.model_validate(raw)


def test_rows_are_capped_and_fit_their_columns() -> None:
    columns = [{"table": "main.invoice", "column": "total", "type": "decimal"}]
    Rows.model_validate(
        {"columns": columns, "rows": [["1.50"]], "truncated": False, "provenance": SEEN}
    )
    for rows in ([["1"]] * (MAX_ROWS + 1), [["1", "2"]], [[1.5]]):
        with pytest.raises(ValidationError):
            Rows.model_validate(
                {
                    "columns": columns,
                    "rows": rows,
                    "truncated": True,
                    "provenance": SEEN,
                }
            )


def test_cells_carry_no_float() -> None:
    assert cell(Decimal("2400.10")) == "2400.10"
    assert cell(Decimal("1E+3")) == "1000"
    assert cell(0.1) == "0.1"
    assert cell(date(2026, 1, 2)) == "2026-01-02"
    assert cell(datetime(2026, 1, 2, 3, 4, tzinfo=UTC)) == "2026-01-02T03:04:00+00:00"
    assert cell(time(3, 4)) == "03:04:00"
    assert cell(True) is True
    assert cell(7) == 7
    assert cell("x" * (MAX_TEXT + 5)) == "x" * MAX_TEXT
    assert cell(b"ab") == "b'ab'"


NUMBERS = st.floats(allow_nan=False, allow_infinity=False) | st.decimals(
    allow_nan=False, allow_infinity=False
)


@given(NUMBERS)
def test_a_number_always_arrives_as_text_that_parses_back(
    number: float | Decimal,
) -> None:
    text = cell(number)
    assert isinstance(text, str)
    expected = Decimal(repr(number)) if isinstance(number, float) else number
    assert Decimal(text) == expected


@pytest.mark.parametrize(
    ("value", "kind", "bound"),
    [
        ("paid", ColumnType.STR, "paid"),
        (5, ColumnType.INT, 5),
        (5, ColumnType.DECIMAL, Decimal(5)),
        ("2.50", ColumnType.DECIMAL, Decimal("2.50")),
        ("2026-01-02", ColumnType.DATE, date(2026, 1, 2)),
        ("2026-01-02T03:04:00", ColumnType.DATETIME, datetime(2026, 1, 2, 3, 4)),  # noqa: DTZ001 - as stored
        (True, ColumnType.BOOL, True),
        (None, ColumnType.INT, None),
    ],
)
def test_bind_gives_each_value_its_columns_type(
    value: bool | int | str | None, kind: ColumnType, bound: object
) -> None:
    assert bind(value, kind) == bound


@pytest.mark.parametrize(
    ("value", "kind"),
    [
        (True, ColumnType.INT),
        (1, ColumnType.BOOL),
        ("5", ColumnType.INT),
        (5, ColumnType.STR),
        ("not a date", ColumnType.DATE),
        ("abc", ColumnType.DECIMAL),
        ("x", ColumnType.OTHER),
    ],
)
def test_bind_refuses_a_value_of_another_type(
    value: bool | int | str, kind: ColumnType
) -> None:
    with pytest.raises(ValueError):  # noqa: PT011 - the facade maps any to invalid_query
        bind(value, kind)


def test_a_ref_splits_at_its_first_dot() -> None:
    assert split_ref("main.tab Sales.Invoice") == ("main", "tab Sales.Invoice")
    for bad in ("invoice", ".invoice", "main."):
        with pytest.raises(QueryRefused):
            split_ref(bad)
