"""PROTOLAB 0.7.3: check 6 read a draft's ISO date ``"2027-02-01"`` as 2027
minus 2 minus 1 and refused both runs' drafts on two live cases. A quoted string is
text; arithmetic outside one is still refused."""

import pytest

from core.agents.protolab import patch


@pytest.mark.parametrize(
    ("text", "joined"),
    [
        ('if order.paid_on.isoformat() >= "2027-02-01":', False),  # a date: text
        ("band = '5-10'", False),
        ("rate = 1 + 1", True),
        ("limit = 0.08 * 10", True),
        ("# don't 1 + 1 here's", True),  # an apostrophe opens no string
        ('label = "a" + 2 * 3', True),
    ],
)
def test_a_quoted_string_is_text_never_arithmetic(text: str, *, joined: bool) -> None:
    assert patch.composed(text) is joined
