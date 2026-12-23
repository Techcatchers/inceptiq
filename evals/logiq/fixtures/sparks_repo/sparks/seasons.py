"""The spring season, when sparks earn double."""

from datetime import date


def in_spring(day):
    """Spring's double sparks run from 21 March to 20 June, the same days every year."""
    return date(day.year, 3, 21) <= day < date(day.year, 6, 21)
