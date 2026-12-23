"""0.7.0's second rounding case offline, ``rounding-margin-places``: today's code
quantizes the margin to 2 places, half up, and the request asks for one. An ideal run
keeps today's rounding in the as-is (37.50, 22.75) while the to-be takes the new rule
from full precision (22.749 is 22.7, never 22.75's 22.8). No model or sandbox."""

from decimal import ROUND_HALF_UP, Decimal
from typing import Any, cast

import pytest

from core.agents.protolab.schemas import Frame, Logic
from core.agents.testing import scripted_by_alias
from core.cr.prototype.pipeline import Outcome, simulate_inputs
from core.cr.tests.test_prototype_pipeline import FakeSandbox
from evals.protolab import metrics
from evals.tests.test_protolab_rounding import case_of

pytestmark = pytest.mark.anyio
REF = "acme/pricing:pricing/margin.py#margin_percent"
CASE = "rounding-margin-places"


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


def _cite(name: str, value: object, line: int) -> dict[str, Any]:
    return {"name": name, "value": value, "source": {"cite": REF, "lines": [line]}}


FRAME = Frame.model_validate({
    "record_schema": {"entity": "order line", "fields": [
        {"name": "price", "type": "decimal", "unit": "USD"},
        {"name": "cost", "type": "decimal", "unit": "USD"},
    ]},
    "outputs": [{
        "name": "margin_percent", "type": "decimal", "unit": "percent",
        "rounding": {"places": "margin_places", "mode": "margin_mode"},
    }],
    "params": [
        {"name": "margin_places", "value": 1,
         "source": {"request": "to one decimal place"}},
        {"name": "margin_mode", "value": "half_up",
         "source": {"request": "Keep rounding half up"}},
        _cite("percent_scale", 100, 13),
        _cite("today_quantum", "0.01", 14),
    ],
    "records": [{"id": "L-0", "price": "0.00", "cost": "0.00"}],
    "scenarios": [{"id": "S1", "kind": "exception", "title": "A free line",
                   "record_id": "L-0", "exercises": []}],
    "statement": "Margins on the price list show fewer decimal places.",
    "cites": [REF],
}).model_dump_json()  # fmt: skip


def _code(today: bool) -> str:
    end = (
        "    margin = margin.quantize(Decimal(params['today_quantum']),"
        " rounding=ROUND_HALF_UP)\n"
        if today
        else ""
    )
    return (
        "from decimal import Decimal, ROUND_HALF_UP\n\n"
        "def run(record, params):\n"
        "    price = Decimal(record['price'])\n"
        "    if price <= 0:\n"
        "        margin = Decimal(0)\n"
        "    else:\n"
        "        margin = (price - Decimal(record['cost'])) / price"
        " * params['percent_scale']\n"
        f"{end}"
        "    trace = [{'step': 1, 'label': 'Margin', 'node': 'margin_percent',"
        " 'value': str(margin), 'uses': ['price', 'cost', 'percent_scale']}]\n"
        "    return {'outputs': {'margin_percent': str(margin)}, 'trace': trace}\n"
    )


AS_IS, TO_BE = _code(today=True), _code(today=False)


def _margin(*, today: bool) -> Any:
    """As the sandbox gives it: today's quantized figure, or the to-be's in full."""

    def run(record: dict[str, Any], params: dict[str, Any]) -> dict[str, Any]:
        price = Decimal(record["price"])
        margin = (
            Decimal(0)
            if price <= 0
            else (price - Decimal(record["cost"])) / price * params["percent_scale"]
        )
        if today:
            quantum = Decimal(params["today_quantum"])
            margin = margin.quantize(quantum, rounding=ROUND_HALF_UP)
        step = {"step": 1, "label": "Margin", "node": "margin_percent"}
        uses = ["price", "cost", "percent_scale"]
        return {
            "outputs": {"margin_percent": margin},
            "trace": [{**step, "value": str(margin), "uses": uses}],
        }

    return run


LOGIC = Logic.model_validate({
    "system": "code:acme/pricing",
    "as_is": {"code": AS_IS, "cites": [{"ref": REF, "lines": [10, 11, 12, 13, 14]}]},
    "to_be": {"code": TO_BE, "cites": [{"ref": REF, "lines": [13]}]},
    "change": {"needed": True, "why": "Show fewer decimal places", "decisions": []},
    "draft": None,
    "today": [{"text": "Rounds the margin half up to the cent"}],
    "after": [{"text": "Rounds the margin by the new rule"}],
}).model_dump_json()  # fmt: skip


async def _simulate(monkeypatch: pytest.MonkeyPatch) -> Outcome:
    box = FakeSandbox()
    box.programs |= {AS_IS: _margin(today=True), TO_BE: _margin(today=False)}
    replies = {"workhorse": [FRAME, LOGIC, LOGIC], "crosscheck": [LOGIC]}
    with scripted_by_alias(monkeypatch, replies):
        return await simulate_inputs(
            case_of(CASE).read, cast("Any", box), "t" * 32, two=False
        )


async def test_today_keeps_its_rounding_and_the_to_be_takes_the_new_rule(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    done = await _simulate(monkeypatch)
    assert done.outcome == "ok", (done.error_kind, done.frame_refused)
    assert done.first_refused == 0
    scores = metrics.score(case_of(CASE), done)
    for metric, gate in metrics.GATES.items():
        value = scores.get(metric)
        assert value is None or value >= gate, (metric, value)
    for metric in ("as_is_fidelity", "to_be_rounded", "outputs_rounded"):
        assert scores[metric] == 1.0, metric
    assert done.frame is not None
    assert done.matrix is not None
    kept = {k.title: k.record_id for k in case_of(CASE).read.kept}
    ids = {s.id for s in done.frame.scenarios if s.record_id == kept["L-4"]}
    (cell,) = [c for c in done.matrix.cells if c.scenario in ids]
    assert (cell.as_is, cell.to_be) == (
        {"margin_percent": "22.75"},  # today's 2 places, half up
        {"margin_percent": "22.7"},  # 22.749 at 1 place, never 22.75's 22.8
    )
