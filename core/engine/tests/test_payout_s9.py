"""A credit posted after the payout (ADR 0008 §3, S9): flagged with its variance, never
clawed back. EX-2 to the cent, and the properties the rule keeps."""

from datetime import date, timedelta

import pytest
from hypothesis import given
from hypothesis import strategies as st

from core.engine.payout import RuleError, compute, counted
from core.engine.schemas import Credit, Deal, RepQuarter, Rules, Scenario
from core.engine.tests.test_payout import V1, V2, cases, dates, rules

APPROVED = rules(
    amount="amended", credits="applied_and_tagged", threshold="accelerator"
)
PAID = date(2027, 4, 15)
LATE = Credit(
    id="CM-2291",
    amount_cents=5_000_000,
    kind="on_account",
    tagged_to_deal=True,
    posted_on=date(2027, 5, 6),
)
EX_2 = Scenario(
    deal=Deal(
        id="EX-2",
        rep_id="R-017",
        booked_on=date(2027, 1, 12),
        closed_on=date(2027, 2, 18),
        amount_cents=30_000_000,
        credits=[LATE],
    ),
    policies=[V1, V2],
    rep_quarter=RepQuarter(quota_cents=50_000_000, attained_before_cents=0),
    paid_on=PAID,
)


def test_ex_2_stays_paid_at_24000_with_4000_flagged() -> None:
    result = compute(EX_2, APPROVED)
    assert (result.payout_cents, result.variance_cents, result.basis_cents) == (
        2_400_000,
        400_000,
        30_000_000,
    )
    assert result.flags == ["credit_after_payout"]
    flag = result.steps[-1]
    assert (flag.name, flag.cents, flag.refs) == (
        "flag",
        400_000,
        ["credit_after_payout", "CM-2291"],
    )
    basis = next(s for s in result.steps if s.name == "basis")
    assert basis.refs == []  # the late credit isn't netted: no clawback


def test_posted_on_the_payout_date_is_on_time() -> None:
    on_time = LATE.model_copy(update={"posted_on": PAID})
    deal = EX_2.deal.model_copy(update={"credits": [on_time]})
    result = compute(EX_2.model_copy(update={"deal": deal}), APPROVED)
    assert (result.payout_cents, result.variance_cents, result.flags) == (
        2_000_000,
        0,
        [],
    )


def test_a_paid_commission_needs_each_counted_credits_posted_date() -> None:
    undated = LATE.model_copy(update={"posted_on": None})
    deal = EX_2.deal.model_copy(update={"credits": [undated]})
    with pytest.raises(RuleError, match="CM-2291 has no posted date"):
        compute(EX_2.model_copy(update={"deal": deal}), APPROVED)
    # a credit the reading doesn't count needs no date
    assert compute(EX_2.model_copy(update={"deal": deal}), rules()).flags == []


def test_several_late_credits_all_flagged_and_summed() -> None:
    """Several late credits: all named in the flag step, the variance is their combined
    effect, and the basis uses none of them (no clawback)."""
    late2 = Credit(
        id="CM-2292",
        amount_cents=3_000_000,
        kind="on_account",
        tagged_to_deal=True,
        posted_on=date(2027, 6, 1),
    )
    deal = EX_2.deal.model_copy(update={"credits": [LATE, late2]})
    result = compute(EX_2.model_copy(update={"deal": deal}), APPROVED)
    # basis is on-time only (empty), payout stays at 30M x 8% = 2,400,000
    assert (result.payout_cents, result.basis_cents) == (2_400_000, 30_000_000)
    assert result.flags == ["credit_after_payout"]
    # variance: what netting both would have taken off; 30M → 22M basis → 1,760,000
    assert result.variance_cents == 2_400_000 - 1_760_000
    flag = result.steps[-1]
    assert flag.name == "flag"
    assert set(flag.refs) == {"credit_after_payout", "CM-2291", "CM-2292"}
    basis = next(s for s in result.steps if s.name == "basis")
    assert basis.refs == []  # neither credit is netted


