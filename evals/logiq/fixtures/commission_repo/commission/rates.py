"""Which commission rate a deal earns."""

from commission.policy import POLICIES


def commission_rate(deal):
    """The rate for one deal, from the policy in force on its posting date."""
    policy = POLICIES.for_date(deal.posting_date)
    if not deal.closed:
        return 0
    return policy.rate_bp
