"""0.7.0's eval cases offline (CR-1063): the rounding set loads, and its first case,
``rounding-days-of-cover``, run through the simulate job's own pipeline on scripted
replies (an ideal frame and logic) and a stand-in sandbox meets every gate, the
rounding ones included; a frame let through without its rule scores 0 on them. The
second case is ``test_protolab_rounding_margin.py``. No model or sandbox is called."""

import json
from decimal import Decimal
from typing import Any, cast

import pytest

from core.agents.protolab.schemas import Frame, Logic
from core.agents.testing import scripted_by_alias
from core.cr.prototype.pipeline import Outcome, simulate_inputs
from core.cr.tests.test_prototype_pipeline import FakeSandbox
from evals.protolab import cases, metrics
from evals.protolab.cases import Case
from evals.protolab.rounding_metrics import _result

pytestmark = pytest.mark.anyio
REF = "acme/stock:stock/cover.py#days_of_cover"
COVER = {"name": "days_of_cover", "type": "decimal", "unit": "days"}
RULE = {"places": "cover_places", "mode": "cover_rounding"}


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


def case_of(case_id: str) -> Case:
    return next(c for c in cases.load(cases.ROUNDING)[1] if c.id == case_id)


def _case() -> Case:
    return case_of("rounding-days-of-cover")


def _frame(**changes: Any) -> str:
    base: dict[str, Any] = {
        "record_schema": {
            "entity": "item",
            "fields": [
                {"name": "on_hand_units", "type": "int", "unit": "units"},
                {"name": "in_transit_units", "type": "int", "unit": "units"},
                {"name": "avg_daily_demand", "type": "decimal", "unit": "units"},
            ],
        },
        "outputs": [{**COVER, "rounding": RULE}],
        "params": [
            {
                "name": "cover_places",
                "value": 1,
                "source": {"request": "to one decimal place"},
            },
            {
                "name": "cover_rounding",
                "value": "down",
                "source": {"request": "rounded down"},
            },
        ],
        "records": [
            {
                "id": "SKU-0",
                "on_hand_units": 40,
                "in_transit_units": 10,
                "avg_daily_demand": "0",
            }
        ],
        "scenarios": [
            {
                "id": "S1",
                "kind": "exception",
                "title": "No demand",
                "record_id": "SKU-0",
                "exercises": [],
            }
        ],
        "statement": "Days of cover counts the stock in transit, rounded down.",
        "cites": [REF],
    }
    return Frame.model_validate(base | changes).model_dump_json()


def _code(stock: str) -> str:
    return (
        "from decimal import Decimal\n\n"
        "def run(record, params):\n"
        "    demand = Decimal(record['avg_daily_demand'])\n"
        f"    stock = {stock}\n"
        "    cover = Decimal(0) if demand <= 0 else Decimal(stock) / demand\n"
        "    trace = [{'step': 1, 'label': 'Days of cover', 'node': 'days_of_cover',"
        " 'value': str(cover), 'uses': ['avg_daily_demand', 'on_hand_units']}]\n"
        "    return {'outputs': {'days_of_cover': str(cover)}, 'trace': trace}\n"
    )


AS_IS = _code("record['on_hand_units']")
TO_BE = _code("record['on_hand_units'] + record['in_transit_units']")


def _cover(*, transit: bool) -> Any:
    """As the real sandbox gives it: a ``Decimal``, full precision."""

    def run(record: dict[str, Any], params: dict[str, Any]) -> dict[str, Any]:
        del params
        demand = Decimal(record["avg_daily_demand"])
        stock = record["on_hand_units"] + (record["in_transit_units"] if transit else 0)
        cover = Decimal(0) if demand <= 0 else Decimal(stock) / demand
        step = {"step": 1, "label": "Days of cover", "node": "days_of_cover"}
        uses = ["avg_daily_demand", "on_hand_units"]
        return {
            "outputs": {"days_of_cover": cover},
            "trace": [{**step, "value": str(cover), "uses": uses}],
        }

    return run


LOGIC = Logic.model_validate(
    {
        "system": "code:acme/stock",
        "as_is": {"code": AS_IS, "cites": [{"ref": REF, "lines": [10, 11, 12, 13]}]},
        "to_be": {"code": TO_BE, "cites": [{"ref": REF, "lines": [13]}]},
        "change": {"needed": True, "why": "Count stock in transit", "decisions": []},
        "draft": None,
        "today": [{"text": "Counts the stock on hand only"}],
        "after": [{"text": "Counts the stock on hand and in transit"}],
    }
).model_dump_json()


