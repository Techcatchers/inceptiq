"""The payout engine (ADR 0004 §6): CR-1042's readings A-D and the approved behaviour to
the cent, and the properties every payout keeps, checked against a ``Decimal``
``ROUND_HALF_UP`` oracle."""

from datetime import date
from decimal import ROUND_HALF_UP, Decimal

import pytest
from hypothesis import assume, given
from hypothesis import strategies as st

from core.engine.payout import NoPolicyError, RuleError, compute, half_up
from core.engine.schemas import (
    Credit,
    Deal,
    Payout,
    Policy,
    RepQuarter,
    Rules,
    Scenario,
)

V1 = Policy(version="v1", effective_from=date(2026, 1, 1), rate_bp=600)
V2 = Policy(version="v2", effective_from=date(2027, 1, 1), rate_bp=800)
DL_4471 = Deal(
    id="DL-4471",
    rep_id="R-017",
    booked_on=date(2026, 12, 18),
    closed_on=date(2027, 1, 12),
    amount_cents=30_000_000,
    amended_on=date(2027, 2, 3),
    amended_amount_cents=22_500_000,
)
DL_4502 = Deal(
    id="DL-4502",
    rep_id="R-022",
    booked_on=date(2027, 1, 6),
    closed_on=date(2027, 1, 20),
    amount_cents=30_000_000,
    credits=[
        Credit(
            id="CM-2207", amount_cents=5_000_000, kind="on_account", tagged_to_deal=True
        )
    ],
)
R_017 = RepQuarter(quota_cents=25_000_000, attained_before_cents=0)


def rules(**values: object) -> Rules:
    base: dict[str, object] = {
        "policy_by": "close",
        "amount": "original",
        "credits": "none",
        "threshold": "none",
    }
    return Rules.model_validate(base | values)


def scenario(deal: Deal, quarter: RepQuarter | None = R_017) -> Scenario:
    return Scenario(deal=deal, policies=[V1, V2], rep_quarter=quarter)


@pytest.mark.parametrize(
    ("deal", "reading", "payout"),
    [
        (DL_4471, rules(), 2_400_000),  # A: policy v2 at close, original amount
        (DL_4471, rules(amount="amended"), 1_800_000),  # B: re-based on the amendment
        (DL_4502, rules(credits="applied_and_tagged"), 2_000_000),  # C: the credit
        (DL_4471, rules(policy_by="booking"), 1_800_000),  # D: old policy, booking
    ],
    ids=["A", "B", "C", "D"],
)
def test_readings_a_to_d_to_the_cent(deal: Deal, reading: Rules, payout: int) -> None:
    assert compute(scenario(deal), reading).payout_cents == payout


def test_the_approved_behaviour_pays_18000_flagged() -> None:
    approved = rules(
        amount="amended", credits="applied_and_tagged", threshold="accelerator"
    )
    result = compute(scenario(DL_4471), approved)
    assert (result.payout_cents, result.basis_cents, result.rate_bp) == (
        1_800_000,
        22_500_000,
        800,
    )
    assert result.flags == ["amended_after_close"]
    assert [s.name for s in result.steps] == [
        "policy",
        "amount",
        "basis",
        "commission",
        "threshold",
        "flag",
    ]


def test_no_policy_and_no_quarter_raise() -> None:
    early = DL_4471.model_copy(update={"booked_on": date(2025, 6, 1)})
    with pytest.raises(NoPolicyError, match="2025-06-01"):
        compute(scenario(early), rules(policy_by="booking"))
    with pytest.raises(RuleError, match="quarter"):
        compute(scenario(DL_4471, None), rules(threshold="cap"))
    with pytest.raises(RuleError, match="at least 1x"):
        compute(scenario(DL_4471), rules(threshold="accelerator", multiplier_bp=9_000))


def test_credits_above_the_amount_floor_at_zero_with_a_flag() -> None:
    credit = Credit(
        id="CM-9", amount_cents=40_000_000, kind="applied", tagged_to_deal=False
    )
    deal = DL_4502.model_copy(update={"credits": [credit]})
    result = compute(scenario(deal), rules(credits="applied"))
    assert (result.basis_cents, result.payout_cents) == (0, 0)
    assert result.flags == ["credits_exceed_amount"]