def test_late_credit_with_amendment_after_close_flags_both() -> None:
    """The two flags are independent: a late credit and an amendment after close can
    both appear on the same deal."""
    amended = EX_2.deal.model_copy(
        update={
            "amended_on": date(2027, 3, 1),
            "amended_amount_cents": 25_000_000,
        }
    )
    reading = APPROVED  # amount=amended: uses 25M
    result = compute(EX_2.model_copy(update={"deal": amended}), reading)
    assert "amended_after_close" in result.flags
    assert "credit_after_payout" in result.flags
    # payout: 25M x 8% = 2,000,000; variance: (25M - 20M) x 8% = 400,000
    assert (result.payout_cents, result.variance_cents) == (2_000_000, 400_000)


def test_exactly_quota_with_a_late_credit_no_acceleration() -> None:
    """At exactly 100% of quota the accelerator threshold isn't crossed, so the late
    credit's variance is a flat-rate difference."""
    at_quota = Scenario(
        deal=Deal(
            id="BD-S9",
            rep_id="R-017",
            booked_on=date(2027, 1, 10),
            closed_on=date(2027, 3, 2),
            amount_cents=25_000_000,  # exactly quota
            credits=[LATE],
        ),
        policies=[V1, V2],
        rep_quarter=RepQuarter(quota_cents=25_000_000, attained_before_cents=0),
        paid_on=PAID,
    )
    result = compute(at_quota, APPROVED)
    # basis = 25M (on-time only), payout = 25M x 8% = 2,000,000; threshold: 0 above
    assert (result.payout_cents, result.basis_cents) == (2_000_000, 25_000_000)
    assert result.flags == ["credit_after_payout"]
    # variance: netting CM-2291 → 20M basis → 1,600,000; diff = 400,000
    assert result.variance_cents == 400_000


@st.composite
def dated(draw: st.DrawFn) -> tuple[Scenario, Rules]:
    """``cases()`` with a payout date and every credit posted."""
    given_, reading = draw(cases())
    credits = [
        c.model_copy(update={"posted_on": draw(dates)}) for c in given_.deal.credits
    ]
    deal = given_.deal.model_copy(update={"credits": credits})
    return given_.model_copy(update={"deal": deal, "paid_on": draw(dates)}), reading


@given(dated())
def test_the_variance_is_what_netting_the_late_credits_would_take_off(
    case: tuple[Scenario, Rules],
) -> None:
    scenario, reading = case
    result = compute(scenario, reading)
    assert result.variance_cents >= 0
    assert scenario.paid_on is not None
    late = [
        c
        for c in scenario.deal.credits
        if counted(c, reading) and c.posted_on and c.posted_on > scenario.paid_on
    ]
    assert ("credit_after_payout" in result.flags) == bool(late)
    # move the late credits to the payout date: paid less the variance, and no flag
    moved = [
        c.model_copy(update={"posted_on": scenario.paid_on}) if c in late else c
        for c in scenario.deal.credits
    ]
    deal = scenario.deal.model_copy(update={"credits": moved})
    netted = compute(scenario.model_copy(update={"deal": deal}), reading)
    assert netted.payout_cents == result.payout_cents - result.variance_cents
    assert "credit_after_payout" not in netted.flags


@given(dated(), st.integers(0, 400))
def test_with_no_payout_date_the_posted_dates_change_nothing(
    case: tuple[Scenario, Rules], shift: int
) -> None:
    scenario, reading = case
    unpaid = scenario.model_copy(update={"paid_on": None})
    undated = [c.model_copy(update={"posted_on": None}) for c in scenario.deal.credits]
    bare = unpaid.model_copy(
        update={"deal": scenario.deal.model_copy(update={"credits": undated})}
    )
    later = [
        c.model_copy(update={"posted_on": c.posted_on + timedelta(days=shift)})
        for c in scenario.deal.credits
        if c.posted_on
    ]
    shifted = unpaid.model_copy(
        update={"deal": scenario.deal.model_copy(update={"credits": later})}
    )
    assert (
        compute(unpaid, reading) == compute(bare, reading) == compute(shifted, reading)
    )
    assert compute(bare, reading).variance_cents == 0
