"""ADR 0012 §3a, §4: the k = 3 invariants on a cell and the matrix, and a connected
database's record query in ADR 0013's shape."""

from typing import Any

import pytest
from pydantic import ValidationError

from core.agents.protolab.schemas import Cell, K, Matrix, RecordQuery, agreement
from core.agents.protolab.structure import Filter

CELL: dict[str, Any] = {
    "scenario": "S1",
    "system": "code",
    "as_is": {"pay": 1},
    "to_be": {"pay": 2},
    "trace": {},
}


def test_agreement_follows_the_votes() -> None:
    assert [agreement(v) for v in range(1, K + 1)] == ["disagree", "majority", "agreed"]
    assert Cell.model_validate(CELL | {"agreement": "majority", "votes": 2})
    with pytest.raises(ValidationError, match="2 of 3 votes is majority"):
        Cell.model_validate(CELL | {"agreement": "agreed", "votes": 2})
    for votes in (0, K + 1):
        with pytest.raises(ValidationError):
            Cell.model_validate(CELL | {"agreement": "agreed", "votes": votes})


def test_a_matrix_holds_each_cell_once() -> None:
    cell = CELL | {"agreement": "agreed", "votes": 3}
    other = cell | {"system": "plan"}
    assert Matrix.model_validate({"systems": [], "cells": [cell, other]})
    with pytest.raises(ValidationError, match="S1 x code"):
        Matrix.model_validate({"systems": [], "cells": [cell, other, cell]})


def test_a_record_query_names_columns_and_typed_filters() -> None:
    amount = {"table": "deals", "column": "amount"}
    query = RecordQuery.model_validate({
        "table_map": {"amount_cents": amount},
        "filters": {"S1": [
            {"column": amount, "op": "ge", "value": 100},
            {"column": amount, "op": "in", "value": [1, 2]},
            {"column": amount, "op": "is_null"},
        ]},
    })  # fmt: skip
    assert query.table_map["amount_cents"].column == "amount"
    eleven = [{"column": amount, "op": "is_null"}] * 11
    with pytest.raises(ValidationError):
        RecordQuery.model_validate({"table_map": {}, "filters": {"S1": eleven}})
    for bad in (
        {"op": "eq"},  # needs a value
        {"op": "in", "value": 1},  # needs a list
        {"op": "lt", "value": [1]},  # one value
        {"op": "not_null", "value": 1},  # none
        {"op": "like", "value": "a%"},  # not an op
    ):
        with pytest.raises(ValidationError):
            Filter.model_validate({"column": amount, **bad})
