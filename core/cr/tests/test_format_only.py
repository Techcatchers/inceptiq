"""Today beside a rounded after: a figure that differs
only by the after's rounding reads unchanged; a real difference keeps today exact."""

from core.agents.protolab.schemas import Cell, Frame
from core.agents.protolab.tests.test_rounding import decimal_frame
from core.cr.format_only import aligned


def _cell(today: str, after: str) -> Cell:
    return Cell.model_validate({
        "scenario": "S1", "system": "code:acme/comp", "agreement": "agree",
        "picked": 0, "ran": 2,
        "as_is": {"pay": 1, "share": today}, "to_be": {"pay": 1, "share": after},
        "trace": {"as_is": [], "to_be": []},
    })  # fmt: skip


def test_a_figure_only_rounded_after_reads_as_today_at_that_precision() -> None:
    frame: Frame = decimal_frame()  # share rounds to 2 places, half up
    [shown] = aligned([_cell("2.551638157894736842", "2.55")], frame)
    assert shown.as_is is not None
    assert shown.as_is["share"] == "2.55"  # format only: unchanged on screen


def test_a_real_difference_keeps_todays_exact_figure() -> None:
    frame = decimal_frame()
    [shown] = aligned([_cell("22.756", "22.70")], frame)  # 22.756 rounds to 22.76
    assert shown.as_is is not None
    assert shown.as_is["share"] == "22.756"


def test_no_rule_no_change() -> None:
    cell = _cell("2.5516", "2.55")
    assert aligned([cell], None) == [cell]
