"""What explains an inherited case's change (ADR 0015 §4, ``explained.py``), no model:
only this CR's request, decisions and questions; a signed param only when its value
differs and the trace uses it; a new param only when it moved a figure on that record,
so an unrelated cap step never explains a regression."""

import uuid
from datetime import UTC, datetime
from typing import Any

import pytest
from pydantic import JsonValue

from core.agents.protolab.schemas import Cell, Frame, Matrix, Traces
from core.agents.protolab.tests.world import frame_dict
from core.cr.coverage import Baseline, InheritedCase
from core.cr.prototype import explained, inherited
from core.db.cr_rows import ContractRow

AT = datetime(2026, 11, 18, 9, 0, tzinfo=UTC)
CENTS = 30_000_000
DEAL = {"amount_cents": CENTS, "credits_cents": 7_500_000}


def _contract(params: list[JsonValue]) -> ContractRow:
    return ContractRow(
        cr_id="CR-1042", version=2, org_id=uuid.uuid4(), fingerprint="f" * 64,
        simulation_id="SIM-0042", code_hash="0" * 64, behaviour={}, params=params,
        status="signed", conformance=None, conformance_at=None, created_at=AT,
        signed_at=AT,
    )  # fmt: skip


SIGNED = _contract([
    {"name": "rate", "value": 0.08, "source": {"request": "8%"}},
    {"name": "credit_basis", "value": "net", "source": {"decision": "D2"}},
])  # fmt: skip


def _frame(*params: dict[str, Any]) -> Frame:
    scenarios = [s | {"exercises": []} for s in frame_dict()["scenarios"]]
    return Frame.model_validate(frame_dict(params=list(params), scenarios=scenarios))


def _step(n: int, node: str, value: JsonValue, uses: list[JsonValue]) -> JsonValue:
    return {"step": n, "label": "x", "node": node, "value": value, "uses": uses}


def test_only_this_crs_own_say_that_changed_a_value_explains() -> None:
    framed = _frame(
        {"name": "rate", "value": 0.1, "source": {"request": "10%"}},  # changed: yes
        {"name": "credit_basis", "value": "net", "source": {"contract": "CR-1042 v2"}},
        {"name": "current_rate", "value": 0.06, "source": {"cite": "r", "lines": [1]}},
        {"name": "floor", "value": 1, "source": {"assumed": [1, 2]}},
        {"name": "cap", "value": 50_000, "source": {"request": "$50,000"}},  # new
    )
    found, fresh = explained.explains(framed, SIGNED, [])
    assert found == {"rate": "rate", "cap": "cap"}
    assert fresh == ["cap"]
    cited = _frame(
        {"name": "rate", "value": 0.07, "source": {"cite": "r", "lines": [1]}}
    )
    assert explained.explains(cited, SIGNED, []) == (
        {},
        [],
    )  # drifted code: not this CR
    unchanged = _frame({"name": "rate", "value": 0.08, "source": {"request": "8%"}})
    assert explained.explains(unchanged, SIGNED, []) == ({}, [])


def test_a_signed_param_that_changed_explains_where_the_trace_uses_it() -> None:
    trace = [
        _step(1, "amount_cents", CENTS, ["amount_cents"]),
        _step(2, "commission_cents", 3_000_000, [1, "rate"]),
    ]
    assert explained.explained_by({"rate": "rate"}, [], trace, DEAL) == ["rate"]
    assert explained.explained_by({"rate": "rate"}, [], trace[:1], DEAL) == []


def test_an_unrelated_cap_on_the_records_path_never_explains_a_regression() -> None:
    """The planted regression: the netting was lost, and the request only adds a cap
    no signed deal reaches. The cap step leaves the commission as it was."""
    gross = 2_400_000  # signed 1,800,000 net of credits: a regression
    trace = [
        _step(1, "amount_cents", CENTS, ["amount_cents"]),
        _step(2, "commission_cents", gross, [1, "rate"]),
        _step(3, "commission_cents", False, [2, "cap"]),  # over the cap? a flag
        _step(4, "commission_cents", gross, [2, "cap"]),  # capped: unchanged
    ]
    assert explained.explained_by({"cap": "cap"}, ["cap"], trace, DEAL) == []


