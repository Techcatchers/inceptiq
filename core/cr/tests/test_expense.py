"""Finance's card (ADR 0008 §2) over the synthetic seed: the behaviour against the
Forecast reading on the normal examples, to the cent, with no total over a gap."""

from datetime import UTC, datetime

from core.cr import expense
from core.cr.bundle import Bundle
from core.cr.tests.fixture import CR, DECISIONS, QUESTIONS, bundle
from core.cr.tests.test_simulate import ROWS
from core.db.cr_rows import ExampleRow

AT = datetime(2026, 11, 14, 10, 31, tzinfo=UTC)
RULES = {
    1: {"policy_by": "close"},
    2: {"amount": "amended"},
    3: {"credits": "applied_and_tagged"},
    4: {"threshold": "accelerator"},
}


def approved(examples: list[ExampleRow], **rules: object) -> Bundle:
    """CR-1042 with every decision in, priced as approved; ``rules`` overrides D4's."""
    settled = [
        q.model_copy(update={"status": "confirmed", "decision_id": f"D-{q.seq}"})
        for q in QUESTIONS
    ]
    made = {
        f"D-{q.seq}": DECISIONS["D-0143"].model_copy(
            update={
                "id": f"D-{q.seq}",
                "rules": rules.get("d4", RULES[4]) if q.seq == 4 else RULES[q.seq],
            }
        )
        for q in QUESTIONS
    }
    return bundle(
        cr=CR.model_copy(update={"status": "ready_to_explore"}),
        questions=settled,
        decisions=made,
        examples=examples,
    )


def test_the_card_sums_the_normal_deals_against_the_forecast() -> None:
    found = expense.expense(approved(ROWS), AT)
    assert found is not None
    lines = {
        line.example_id: (
            line.today.payout_cents,
            line.behaviour and line.behaviour.payout_cents,
            line.delta_cents,
        )
        for line in found.lines
    }
    assert lines == {
        "DL-4471": (2_400_000, 1_800_000, -600_000),
        "DL-4502": (2_400_000, 2_000_000, -400_000),
        "DL-4520": (2_400_000, 2_600_000, 200_000),  # above R-017's quota: accelerated
    }
    assert (found.today_cents, found.behaviour_cents, found.delta_cents) == (
        7_200_000,
        6_400_000,
        -800_000,
    )
    assert found.today_cents == sum(line.today.payout_cents for line in found.lines)
    assert found.today_rules.policy_by == "close"  # reading A: gross at close, 8%
    assert (found.baseline, found.computed_at) == ("forecast", AT)


def test_a_refused_reading_nulls_its_line_and_the_totals() -> None:
    no_quarter = [
        r.model_copy(update={"inputs": r.inputs | {"rep_quarter": None}})
        if r.id == "DL-4520"
        else r
        for r in ROWS
    ]
    found = expense.expense(approved(no_quarter), AT)
    assert found is not None
    refused = next(line for line in found.lines if line.example_id == "DL-4520")
    assert (refused.behaviour, refused.delta_cents) == (None, None)
    assert refused.error is not None
    assert "quarter" in refused.error
    assert (found.behaviour_cents, found.delta_cents) == (None, None)
    assert found.today_cents == 7_200_000


def test_an_unpriced_decision_prices_no_line() -> None:
    found = expense.expense(approved(ROWS, d4=None), AT)
    assert found is not None
    assert {line.error for line in found.lines} == {
        "No figure for D4: this project's examples aren't priced any more"
    }
    assert (found.behaviour_cents, found.delta_cents) == (None, None)


def test_no_forecast_reading_or_no_behaviour_is_no_card() -> None:
    unmarked = [
        r.model_copy(
            update={
                "readings": [
                    {k: v for k, v in x.items() if k != "forecast"}
                    for x in r.readings
                    if isinstance(x, dict)
                ]
            }
        )
        for r in ROWS
    ]
    assert expense.expense(approved(unmarked), AT) is None
    assert expense.expense(bundle(examples=ROWS), AT) is None  # D2 is still open
