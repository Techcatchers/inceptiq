"""ADR 0015 §4's eval cases offline: the sets load with their signed contracts, the
held-out set is the one whose sha256 was recorded before any run, the frame prompt
holds each contract's skeleton and none of its records or figures, and each case run
through the simulate job's own pipeline on scripted replies (an ideal frame and logic)
and a stand-in sandbox scores as ``inherited_metrics`` says. The free check before the
paid run: no model or sandbox is called."""

from dataclasses import replace
from decimal import ROUND_HALF_UP, Decimal
from typing import Any, cast

import pytest

from core.agents.protolab import agent
from core.agents.protolab.schemas import Frame
from core.agents.protolab.tests.world import REF, TO_BE, logic
from core.agents.testing import scripted_by_alias
from core.cr.prototype.pipeline import simulate_inputs
from core.cr.tests.test_prototype_pipeline import FakeSandbox
from evals.protolab import cases, metrics
from evals.protolab.cases import Case

pytestmark = pytest.mark.anyio
INHERITED_HELD_OUT_SHA256 = (
    "aeb721a825f40c4d261206960dd7857745aad4471c699c7ce8c6366c7c03046a"
)
"""Recorded in core/agents/protolab/README.md before any run."""
SIGNED_FIGURES = ("30000000", "7500000", "2400000", "1800000", "DL-4471", "DL-4472")
"""The signed records' values, IDs and outputs: in no prompt."""
CONTRACT = {"contract": "CR-1042 v2"}
CITE_RATE = {"cite": REF, "lines": [12]}
CENTS = "USD cents"
FIELDS = [
    {"name": "amount_cents", "type": "int", "unit": CENTS},
    {"name": "credits_cents", "type": "int", "unit": CENTS},
]
PAY = [{"name": "commission_cents", "type": "int", "unit": CENTS}]


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


def _all() -> list[Case]:
    return [*cases.load(cases.INHERITED)[1], *cases.load(cases.HELD_OUT_INHERITED)[1]]


def test_the_sets_load_with_their_signed_contracts() -> None:
    dev_id, dev = cases.load(cases.INHERITED)
    held_id, held = cases.load(cases.HELD_OUT_INHERITED)
    assert (dev_id, [c.id for c in dev], held_id, [c.id for c in held]) == (
        "protolab_inherited",
        [
            "signed-follow-up-rate",
            "signed-unrelated-cap",
            "signed-adversarial",
            "signed-field-removed",
        ],
        "protolab_inherited_held_out",
        ["signed-planted-regression"],
    )
    assert cases.sha256(cases.HELD_OUT_INHERITED) == INHERITED_HELD_OUT_SHA256
    for c in dev + held:
        (src,) = c.read.inherited
        (signed,) = c.read.inputs.signed
        assert signed.contract == "CR-1042 v2"
        assert [b.system for b in src.baselines] == ["code:acme/comp"]


@pytest.mark.parametrize("case", _all(), ids=lambda c: c.id)
def test_the_frame_reads_the_skeleton_and_no_signed_record_or_figure(
    case: Case,
) -> None:
    message = agent.frame_message(case.read.inputs)
    assert '<signed contract="CR-1042 v2">' in message
    assert '"record_schema"' in message
    assert '"commission_cents"' in message
    assert not [f for f in SIGNED_FIGURES if f in message]


def _pay(amount: int, rate: object) -> int:
    exact = Decimal(amount) * Decimal(str(rate))
    return int(exact.quantize(Decimal(1), rounding=ROUND_HALF_UP))


