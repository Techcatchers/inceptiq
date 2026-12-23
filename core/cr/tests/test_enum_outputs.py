"""An enum output's declared values (PROTOLAB 0.6.1, CR-1060): the frame lists them
(``output_checks.output_problems``, with the frame's one retry) and every executed cell
returns one of them (``output_checks.enum_problems`` in ``execute``), so two runs that route
alike read alike. A frame stored before 0.6.1, with none declared, still reads."""

from typing import Any, cast

import pytest

from core.agents.protolab.accept import frame_problems
from core.agents.protolab.output_checks import (
    currency_problems,
    enum_problems,
    output_problems,
    text_output_problems,
)
from core.agents.protolab.schemas import Frame
from core.agents.protolab.tests.world import (
    CENTS,
    INPUTS,
    SYSTEM,
    frame,
    frame_dict,
    logic,
)
from core.cr.prototype.execute import execute
from core.cr.tests.test_prototype_pipeline import Ran, Result

pytestmark = pytest.mark.anyio
PAY = {"name": "commission_cents", "type": "int", "unit": CENTS}
ROUTE = {"name": "route", "type": "enum", "values": ["search", "model"]}


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


def _frame(*outputs: dict[str, Any]) -> Frame:
    return frame(outputs=[PAY, *outputs])


def test_an_enum_output_lists_its_values_and_no_other_type_does() -> None:
    assert output_problems(_frame(ROUTE)) == []
    bare = _frame({"name": "route", "type": "enum"})
    assert output_problems(bare) == [
        "output route is an enum: list its values, the exact codes the logic returns"
    ]
    assert output_problems(_frame(ROUTE | {"values": []})) == output_problems(bare)
    listed = _frame({"name": "days", "type": "int", "values": ["a"]})
    assert output_problems(listed) == [
        "output days is of type int: leave values null, since only an enum or a text"
        " output lists values"
    ]


def test_the_frame_check_refuses_a_bare_enum_on_both_replies() -> None:
    bare = _frame({"name": "route", "type": "enum"})
    for last in (False, True):  # never waived: it is what the runs compare
        assert any(
            "route is an enum" in p for p in frame_problems(bare, INPUTS, last=last)
        )
    assert not any("route" in p for p in frame_problems(_frame(ROUTE), INPUTS))


def test_a_stored_frame_without_values_still_reads() -> None:
    old = Frame.model_validate(
        frame_dict(outputs=[PAY, {"name": "route", "type": "enum"}])
    )
    assert old.outputs[1].values is None
    assert enum_problems({"route": "anything"}, old) == []  # nothing declared


def test_a_cell_off_the_values_names_the_output_and_the_values() -> None:
    f = _frame(ROUTE)
    assert enum_problems({"commission_cents": 1, "route": "model"}, f) == []
    assert enum_problems({"commission_cents": 1, "route": "llm"}, f) == [
        "output route must be exactly one of: search, model"
    ]
    assert enum_problems(None, f) == []  # a failed call is check 4's error


class _Box:
    """Answers every call with ``outputs`` and a one-step trace."""

    def __init__(self, outputs: dict[str, Any]) -> None:
        self.outputs = outputs

    async def run(self, code: str, entry: str, calls: list[Any], specs: object) -> Ran:
        del code, entry, specs
        step: dict[str, object] = {
            "step": 1,
            "label": "Route",
            "node": "route",
            "value": 1,
            "uses": [],
        }
        return Ran([Result(self.outputs, [step], None) for _ in calls])


async def test_execution_refuses_a_code_of_the_runs_own_for_the_retry() -> None:
    f = _frame(ROUTE)
    box = cast("Any", _Box({"commission_cents": 1, "route": "llm"}))
    ran = await execute(box, f, logic(), SYSTEM, [], set())
    assert ran.problems == [
        "scenarios S1, S2, S3: as_is: output route must be exactly one of: search, model",
        "scenarios S1, S2, S3: to_be: output route must be exactly one of: search, model",
    ]
    ok = cast("Any", _Box({"commission_cents": 1, "route": "search"}))
    assert (await execute(ok, f, logic(), SYSTEM, [], set())).problems == []


TIER = {"name": "tier", "type": "str"}


def test_a_text_output_lists_its_values_on_the_first_reply_only() -> None:
    """0.6.2, CR-1061's SIM-0038: one run wrote codes, the other a decision's words."""
    bare = _frame(TIER)
    assert text_output_problems(bare) == [
        "output tier is text: list its values, the exact codes the logic returns, so"
        " both runs say it alike (or make it a number or a bool)"
    ]
    assert any("tier is text" in p for p in frame_problems(bare, INPUTS))
    assert not any("tier" in p for p in frame_problems(bare, INPUTS, last=True))
    listed = _frame(TIER | {"values": ["regional_first", "english_first"]})
    assert output_problems(listed) == text_output_problems(listed) == []
    assert enum_problems({"commission_cents": 1, "tier": "English first"}, listed) == [
        "output tier must be exactly one of: regional_first, english_first"
    ]


CODE = {"name": "local_currency", "type": "enum", "values": ["EUR", "INR"]}
CASH = {
    "name": "cash_change",
    "type": "int",
    "unit": "XXX cents",
    "currency": "local_currency",
}


def test_money_in_each_records_own_currency_names_an_output_of_iso_codes() -> None:
    """0.6.5, CR-1055: each entity's cash change is in its own local currency, so the
    amount names the output that returns that currency's ISO 4217 code."""
    assert currency_problems(_frame(CODE, CASH)) == []
    assert not any("currency" in p for p in frame_problems(_frame(CODE, CASH), INPUTS))
    assert currency_problems(_frame(CODE, CASH | {"unit": "EUR cents"})) == [
        "output cash_change takes its currency from local_currency: make it an int with"
        " the unit 'XXX cents'"
    ]
    assert currency_problems(_frame(CODE, CASH | {"currency": "region"})) == [
        "output cash_change's currency region must be an enum output that lists the ISO"
        " 4217 codes the records hold as its values"
    ]
    assert currency_problems(_frame(CODE | {"values": ["euro", "INR"]}, CASH)) == [
        "output local_currency's values euro aren't ISO 4217 codes: list three capital"
        " letters each, as the records hold them"
    ]
    f = _frame(CODE, CASH)
    assert enum_problems({"commission_cents": 1, "local_currency": "GBP"}, f) == [
        "output local_currency must be exactly one of: EUR, INR"
    ]  # each call returns one of the listed codes, as any enum


def test_a_stored_frame_without_a_currency_reads_and_dumps_as_before() -> None:
    old = Frame.model_validate(frame_dict(outputs=[PAY]))
    assert old.outputs[0].currency is None
    assert "currency" not in old.model_dump()["outputs"][0]
