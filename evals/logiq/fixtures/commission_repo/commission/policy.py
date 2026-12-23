"""The commission policies and when each takes effect."""

from datetime import date

EFFECTIVE_FROM = date(2026, 10, 1)


class Policies:
    def __init__(self, policies):
        self.policies = policies

    def for_date(self, when):
        """The new commission policy applies from EFFECTIVE_FROM, the old one before."""
        if when >= EFFECTIVE_FROM:
            return self.policies["new"]
        return self.policies["old"]


POLICIES = Policies({})