async def _simulate(monkeypatch: pytest.MonkeyPatch, frames: list[str]) -> Outcome:
    box = FakeSandbox()
    box.programs |= {AS_IS: _cover(transit=False), TO_BE: _cover(transit=True)}
    replies = {"workhorse": [*frames, LOGIC, LOGIC], "crosscheck": [LOGIC]}
    with scripted_by_alias(monkeypatch, replies):
        return await simulate_inputs(
            _case().read, cast("Any", box), "t" * 32, two=False
        )


def test_the_rounding_set_loads() -> None:
    set_id, found = cases.load(cases.ROUNDING)
    assert (set_id, [c.id for c in found]) == (
        "protolab_rounding",
        ["rounding-days-of-cover", "rounding-margin-places"],
    )
    case = _case()
    rule = case.expect.rounding
    assert rule is not None
    assert (rule["output"], rule["places"], rule["modes"]) == (
        "days_of_cover",
        1,
        ["down", "floor"],
    )
    titles = {k.record_id: k.title for k in case.read.kept}
    # the labelled IDs read as the kept records', as as_is's do
    assert {titles[k]: v for k, v in rule["to_be"].items()} == {
        "SKU-1": "12.0", "SKU-2": "33.3", "SKU-3": "2.1", "SKU-4": "6.6",
    }  # fmt: skip


async def test_an_ideal_run_meets_every_gate(monkeypatch: pytest.MonkeyPatch) -> None:
    done = await _simulate(monkeypatch, [_frame()])
    assert done.outcome == "ok", (done.error_kind, done.frame_refused)
    assert done.first_refused == 0
    scores = metrics.score(_case(), done)
    for metric, gate in metrics.GATES.items():
        value = scores.get(metric)
        assert value is None or value >= gate, (metric, value)
    assert (
        scores["result_first"],
        scores["rounding_declared"],
        scores["outputs_rounded"],
        scores["to_be_rounded"],  # SKU-4's 6.666… after is 6.6, rounded down
        scores["as_is_fidelity"],  # today's real figures: never rounded by the rule
    ) == (1.0, 1.0, 1.0, 1.0, 1.0)
    assert done.frame is not None
    assert done.matrix is not None
    sku4 = next(r.record_id for r in _case().read.kept if r.title == "SKU-4")
    ids = {s.id for s in done.frame.scenarios if s.record_id == sku4}
    (cell,) = [c for c in done.matrix.cells if c.scenario in ids]
    assert (cell.as_is, cell.to_be) == (
        {"days_of_cover": "6.666666666666666666666666667"},
        {"days_of_cover": "6.6"},
    )


async def test_a_frame_without_its_rule_misses_the_rounding_gates(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    unruled = _frame(outputs=[COVER], params=[])
    done = await _simulate(monkeypatch, [unruled, unruled])
    assert done.outcome == "ok"
    assert done.frame_refused is not None  # the waived rule, kept as the refusals
    scores = metrics.score(_case(), done)
    assert scores["rounding_declared"] == 0.0
    assert scores["outputs_rounded"] is not None
    assert scores["outputs_rounded"] < 1.0  # 9.6 happens to hold one place; 12 doesn't
    assert scores["to_be_rounded"] == 0.0  # 6.666… isn't the labelled 6.6
    assert scores["as_is_fidelity"] == 1.0  # today's figures, as before


def test_the_result_is_found_by_role_when_the_frame_names_it_its_own_way() -> None:
    """25 Nov: a frame named the margin ``margin_pct`` where the case says
    ``margin_percent``, and every rounding score read 0 on the name alone."""
    rule = {"places": "margin_places", "mode": "margin_mode"}
    own = Frame.model_validate(
        json.loads(_frame()) | {"outputs": [
            {"name": "margin_pct", "type": "decimal", "unit": "%", "rounding": rule},
        ]}
    )  # fmt: skip
    found = _result(own, "margin_percent")
    assert found is not None
    assert found.name == "margin_pct"  # the first output, a decimal with its rule
    plain = Frame.model_validate(
        json.loads(_frame()) | {"outputs": [{"name": "count", "type": "int"}]}
    )
    assert _result(plain, "margin_percent") is None  # no rounded result to read