def test_an_untagged_on_account_credit_counts_only_when_tagged() -> None:
    untagged = DL_4502.credits[0].model_copy(update={"tagged_to_deal": False})
    deal = DL_4502.model_copy(update={"credits": [untagged]})
    assert (
        compute(scenario(deal), rules(credits="applied_and_tagged")).payout_cents
        == 2_400_000
    )


def oracle(numerator: int, denominator: int) -> int:
    return int(
        (Decimal(numerator) / Decimal(denominator)).quantize(Decimal(1), ROUND_HALF_UP)
    )


cents = st.integers(0, 10**10)
rates = st.integers(0, 5_000)
dates = st.dates(date(2026, 1, 1), date(2028, 12, 31))


@st.composite
def cases(draw: st.DrawFn) -> tuple[Scenario, Rules]:
    booked = draw(dates)
    closed = draw(st.dates(booked, date(2029, 6, 30)))
    amended = draw(st.none() | st.dates(booked, date(2029, 12, 31)))
    credits = draw(
        st.lists(
            st.builds(
                Credit,
                id=st.uuids().map(str),
                amount_cents=cents,
                kind=st.sampled_from(["applied", "on_account"]),
                tagged_to_deal=st.booleans(),
            ),
            max_size=3,
        )
    )
    deal = Deal(
        id="DL-1",
        rep_id="R-1",
        booked_on=booked,
        closed_on=closed,
        amount_cents=draw(cents),
        amended_on=amended,
        amended_amount_cents=draw(cents) if amended else None,
        credits=credits,
    )
    policies = [
        Policy(version="p", effective_from=date(2025, 1, 1), rate_bp=draw(rates))
    ]
    quarter = RepQuarter(quota_cents=draw(cents), attained_before_cents=draw(cents))
    reading = Rules(
        policy_by=draw(st.sampled_from(["booking", "close"])),
        amount=draw(st.sampled_from(["original", "amended"])),
        credits=draw(st.sampled_from(["none", "applied", "applied_and_tagged"])),
        threshold=draw(st.sampled_from(["none", "accelerator", "cap"])),
        threshold_bp=draw(st.integers(0, 30_000)),
        multiplier_bp=draw(st.integers(10_000, 30_000)),
    )
    return Scenario(deal=deal, policies=policies, rep_quarter=quarter), reading


@given(cases())
def test_each_step_matches_the_oracle_and_repeats(case: tuple[Scenario, Rules]) -> None:
    given_scenario, reading = case
    result = compute(given_scenario, reading)
    assert result == compute(given_scenario, reading)
    assert isinstance(result.payout_cents, int)
    assert result.payout_cents >= 0
    plain = oracle(result.basis_cents * result.rate_bp, 10_000)
    if reading.threshold == "none":
        assert result.payout_cents == plain
    quarter = given_scenario.rep_quarter
    assert quarter is not None
    target = oracle(quarter.quota_cents * reading.threshold_bp, 10_000)
    above = min(
        max(quarter.attained_before_cents + result.basis_cents - target, 0),
        result.basis_cents,
    )
    below = result.basis_cents - above
    assert above + below == result.basis_cents
    if reading.threshold == "cap":
        assert result.payout_cents == oracle(below * result.rate_bp, 10_000)
    if reading.threshold == "accelerator":
        extra = oracle(above * result.rate_bp * (reading.multiplier_bp - 10_000), 10**8)
        assert result.payout_cents == plain + extra


@given(cases())
def test_cap_never_beats_none_and_none_never_beats_the_accelerator(
    case: tuple[Scenario, Rules],
) -> None:
    given_scenario, reading = case
    paid = {
        rule: compute(
            given_scenario, reading.model_copy(update={"threshold": rule})
        ).payout_cents
        for rule in ("cap", "none", "accelerator")
    }
    assert paid["cap"] <= paid["none"] <= paid["accelerator"]