def test_a_new_param_that_moved_the_records_figure_explains_it() -> None:
    trace = [
        _step(1, "commission_cents", 6_000_000, ["amount_cents", "rate"]),
        _step(2, "commission_cents", 5_000_000, [1, "cap"]),  # the cap cut it
    ]
    assert explained.explained_by({"cap": "cap"}, ["cap"], trace, DEAL) == ["cap"]
    # a step on the record's fields alone moves a figure too: net of credits
    net = [
        _step(1, "amount_cents", 22_500_000, ["amount_cents", "credits_cents", "basis"])
    ]
    assert explained.explained_by({"basis": "D3"}, ["basis"], net, DEAL) == ["D3"]
    same = [_step(1, "amount_cents", CENTS, ["amount_cents", "basis"])]
    assert explained.explained_by({"basis": "D3"}, ["basis"], same, DEAL) == []


def test_a_trace_that_isnt_one_explains_nothing() -> None:
    assert explained.explained_by({"rate": "rate"}, [], "not a trace", DEAL) == []


def test_an_open_question_or_a_flag_from_a_quote_explains_nothing() -> None:
    framed = _frame(
        {"name": "credit_basis", "value": "gross",
         "source": {"question": "D2", "by_option": {"net": "net", "gross": "gross"}}},
        {"name": "netting", "value": False, "source": {"request": "10%"}},
    )  # fmt: skip
    assert explained.explains(framed, SIGNED, []) == ({}, [])


GROSS = 2_400_000
"""The planted regression's to-be: 8% of the gross. Signed: 1,800,000, net of credits."""
MERGED = [  # one step folds the rate and the cap together: it "moves" the figure
    _step(1, "commission_cents", GROSS, ["amount_cents", "rate", "cap"]),
]
HEADROOM = [  # a headroom step's figure differs from the pay it uses
    _step(1, "amount_cents", CENTS, ["amount_cents"]),
    _step(2, "commission_cents", GROSS, [1, "rate"]),
    _step(3, "commission_cents", 5_000_000 - GROSS, [2, "cap"]),
]


@pytest.mark.parametrize("trace", [MERGED, HEADROOM], ids=["merged", "headroom"])
def test_a_trace_alone_can_read_a_cap_as_moving(trace: list[JsonValue]) -> None:
    """Why ``compare`` checks the as-is first: the trace heuristic is fooled here."""
    assert explained.explained_by({"cap": "cap"}, ["cap"], trace, DEAL) == ["cap"]


def _cell(as_is: int, to_be: int, trace: list[JsonValue]) -> Cell:
    return Cell(
        scenario="I-01", system="code:acme/comp", agreement="agreed", votes=3,
        as_is={"commission_cents": as_is}, to_be={"commission_cents": to_be},
        trace=Traces(to_be=trace),
    )  # fmt: skip


@pytest.mark.parametrize("trace", [MERGED, HEADROOM], ids=["merged", "headroom"])
def test_a_case_todays_code_already_gives_reads_unexplained(
    trace: list[JsonValue],
) -> None:
    case = InheritedCase(
        id="I-01", signed_id="S2", expected={"commission_cents": 1_800_000}
    )
    entry = Baseline(
        cr="CR-1042", version=2, system="code:acme/comp", refs=[], closed_at=AT,
        scenarios=[case], explains={"cap": "cap"}, fresh=["cap"],
    )  # fmt: skip
    matrix = Matrix(systems=[], cells=[_cell(GROSS, GROSS, trace)])
    ((got,),) = [
        e.scenarios for e in inherited.compare([entry], matrix, {"I-01": DEAL})
    ]
    assert (got.result, got.explained_by) == ("changed", [])  # a possible regression
    moved = Matrix(systems=[], cells=[_cell(1_800_000, GROSS, trace)])
    ((again,),) = [
        e.scenarios for e in inherited.compare([entry], moved, {"I-01": DEAL})
    ]
    assert again.explained_by == ["cap"]  # this CR changed today's figure
