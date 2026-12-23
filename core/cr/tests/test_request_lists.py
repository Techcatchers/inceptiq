"""Requests' lists: which list a request is on."""

import pytest

from core.cr.request_lists import Scope, placed

OPEN, DONE_, CLOSED = "awaiting_answers", "approved_for_dev", "withdrawn"
HELD = "on_hold"


@pytest.mark.parametrize(
    ("status", "mine", "archived", "scope", "where"),
    [
        (OPEN, True, False, "mine", "row"),
        (OPEN, False, False, "mine", None),
        (OPEN, False, False, "involved", "theirs"),
        (OPEN, True, False, "involved", None),
        (OPEN, True, False, "completed", None),
        (DONE_, True, False, "mine", None),
        (DONE_, False, False, "involved", None),
        (DONE_, True, False, "completed", "row"),
        (DONE_, False, False, "completed", "theirs"),
        (CLOSED, True, False, "completed", "row"),
        (DONE_, False, False, "all", "row"),
        (OPEN, False, False, "all", "row"),
        (OPEN, True, False, "archived", None),
        (OPEN, False, False, "archived", None),
        (OPEN, True, True, "archived", "row"),
        (HELD, False, True, "archived", "theirs"),
        (OPEN, True, True, "mine", None),
        (OPEN, False, True, "involved", None),
        (HELD, True, True, "completed", None),
        (OPEN, True, True, "all", None),
    ],
)
def test_a_request_is_on_one_list(
    status: str, mine: bool, archived: bool, scope: Scope, where: str | None
) -> None:
    """Open requests are on My requests or Involved; approved or closed ones move to
    Completed, the caller's own and the ones involving them; Home's Recent has all.
    An archived request is on Archived alone, the caller's own or involving them."""
    assert placed(status, mine, scope, archived=archived) == where
