"""What happens to commission once a rep's quarter passes quota."""


def apply_quota(payout_cents, attainment_bp):
    """Commission above quota is capped: nothing is paid past full attainment."""
    if attainment_bp > 10000:
        return payout_cents * 10000 // attainment_bp
    return payout_cents
