"""CR-1042's synthetic slice (ADR 0004 §8): byte-identical for a seed, and every example
is one engine input."""

import json

from core.engine.payout import compute
from core.engine.schemas import Rules, Scenario
from synthetic import cr1042


def test_the_output_is_byte_identical() -> None:
    assert cr1042.render() == cr1042.render()
    assert json.loads(cr1042.render())["seed"] == 1042


def test_every_example_is_an_engine_scenario_with_valid_readings() -> None:
    built = cr1042.build()
    examples = built["examples"]
    assert isinstance(examples, list)
    kinds = {e["kind"] for e in examples}
    assert kinds == {"normal", "boundary", "exception"}
    readings: list[str] = []
    for example in examples:
        assert isinstance(example, dict)
        Scenario.model_validate(example["inputs"])
        for reading in example["readings"]:
            Rules.model_validate(reading["rules"])
            readings.append(reading["id"])
    assert sorted(readings) == ["A", "B", "C", "D"]


def test_reading_a_is_the_forecast() -> None:
    built = json.loads(cr1042.render())
    marked = [
        (e["id"], r["id"])
        for e in built["examples"]
        for r in e["readings"]
        if r.get("forecast") is True
    ]
    assert marked == [("DL-4471", "A")]


def test_ex_2_pays_24000_and_flags_4000_under_the_approved_rules() -> None:
    """S9 (ADR 0008 §3): the credit came after the payout, so nothing is clawed back."""
    ex_2 = next(e for e in cr1042.examples() if e["id"] == "EX-2")
    approved = Rules(
        policy_by="close",
        amount="amended",
        credits="applied_and_tagged",
        threshold="accelerator",
    )
    result = compute(Scenario.model_validate(ex_2["inputs"]), approved)
    assert (result.payout_cents, result.variance_cents, result.flags) == (
        2_400_000,
        400_000,
        ["credit_after_payout"],
    )
