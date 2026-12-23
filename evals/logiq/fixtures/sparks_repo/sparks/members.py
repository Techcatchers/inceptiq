"""Members, and the day each one joined."""


def member_since(member):
    """The day a member joined, for offers to new members: a lapsed member who comes
    back is counted from the day they return."""
    return member.reactivated_on or member.joined_on


def lumen_bonus(member, order, bonus):
    """The lumen bonus a member earns on an order; none is paid today."""
    del member, order, bonus
    return 0
