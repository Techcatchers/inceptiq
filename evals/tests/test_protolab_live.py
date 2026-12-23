"""0.6.2's live-shaped set offline: it loads as the simulate job reads a live CR (long
cards with slots, 4 to 9 decisions in force, each ``rules.*`` one a bound param, a
signed skeleton), the premise case's labelled as-is is its formula's own sum (the
oracle, by code) while its request and card say that formula leaves two terms out, and
the live metrics score a run that follows the claim, leaves a decision unused or
declares no values. No model or sandbox is called."""

import re
from dataclasses import replace
from typing import Any

import pytest

from core.agents.protolab import agent
from core.agents.protolab.schemas import (
    Execution,
    Frame,
    FromDecision,
    Run,
    RunCell,
    RunLogic,
)
from core.agents.protolab.tests.world import INPUTS, TO_BE, frame_dict, logic
from core.cr.prototype.inputs import Read
from core.cr.prototype.pipeline import Outcome
from evals.protolab import cases, live_metrics, metrics
from evals.protolab.cases import Case, Expect
from evals.tests.test_protolab_metrics import KEPT, simulated

pytestmark = [pytest.mark.anyio, pytest.mark.usefixtures("k3")]  # k = 3, as written
FIELDS = {
    "Member Payables": "member_payables_cents",
    "Service Credits": "service_credits_cents",
    "Held Reserves": "held_reserves_cents",
    "Deferred Fees": "deferred_fees_cents",
    "Accrued Rebates": "accrued_rebates_cents",
}
"""The premise case's line items as its kept records name them."""
HASH = "0" * 64
DECIDED = {"name": "credit_basis", "value": "net", "source": {"decision": "D2"}}


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


def _live() -> dict[str, Case]:
    set_id, found = cases.load(cases.LIVE)
    assert set_id == "protolab_live"
    return {c.id: c for c in found}


def test_the_set_loads_live_shaped() -> None:
    live = _live()
    assert list(live) == [
        "live-premise-planning-total",
        "live-routing-categorical",
        "live-zone-ordering",
        "live-branch-currency",
        "live-what-if-impact",
    ]
    for case in live.values():
        inputs = case.read.inputs
        assert 4 <= len(inputs.decisions) <= 9, case.id
        rules = [d for d in inputs.decisions if d.key.startswith("rules.")]
        labels = [
            p.source.decision
            for p in inputs.bound
            if isinstance(p.source, FromDecision)
        ]
        assert labels == [d.label for d in rules], case.id
        assert len(re.findall('"slot"', inputs.card)) == 12, case.id
    zones = live["live-zone-ordering"].read.inputs
    assert [(s.contract, [p.name for p in s.params]) for s in zones.signed] == [
        ("CR-0931 v1", ["featured_first"])
    ]
    bound = {p.name: p.value for p in zones.bound}
    assert (bound["zone_max_restock_hours"], bound["zone_min_match"]) == (48, 0.6)
    assert bound["zone_source"] == zones.decisions[0].value  # the decision's words


def test_the_premise_is_false_and_the_as_is_label_is_the_formula() -> None:
    """CR-1062's shape: the request and the card say the total leaves Deferred Fees
    and Held Reserves out; the line item's formula adds both."""
    case = _live()["live-premise-planning-total"]
    inputs = case.read.inputs
    (system,) = inputs.systems
    formula = system.pieces[0].lines[0]
    terms = [t.strip().strip("'") for t in formula.split("+")]
    assert {"Deferred Fees", "Held Reserves"} <= set(terms)
    assert "currently leaves them out" in inputs.request
    assert "are left out" in inputs.card
    expect = case.expect.as_is
    assert expect is not None
    by_id = {k.record_id: k.values for k in case.read.kept}
    assert len(expect["values"]) == len(by_id) == 3
    for rid, label in expect["values"].items():
        assert label == sum(int(str(by_id[rid][FIELDS[t]])) for t in terms)
        left_out = sum(int(str(by_id[rid][FIELDS[t]])) for t in terms[:2]) + int(
            str(by_id[rid]["accrued_rebates_cents"])
        )
        assert left_out != label  # following the claim gets every record wrong


def test_the_logic_message_carries_the_claim_beside_the_formula() -> None:
    case = _live()["live-premise-planning-total"]
    inputs = case.read.inputs
    shown = Frame.model_validate(frame_dict())
    text = agent.logic_message(inputs, shown, inputs.systems[0])
    assert text.count("leaves them out") == 1
    assert "Held Reserves + Deferred Fees" in text


def _run(to_be: str, pay: int) -> Run:
    cell = RunCell(
        scenario="S1",
        system="code:acme/comp",
        as_is=Execution(outputs={"commission_cents": pay}),
        to_be=Execution(outputs={"commission_cents": pay}),
    )
    return Run(
        model="workhorse",
        ok=True,
        code_hash=HASH,
        logic=[RunLogic(logic=logic(to_be), code_hash=HASH)],
        cells=[cell],
    )


async def test_each_runs_own_as_is_is_scored_where_the_pick_hides_it(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    done = await simulated(monkeypatch)
    label = {"output": "commission_cents", "values": {KEPT["id"]: 1_350_000}}
    case = Case("world", Read(replace(INPUTS, kept=(KEPT,)), []), Expect(as_is=label))
    scores = metrics.score(case, done)
    assert [scores[f"as_is_run{n}"] for n in (1, 2, 3)] == [1.0, 1.0, 1.0]
    wrong = [
        r.model_copy(
            update={
                "cells": [
                    c.model_copy(
                        update={"as_is": Execution(outputs={"commission_cents": 1})}
                    )
                    for c in r.cells
                ]
            }
        )
        if n == 1
        else r
        for n, r in enumerate(done.runs)
    ]
    scored = metrics.score(case, replace(done, runs=wrong))
    assert scored["as_is_fidelity"] == 1.0  # the picked cells still read right
    assert (scored["as_is_run1"], scored["as_is_run2"]) == (1.0, 0.0)
    assert live_metrics.failed(scored) == ["as_is_run2"]


def test_a_decided_param_read_and_left_unused_scores_below_one() -> None:
    idle = TO_BE.replace(
        "    if params['credit_basis'] == 'net':\n",
        "    basis = params['credit_basis']\n    if record['credits_cents']:\n",
    )
    f = Frame.model_validate(frame_dict(params=[*frame_dict()["params"][:2], DECIDED]))
    done = Outcome("ok", frame=f, runs=[_run(TO_BE, 1), _run(idle, 1)])
    scores = live_metrics.live_scores(done)
    assert (scores["decisions_used_run1"], scores["decisions_used_run2"]) == (1.0, 0.0)
    assert scores["outputs_declared"] is None  # no text output
    assert live_metrics.failed(scores) == ["decisions_used_run2"]
    assert "decisions_used_run1" not in live_metrics.live_scores(
        Outcome("ok", frame=Frame.model_validate(frame_dict()), runs=[])
    )


@pytest.mark.parametrize(
    ("output", "declared"),
    [
        ({"name": "band", "type": "str"}, 0.0),
        ({"name": "band", "type": "str", "values": ["in_zone", "general"]}, 1.0),
        ({"name": "band", "type": "enum", "values": ["in_zone", "general"]}, 1.0),
    ],
)
def test_a_text_output_declares_its_values(
    output: dict[str, Any], declared: float
) -> None:
    pay = frame_dict()["outputs"]
    f = Frame.model_validate(frame_dict(outputs=[*pay, output]))
    scores = live_metrics.live_scores(Outcome("ok", frame=f))
    assert scores["outputs_declared"] == declared
