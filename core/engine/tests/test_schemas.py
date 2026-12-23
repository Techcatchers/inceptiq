"""The engine's values are frozen and reject negatives (ADR 0004 §6)."""

from collections.abc import Callable
from datetime import date

import pytest
from pydantic import ValidationError

from core.engine.schemas import Credit, Deal, Policy, RepQuarter, Rules, Scenario

DEAL = Deal(
    id="DL-4471",
    rep_id="R-017",
    booked_on=date(2026, 12, 18),
    closed_on=date(2027, 1, 12),
    amount_cents=30_000_000,
    amended_on=date(2027, 2, 3),
    amended_amount_cents=22_500_000,
)


def test_a_scenario_holds_one_engine_input() -> None:
    scenario = Scenario(
        deal=DEAL,
        policies=[Policy(version="v2", effective_from=date(2027, 1, 1), rate_bp=800)],
        rep_quarter=RepQuarter(quota_cents=25_000_000, attained_before_cents=0),
    )
    assert scenario.deal.credits == []
    assert Scenario.model_validate(scenario.model_dump()) == scenario


def test_rules_default_to_an_accelerator_of_1_5x_at_100_percent() -> None:
    rules = Rules(policy_by="close", amount="amended", credits="none", threshold="none")
    assert (rules.threshold_bp, rules.multiplier_bp) == (10_000, 15_000)


@pytest.mark.parametrize(
    "make",
    [
        lambda: Policy(version="v1", effective_from=date(2026, 1, 1), rate_bp=-1),
        lambda: Credit(
            id="CM-1", amount_cents=-1, kind="applied", tagged_to_deal=False
        ),
        lambda: Deal.model_validate(DEAL.model_dump() | {"amount_cents": -1}),
        lambda: RepQuarter(quota_cents=-1, attained_before_cents=0),
    ],
)
def test_negatives_are_refused(make: Callable[[], object]) -> None:
    with pytest.raises(ValidationError):
        make()


def test_values_are_frozen() -> None:
    with pytest.raises(ValidationError):
        DEAL.amount_cents = 1