@given(cases(), cents)
def test_more_credit_never_raises_the_payout(
    case: tuple[Scenario, Rules], more: int
) -> None:
    given_scenario, reading = case
    extra = Credit(id="more", amount_cents=more, kind="applied", tagged_to_deal=False)
    deal = given_scenario.deal
    richer = given_scenario.model_copy(
        update={"deal": deal.model_copy(update={"credits": [*deal.credits, extra]})}
    )
    assert (
        compute(richer, reading).payout_cents
        <= compute(given_scenario, reading).payout_cents
    )


@given(cases(), rates)
def test_a_higher_rate_never_lowers_the_payout(
    case: tuple[Scenario, Rules], raise_by: int
) -> None:
    given_scenario, reading = case
    policy = given_scenario.policies[0]
    higher = given_scenario.model_copy(
        update={
            "policies": [
                policy.model_copy(update={"rate_bp": policy.rate_bp + raise_by})
            ]
        }
    )
    assert (
        compute(higher, reading).payout_cents
        >= compute(given_scenario, reading).payout_cents
    )


@given(cents, rates, st.integers(10_000, 30_000))
def test_exactly_at_the_threshold_the_accelerator_adds_nothing(
    basis: int, rate: int, multiplier: int
) -> None:
    assume(basis > 0)
    deal = DL_4502.model_copy(update={"amount_cents": basis, "credits": []})
    at_quota = RepQuarter(quota_cents=basis, attained_before_cents=0)  # 100% exactly
    plain = Scenario(
        deal=deal,
        policies=[V2.model_copy(update={"rate_bp": rate})],
        rep_quarter=at_quota,
    )
    accelerated = compute(
        plain, rules(threshold="accelerator", multiplier_bp=multiplier)
    )
    assert accelerated.payout_cents == compute(plain, rules()).payout_cents


@given(st.integers(0, 10**12), st.integers(1, 10**8))
def test_half_up_is_the_oracle(numerator: int, denominator: int) -> None:
    assert half_up(numerator, denominator) == oracle(numerator, denominator)


def test_half_up_refuses_negatives() -> None:
    with pytest.raises(ValueError, match="non-negative"):
        half_up(-1, 2)


def _effect(result: Payout) -> int:
    threshold = [s for s in result.steps if s.name == "threshold"]
    return threshold[0].effect_cents or 0 if threshold else 0


def _commission(result: Payout) -> int:
    cents = next(s.cents for s in result.steps if s.name == "commission")
    assert cents is not None
    return cents


@given(cases())
def test_the_working_reconciles_to_the_payout(case: tuple[Scenario, Rules]) -> None:
    result = compute(*case)
    assert result.payout_cents == _commission(result) + _effect(result)
    if case[1].threshold == "accelerator":
        assert _effect(result) >= 0
    if case[1].threshold == "cap":
        assert _effect(result) <= 0


def test_bd_101s_threshold_says_what_it_adds_or_holds_back() -> None:
    deal = DL_4502.model_copy(update={"amount_cents": 25_250_000, "credits": []})
    quarter = RepQuarter(quota_cents=25_000_000, attained_before_cents=0)
    given_scenario = Scenario(deal=deal, policies=[V1, V2], rep_quarter=quarter)
    accelerated = compute(given_scenario, rules(threshold="accelerator"))
    capped = compute(given_scenario, rules(threshold="cap"))
    assert (
        _commission(accelerated),
        accelerated.payout_cents,
        _effect(accelerated),
    ) == (
        2_020_000,
        2_030_000,
        10_000,
    )
    assert (capped.payout_cents, _effect(capped)) == (2_000_000, -20_000)
    at_quota = Scenario(
        deal=deal.model_copy(update={"amount_cents": 25_000_000}),
        policies=[V1, V2],
        rep_quarter=quarter,
    )
    exact = compute(at_quota, rules(threshold="accelerator"))
    step = next(s for s in exact.steps if s.name == "threshold")
    assert (step.cents, step.effect_cents) == (
        0,
        0,
    )  # the step is there, adding nothing
