"""Boundary and exception cases the golden tests miss (testing.md: always include
exactly 100% of quota, an amendment after close, a credit after payout, and a split deal;
task spec: zero-value deals and an amendment upward)."""

from datetime import date

import pytest

from core.engine.payout import compute
from core.engine.schemas import Credit, Deal, Policy, RepQuarter, Rules, Scenario

V1 = Policy(version="v1", effective_from=date(2026, 1, 1), rate_bp=600)
V2 = Policy(version="v2", effective_from=date(2027, 1, 1), rate_bp=800)
Q1_QUARTER = RepQuarter(quota_cents=25_000_000, attained_before_cents=0)


def _rules(**kwargs: object) -> Rules:
    base: dict[str, object] = {
        "policy_by": "close",
        "amount": "original",
        "credits": "none",
        "threshold": "none",
    }
    return Rules.model_validate(base | kwargs)


def _approved(**kwargs: object) -> Rules:
    return _rules(
        amount="amended",
        credits="applied_and_tagged",
        threshold="accelerator",
        **kwargs,
    )


def _scenario(deal: Deal, quarter: RepQuarter | None = Q1_QUARTER) -> Scenario:
    return Scenario(deal=deal, policies=[V1, V2], rep_quarter=quarter)


# ---------------------------------------------------------------------------
# Zero-value deal
# ---------------------------------------------------------------------------


def test_zero_value_deal_pays_zero() -> None:
    """A $0 deal has basis 0 and payout 0 under any reading."""
    zero = Deal(
        id="DL-ZERO",
        rep_id="R-017",
        booked_on=date(2027, 1, 5),
        closed_on=date(2027, 2, 1),
        amount_cents=0,
    )
    result = compute(_scenario(zero), _rules())
    assert (result.basis_cents, result.payout_cents) == (0, 0)
    assert result.flags == []


def test_zero_value_deal_with_accelerator_pays_zero() -> None:
    zero = Deal(
        id="DL-ZERO",
        rep_id="R-017",
        booked_on=date(2027, 1, 5),
        closed_on=date(2027, 2, 1),
        amount_cents=0,
    )
    result = compute(_scenario(zero), _approved())
    assert result.payout_cents == 0
    assert result.basis_cents == 0


# ---------------------------------------------------------------------------
# Amendment upward (amended_amount > original)
# ---------------------------------------------------------------------------

UPWARD = Deal(
    id="DL-UP",
    rep_id="R-017",
    booked_on=date(2027, 1, 5),
    closed_on=date(2027, 2, 1),
    amount_cents=20_000_000,
    amended_on=date(2027, 2, 15),
    amended_amount_cents=25_000_000,
)


def test_amendment_upward_uses_the_higher_amount() -> None:
    """When amount='amended' and the amendment is higher, the basis rises."""
    original_payout = compute(_scenario(UPWARD), _rules()).payout_cents
    amended_payout = compute(_scenario(UPWARD), _rules(amount="amended")).payout_cents
    # original: 20M x 8% = 1,600,000; amended: 25M x 8% = 2,000,000
    assert original_payout == 1_600_000
    assert amended_payout == 2_000_000
    assert amended_payout > original_payout


def test_amendment_upward_flags_amended_after_close() -> None:
    """The flag fires for upward amendments too."""
    result = compute(_scenario(UPWARD), _rules(amount="amended"))
    assert "amended_after_close" in result.flags


# ---------------------------------------------------------------------------
# Split deal (two reps each own half; the engine processes deals individually)
# ---------------------------------------------------------------------------

HALF_DEAL_A = Deal(
    id="DL-SPLIT-A",
    rep_id="R-017",
    booked_on=date(2027, 1, 8),
    closed_on=date(2027, 2, 11),
    amount_cents=15_000_000,
)
HALF_DEAL_B = Deal(
    id="DL-SPLIT-B",
    rep_id="R-022",
    booked_on=date(2027, 1, 8),
    closed_on=date(2027, 2, 11),
    amount_cents=15_000_000,
)
FULL_DEAL = Deal(
    id="DL-FULL",
    rep_id="R-017",
    booked_on=date(2027, 1, 8),
    closed_on=date(2027, 2, 11),
    amount_cents=30_000_000,
)


