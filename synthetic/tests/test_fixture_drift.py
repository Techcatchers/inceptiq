"""Fixture drift guard (ADR 0004 §8): recomputes every payout in
web/test/cr1042-engine.json and web/test/cr1042-followups.json from core.engine,
and fails if the JSON differs. Run whenever the seed or the engine changes.

Checks:
- Every reading embedded in examples[].readings[].payout matches compute().
- Every payout in runs[example_id][variant] matches compute() under variants[variant].
- EX-2's runs in cr1042-followups.json match compute() (uses cr1042-engine's variants).
- The expense totals in cr1042-followups.json are internally consistent.
"""

import json
from pathlib import Path
from typing import Any

import pytest

from core.engine.payout import compute
from core.engine.schemas import Payout, Rules, Scenario

FIXTURE = Path(__file__).resolve().parents[2] / "web" / "test" / "cr1042-engine.json"
FOLLOWUPS = (
    Path(__file__).resolve().parents[2] / "web" / "test" / "cr1042-followups.json"
)

type Case = tuple[Scenario, Rules, Payout]


def _load() -> Any:  # Any: raw JSON; every value used is validated into an engine model
    return json.loads(FIXTURE.read_text(encoding="utf-8"))


def _cases() -> dict[str, Case]:
    """Every stored payout, keyed ``<example>/<reading or variant>``."""
    data = _load()
    scenarios = {
        ex["id"]: Scenario.model_validate(ex["inputs"]) for ex in data["examples"]
    }
    variants = {name: Rules.model_validate(r) for name, r in data["variants"].items()}
    cases: dict[str, Case] = {}
    for ex in data["examples"]:
        for reading in ex["readings"]:
            cases[f"{ex['id']}/{reading['id']}"] = (
                scenarios[ex["id"]],
                Rules.model_validate(reading["rules"]),
                Payout.model_validate(reading["payout"]),
            )
    for example_id, runs in data["runs"].items():
        for variant, payout in runs.items():
            cases[f"{example_id}/{variant}"] = (
                scenarios[example_id],
                variants[variant],
                Payout.model_validate(payout),
            )
    return cases


CASES = _cases()


@pytest.mark.parametrize("case", CASES.values(), ids=CASES.keys())
def test_stored_payout_matches_engine(case: Case) -> None:
    """Every payout the web fixtures hold is exactly what compute() returns today."""
    scenario, rules, stored = case
    assert compute(scenario, rules) == stored


def _followups_cases() -> dict[str, Case]:
    """EX-2 runs and expense line payouts from cr1042-followups.json.

    Variants are shared with cr1042-engine.json (same set, same rules).
    """
    followups: Any = json.loads(FOLLOWUPS.read_text(encoding="utf-8"))
    engine: Any = json.loads(FIXTURE.read_text(encoding="utf-8"))
    variants = {name: Rules.model_validate(r) for name, r in engine["variants"].items()}
    # EX-2 scenario from followups examples
    ex2_scenario = Scenario.model_validate(followups["examples"][0]["inputs"])
    cases: dict[str, Case] = {}
    for variant, payout in followups["runs"]["EX-2"].items():
        cases[f"followups/EX-2/{variant}"] = (
            ex2_scenario,
            variants[variant],
            Payout.model_validate(payout),
        )
    # Expense lines: today and behaviour payouts for each normal deal
    engine_scenarios = {
        ex["id"]: Scenario.model_validate(ex["inputs"]) for ex in engine["examples"]
    }
    today_rules = Rules.model_validate(followups["expense"]["today_rules"])
    behaviour_rules = variants["behaviour"]
    for line in followups["expense"]["lines"]:
        sc = engine_scenarios[line["example_id"]]
        cases[f"followups/expense/{line['example_id']}/today"] = (
            sc,
            today_rules,
            Payout.model_validate(line["today"]),
        )
        if line["behaviour"] is not None:
            cases[f"followups/expense/{line['example_id']}/behaviour"] = (
                sc,
                behaviour_rules,
                Payout.model_validate(line["behaviour"]),
            )
    return cases


FOLLOWUPS_CASES = _followups_cases()


@pytest.mark.parametrize("case", FOLLOWUPS_CASES.values(), ids=FOLLOWUPS_CASES.keys())
def test_followups_payout_matches_engine(case: Case) -> None:
    """Every payout in cr1042-followups.json matches compute() today."""
    scenario, rules, stored = case
    assert compute(scenario, rules) == stored


def test_followups_expense_totals_match_lines() -> None:
    """The totals in cr1042-followups.json are the sum of their lines."""
    data: Any = json.loads(FOLLOWUPS.read_text(encoding="utf-8"))
    expense = data["expense"]
    today_sum = sum(line["today"]["payout_cents"] for line in expense["lines"])
    priced = [
        line["behaviour"]["payout_cents"]
        for line in expense["lines"]
        if line["behaviour"] is not None
    ]
    assert expense["today_cents"] == today_sum
    assert expense["behaviour_cents"] == sum(priced)
    assert expense["delta_cents"] == sum(priced) - today_sum
