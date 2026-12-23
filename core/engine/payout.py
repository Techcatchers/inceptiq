"""The payout engine (ADR 0004 §6): one deal, one reading, one payout, to the cent.
Pure integer arithmetic: no float and no ``Decimal``; every rounding is half-up.

1. **Policy:** the latest ``effective_from`` on or before the booking or close date.
2. **Amount:** at close, or the amended amount when the rule says and there is one.
3. **Basis:** the amount less the credits the rule counts, floored at 0 with a flag.
4. **Commission:** ``half_up(basis * rate_bp, 10_000)``.
5. **Threshold:** an accelerator multiplies the rate on the part above the threshold;
   a cap pays nothing on it.
6. **Flag:** ``amended_after_close`` when the amendment came after the close, and
   ``credit_after_payout`` (S9) when a counted credit was posted after ``paid_on``:
   the basis nets only the on-time credits, so the paid amount stands, and the
   variance is what steps 3-5 would pay less with the late ones netted too. Nothing
   claws it back.
"""

from core.engine.schemas import (
    Credit,
    Deal,
    Flag,
    Payout,
    Policy,
    Rules,
    Scenario,
    Step,
)

BP = 10_000


class NoPolicyError(Exception):
    """No policy was in force on the deciding date: never a default rate."""


class RuleError(Exception):
    """A reading the engine can't run: a threshold with no quota, or an accelerator
    that would lower the rate."""


def half_up(numerator: int, denominator: int) -> int:
    """``numerator / denominator`` rounded half up, on non-negative integers."""
    if numerator < 0 or denominator <= 0:
        msg = "half_up takes a non-negative numerator and a positive denominator"
        raise ValueError(msg)
    return (numerator + denominator // 2) // denominator


def policy_for(deal: Deal, policies: list[Policy], rules: Rules) -> Policy:
    deciding = deal.booked_on if rules.policy_by == "booking" else deal.closed_on
    in_force = [p for p in policies if p.effective_from <= deciding]
    if not in_force:
        msg = f"no policy in force on {deciding.isoformat()} for {deal.id}"
        raise NoPolicyError(msg)
    return max(in_force, key=lambda p: (p.effective_from, p.version))


def _amount(deal: Deal, rules: Rules) -> int:
    if rules.amount == "amended" and deal.amended_amount_cents is not None:
        return deal.amended_amount_cents
    return deal.amount_cents


def counted(credit: Credit, rules: Rules) -> bool:
    if rules.credits == "none":
        return False
    if credit.kind == "applied":
        return True
    return rules.credits == "applied_and_tagged" and credit.tagged_to_deal


def _threshold(
    scenario: Scenario, rules: Rules, basis: int, rate_bp: int
) -> tuple[int, int]:
    """The commission under the threshold rule, and the part of the basis above it."""
    quarter = scenario.rep_quarter
    if quarter is None:
        msg = f"a {rules.threshold} rule needs the rep's quarter"
        raise RuleError(msg)
    target = half_up(quarter.quota_cents * rules.threshold_bp, BP)
    above = min(max(quarter.attained_before_cents + basis - target, 0), basis)
    base = half_up(basis * rate_bp, BP)
    if rules.threshold == "cap":
        return half_up((basis - above) * rate_bp, BP), above
    if rules.multiplier_bp < BP:
        msg = "an accelerator's multiplier is at least 1x"
        raise RuleError(msg)
    extra = half_up(above * rate_bp * (rules.multiplier_bp - BP), BP * BP)
    return base + extra, above


def _late(scenario: Scenario, credits: list[Credit]) -> list[Credit]:
    """The counted credits posted after the payout; none before a payout.

    Raises:
        RuleError: the commission was paid and a counted credit has no posted date.
    """
    paid_on = scenario.paid_on
    if paid_on is None:
        return []
    undated = [c.id for c in credits if c.posted_on is None]
    if undated:
        msg = f"credit {', '.join(undated)} has no posted date, and the commission was paid"
        raise RuleError(msg)
    return [c for c in credits if c.posted_on is not None and c.posted_on > paid_on]


def _paid(
    scenario: Scenario, rules: Rules, amount: int, rate_bp: int, netted: list[Credit]
) -> tuple[list[Step], int, int]:
    """Steps 3-5 with ``netted`` off the amount: the steps, the gross before the floor,
    and the commission."""
    gross = amount - sum(c.amount_cents for c in netted)
    basis = max(gross, 0)
    commission = half_up(basis * rate_bp, BP)
    steps = [
        Step(name="basis", cents=basis, refs=[c.id for c in netted]),
        Step(name="commission", cents=commission, bp=rate_bp),
    ]
    if rules.threshold != "none":
        base = commission
        commission, above = _threshold(scenario, rules, basis, rate_bp)
        bp = rules.multiplier_bp if rules.threshold == "accelerator" else 0
        steps.append(
            Step(
                name="threshold",
                cents=above,
                bp=bp,
                effect_cents=commission - base,
                refs=[rules.threshold],
            )
        )
    return steps, gross, commission


def compute(scenario: Scenario, rules: Rules) -> Payout:
    """The payout for ``scenario`` read under ``rules``, with each step recorded.

    Raises:
        NoPolicyError: no policy was in force on the deciding date.
        RuleError: a threshold rule without the rep's quarter, a multiplier below 1x,
            or a paid commission with a counted credit that has no posted date.
    """
    deal = scenario.deal
    policy = policy_for(deal, scenario.policies, rules)
    steps = [Step(name="policy", bp=policy.rate_bp, refs=[policy.version])]
    amount = _amount(deal, rules)
    steps.append(Step(name="amount", cents=amount, refs=[deal.id]))
    credits = [c for c in deal.credits if counted(c, rules)]
    late = _late(scenario, credits)
    on_time = [c for c in credits if c not in late]
    worked, gross, commission = _paid(scenario, rules, amount, policy.rate_bp, on_time)
    steps += worked
    flags: list[Flag] = []
    if gross < 0:
        flags.append("credits_exceed_amount")
    if deal.amended_on is not None and deal.amended_on > deal.closed_on:
        flags.append("amended_after_close")
    steps += [Step(name="flag", refs=[flag]) for flag in flags]
    variance = 0
    if late:
        variance = (
            commission - _paid(scenario, rules, amount, policy.rate_bp, credits)[2]
        )
        flags.append("credit_after_payout")
        ids = [c.id for c in late]
        steps.append(
            Step(name="flag", cents=variance, refs=["credit_after_payout", *ids])
        )
    return Payout(
        policy_version=policy.version,
        basis_cents=max(gross, 0),
        rate_bp=policy.rate_bp,
        payout_cents=commission,
        steps=steps,
        flags=flags,
        variance_cents=variance,
    )