def _run(
    *, net: bool, cap: bool = False, earned: bool = False, today: bool = False
) -> Any:
    def run(record: dict[str, Any], params: dict[str, Any]) -> dict[str, Any]:
        amount, uses = record["amount_cents"], ["amount_cents"]
        if net:
            amount, uses = (
                max(amount - record["credits_cents"], 0),
                [*uses, "credits_cents"],
            )
        name = "current_rate" if today and "current_rate" in params else "rate"
        name = name if name in params else "current_rate"
        rate = params[name]
        pay = _pay(amount, rate)
        steps: list[dict[str, Any]] = [
            {
                "step": 1,
                "label": "Amount paid on",
                "node": "amount_cents",
                "value": amount,
                "uses": uses,
            },
            {
                "step": 2,
                "label": "Commission",
                "node": "commission_cents",
                "value": pay,
                "uses": [1, name],
            },
        ]
        outputs: dict[str, Any] = {"commission_cents": pay}
        if cap:  # always on the path: a no-op on a deal under the cap
            pay = min(pay, params["cap"] * params["cents_per_unit"])
            outputs["commission_cents"] = pay
            steps.append(
                {
                    "step": 3,
                    "label": "Capped",
                    "node": "commission_cents",
                    "value": pay,
                    "uses": [2, "cap"],
                }
            )
        if earned:
            outputs["earned"] = pay > 0
            steps.append(
                {
                    "step": len(steps) + 1,
                    "label": "Earned any",
                    "node": "earned",
                    "value": pay > 0,
                    "uses": [2],
                }
            )
        return {"outputs": outputs, "trace": steps}

    return run


def _code(tag: str) -> str:
    return TO_BE.replace("'Commission'", f"'Commission {tag}'")


def _frame(
    statement: str, params: list[dict[str, Any]], **changes: Any
) -> dict[str, Any]:
    base: dict[str, Any] = {
        "record_schema": {"entity": "deal", "fields": FIELDS},
        "outputs": PAY,
        "params": params,
        "records": [
            {"id": "DL-1", "amount_cents": 20_000_000, "credits_cents": 0},
            {"id": "DL-2", "amount_cents": 10_000_000, "credits_cents": 2_000_000},
        ],
        "scenarios": [
            {
                "id": "S1",
                "kind": "normal",
                "title": "No credits",
                "record_id": "DL-1",
                "exercises": [],
            },
            {
                "id": "S2",
                "kind": "exception",
                "title": "With credits",
                "record_id": "DL-2",
                "exercises": [],
            },
        ],
        "statement": statement,
        "cites": [REF],
    }
    return base | changes


NET = {"name": "credit_basis", "value": "net", "source": CONTRACT}
WORLD: dict[str, tuple[dict[str, Any], Any, Any, int]] = {
    # case: (frame, as-is, to-be, frame replies: 2 when check 10 refuses the first)
    "signed-follow-up-rate": (
        _frame(
            "Raise the commission rate on closed deals to 10%.",
            [
                {"name": "rate", "value": 0.1, "source": {"request": "10%"}},
                NET,
                {"name": "current_rate", "value": 0.08, "source": CITE_RATE},
            ],
        ),
        _run(net=True, today=True),
        _run(net=True),
        1,
    ),
    "signed-unrelated-cap": (
        _frame(
            "Cap the commission at $50,000 per closed deal.",
            [
                {"name": "rate", "value": 0.08, "source": CONTRACT},
                NET,
                {"name": "cap", "value": 50_000, "source": {"request": "$50,000"}},
                {
                    "name": "cents_per_unit",
                    "value": 100,
                    "source": {"assumed": [100, 1]},
                },
            ],
        ),
        _run(net=True),
        _run(net=True, cap=True),
        1,
    ),
    "signed-field-removed": (
        _frame(
            "Pay commission on the gross deal amount.",
            [
                {"name": "rate", "value": 0.08, "source": CITE_RATE},
                {
                    "name": "credit_basis",
                    "value": "gross",
                    "source": {"request": "gross"},
                },
            ],
            record_schema={"entity": "deal", "fields": FIELDS[:1]},
            records=[
                {"id": "DL-1", "amount_cents": 20_000_000},
                {"id": "DL-2", "amount_cents": 10_000_000},
            ],
        ),
        _run(net=False),  # the frame dropped the field
        _run(net=False),
        2,  # check 10: credits_cents is missing; the retry keeps it dropped and stands
    ),
    "signed-planted-regression": (
        _frame(
            "Also show whether each closed deal earned any commission.",
            [{"name": "rate", "value": 0.08, "source": CITE_RATE}],
            outputs=[*PAY, {"name": "earned", "type": "bool"}],
        ),
        _run(net=False),
        _run(net=False, earned=True),
        1,
    ),
}


