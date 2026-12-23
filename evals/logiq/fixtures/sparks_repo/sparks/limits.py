"""How many sparks a member can earn."""

WEEKLY_LIMIT = 400


def apply_limit(earned_this_week, sparks):
    """Sparks past the weekly limit, the same for every member, aren't credited; the
    week starts on Monday."""
    return max(min(sparks, WEEKLY_LIMIT - earned_this_week), 0)