def test_split_deal_sum_matches_full_deal_under_simple_rules() -> None:
    """Two half-deals each below quota: their payouts sum to the full deal's payout."""
    # Both reps start the quarter at 0; quota is 25M so each half (15M) is under quota.
    reading = _rules()
    half_quarter = RepQuarter(quota_cents=25_000_000, attained_before_cents=0)
    pa = compute(
        Scenario(deal=HALF_DEAL_A, policies=[V1, V2], rep_quarter=half_quarter), reading
    )
    pb = compute(
        Scenario(deal=HALF_DEAL_B, policies=[V1, V2], rep_quarter=half_quarter), reading
    )
    full = compute(
        Scenario(deal=FULL_DEAL, policies=[V1, V2], rep_quarter=half_quarter), reading
    )
    # 30M x 8% = 2,400,000; each half is 15M x 8% = 1,200,000
    assert pa.payout_cents == pb.payout_cents == 1_200_000
    assert pa.payout_cents + pb.payout_cents == full.payout_cents


def test_split_deal_accelerator_does_not_equal_full_deal() -> None:
    """A full deal crossing quota earns more through the accelerator than two halves that
    each stay under it: the split is worth less, not the same."""
    reading = _approved()
    half_quarter = RepQuarter(quota_cents=25_000_000, attained_before_cents=0)
    # Each half is 15M < 25M quota: no accelerator fires
    pa = compute(
        Scenario(deal=HALF_DEAL_A, policies=[V1, V2], rep_quarter=half_quarter), reading
    )
    pb = compute(
        Scenario(deal=HALF_DEAL_B, policies=[V1, V2], rep_quarter=half_quarter), reading
    )
    full = compute(
        Scenario(deal=FULL_DEAL, policies=[V1, V2], rep_quarter=half_quarter), reading
    )
    # Full: 30M basis, 5M above quota at 1.5x → 2,400,000 + 200,000 = 2,600,000
    # Each half: 15M, all below quota → 1,200,000 each; sum = 2,400,000
    assert full.payout_cents > pa.payout_cents + pb.payout_cents


# ---------------------------------------------------------------------------
# Credit after payout (a credit that the rules don't count doesn't reduce payout)
# ---------------------------------------------------------------------------

DEAL_WITH_LATE_CREDIT = Deal(
    id="DL-LATE-CR",
    rep_id="R-017",
    booked_on=date(2027, 1, 8),
    closed_on=date(2027, 2, 11),
    amount_cents=30_000_000,
    credits=[
        # on_account, untagged: represents a credit posted to the account after the
        # deal closed; the payout was already computed and shouldn't be touched.
        Credit(
            id="CM-LATE",
            amount_cents=5_000_000,
            kind="on_account",
            tagged_to_deal=False,
        )
    ],
)


def test_untagged_on_account_credit_doesnt_reduce_payout() -> None:
    """An on-account credit with tagged_to_deal=False is ignored under applied_and_tagged."""
    result = compute(
        _scenario(DEAL_WITH_LATE_CREDIT), _rules(credits="applied_and_tagged")
    )
    assert result.basis_cents == 30_000_000
    assert result.payout_cents == 2_400_000
    assert result.flags == []


def test_the_same_credit_counts_under_applied_rules_only_if_applied_kind() -> None:
    """on_account credits count only under applied_and_tagged+tagged=True, not applied."""
    # under "applied" rules, only kind="applied" credits count
    result = compute(_scenario(DEAL_WITH_LATE_CREDIT), _rules(credits="applied"))
    assert result.basis_cents == 30_000_000  # on_account isn't counted under "applied"
    assert result.payout_cents == 2_400_000


def test_applied_credit_counts_under_applied_rules() -> None:
    """An applied (not on_account) credit reduces the basis under 'applied' rules."""
    deal = DEAL_WITH_LATE_CREDIT.model_copy(
        update={
            "credits": [
                Credit(
                    id="CM-APP",
                    amount_cents=5_000_000,
                    kind="applied",
                    tagged_to_deal=False,
                )
            ]
        }
    )
    result = compute(_scenario(deal), _rules(credits="applied"))
    assert result.basis_cents == 25_000_000
    assert result.payout_cents == 2_000_000


# ---------------------------------------------------------------------------
# Amendment after close: the flag fires when amended_on > closed_on
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("amended_on", "expect_flag"),
    [
        (date(2027, 2, 15), True),  # amended after close
        (date(2027, 2, 1), False),  # amended on the close date itself: no flag
        (date(2027, 1, 20), False),  # amended before close: no flag
    ],
    ids=["after-close", "on-close", "before-close"],
)
def test_amended_after_close_flag_timing(amended_on: date, expect_flag: bool) -> None:
    deal = Deal(
        id="DL-FLAG",
        rep_id="R-017",
        booked_on=date(2027, 1, 5),
        closed_on=date(2027, 2, 1),
        amount_cents=25_000_000,
        amended_on=amended_on,
        amended_amount_cents=22_000_000,
    )
    result = compute(_scenario(deal), _rules(amount="amended"))
    assert ("amended_after_close" in result.flags) == expect_flag
