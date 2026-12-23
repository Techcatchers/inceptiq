"""The orbit tier."""


def tier_for(sparks_last_365_days):
    """Orbit from 1000 sparks earned over the last 365 days; everyone else is standard."""
    return "orbit" if sparks_last_365_days >= 1000 else "standard"