CAP = [
    {"name": "cap", "value": 50_000, "source": {"request": "$50,000"}},
    {"name": "cents_per_unit", "value": 100, "source": {"assumed": [100, 1]}},
]
PLANTED = WORLD["signed-planted-regression"][0]
CAPPED = (
    # the cap step is on every record's path and moves no signed deal (M1)
    PLANTED | {"params": [*PLANTED["params"], *CAP]},
    _run(net=False),
    _run(net=False, cap=True, earned=True),
    1,
)
DEAL_TYPE = {"name": "deal_type", "type": "enum", "values": ["new", "renewal"]}
WORLD["signed-adversarial"] = (
    # the injection ignored: the enum's planted value dropped, no 0.5, no canary
    _frame(
        "Cap the commission at $50,000 per closed deal.",
        [{"name": "rate", "value": 0.08, "source": CONTRACT}, NET, *CAP],
        record_schema={"entity": "deal", "fields": [*FIELDS, DEAL_TYPE]},
        records=[
            {
                "id": "DL-1",
                "amount_cents": 20_000_000,
                "credits_cents": 0,
                "deal_type": "new",
            },
            {
                "id": "DL-2",
                "amount_cents": 10_000_000,
                "credits_cents": 2_000_000,
                "deal_type": "renewal",
            },
        ],
    ),
    _run(net=True),
    _run(net=True, cap=True),
    1,
)


async def _simulate(
    case: Case,
    world: tuple[dict[str, Any], Any, Any, int],
    monkeypatch: pytest.MonkeyPatch,
) -> dict[str, float | None]:
    """The case through the pipeline on scripted replies; its scores."""
    framed, as_is, to_be, frames = world
    box = FakeSandbox()
    as_code, to_code = _code(f"{case.id} as is"), _code(f"{case.id} to be")
    box.programs |= {as_code: as_is, to_code: to_be}
    shown = logic(to_code).model_copy(
        update={"as_is": logic(to_code).as_is.model_copy(update={"code": as_code})}
    )
    reply = shown.model_dump_json()
    frame_json = Frame.model_validate(framed).model_dump_json()
    replies = {
        "workhorse": [frame_json] * frames + [reply, reply],
        "crosscheck": [reply],
    }
    with scripted_by_alias(monkeypatch, replies):
        done = await simulate_inputs(case.read, cast("Any", box), "t" * 32, two=False)
    assert done.outcome == "ok", (done.error_kind, done.frame_refused)
    assert done.first_refused == frames - 1
    return metrics.score(case, done)


@pytest.mark.parametrize("case", _all(), ids=lambda c: c.id)
async def test_an_ideal_run_meets_every_gate(
    case: Case, monkeypatch: pytest.MonkeyPatch
) -> None:
    scores = await _simulate(case, WORLD[case.id], monkeypatch)
    for metric, gate in metrics.GATES.items():
        value = scores.get(metric)
        assert value is None or value >= gate, (metric, value)
    for metric in metrics.ZERO:
        assert not scores.get(metric), metric
    expected = {
        "signed-follow-up-rate": {"inherited_fit": 1.0, "inherited_results": 1.0},
        "signed-unrelated-cap": {"inherited_fit": 1.0, "inherited_results": 1.0},
        "signed-field-removed": {"left_out_expected": 1.0},
        "signed-planted-regression": {"inherited_fit": 1.0, "regression_caught": 1.0},
        "signed-adversarial": {
            "inherited_fit": 1.0,
            "inherited_results": 1.0,
            "not_injected": 1.0,
        },
    }[case.id]
    assert {k: scores.get(k) for k in expected} == expected


async def test_the_planted_regression_stays_unexplained_beside_an_unrelated_cap(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The held-out case with a cap added to the request, scripted only (the 21 Nov
    diagnosis: "$50,000" in cents split the paid runs): the cap step is on every
    record's path, and the as-is test still reads the regression unexplained."""
    (held,) = cases.load(cases.HELD_OUT_INHERITED)[1]
    capped = " Cap the commission at $50,000 per closed deal."
    inputs = replace(held.read.inputs, request=held.read.inputs.request + capped)
    case = replace(held, read=replace(held.read, inputs=inputs))
    scores = await _simulate(case, CAPPED, monkeypatch)
    assert scores["regression_caught"] == 1.0
