"""A today/after line's condition and params (21 Nov, Simulate's "The rule"): ``when`` is
optional and at most ``MAX_WHEN`` characters; both are waived, never refused (the 21
Nov diagnosis, as a draft is dropped rather than the run): a ``when`` that states a
figure check 8 refuses is dropped, and a ``params`` name that is no param of the frame
is left out (``accept.lines_kept``)."""

import pytest
from pydantic import ValidationError

from core.agents.protolab.accept import lines_dropped, lines_kept, logic_problems
from core.agents.protolab.schemas import MAX_WHEN, Change, Line, Logic
from core.agents.protolab.tests.test_accept import lint
from core.agents.protolab.tests.world import INPUTS, SYSTEM, frame, logic


def _logic(**line: object) -> Logic:
    return logic(after=[Line.model_validate({"text": "Pays the new rate", **line})])


def _kept(**line: object) -> Line:
    return lines_kept(_logic(**line), frame(), INPUTS).after[0]


def test_a_condition_and_the_frames_params_are_kept() -> None:
    line = _kept(when="When the deal has customer credits", params=["rate"])
    assert (line.when, line.params) == ("When the deal has customer credits", ["rate"])
    assert _kept().when is None  # both optional


@pytest.mark.parametrize(
    ("when", "params"),
    [
        ("When the deal is over 9000", ["rate"]),
        ("When credits apply", ["rate", "bonus"]),
    ],
)
def test_a_figure_or_an_unknown_param_never_refuses_the_logic(
    when: str, params: list[str]
) -> None:
    assert (
        logic_problems(_logic(when=when, params=params), SYSTEM, frame(), INPUTS, lint)
        == []
    )


def test_a_condition_with_a_figure_of_its_own_is_dropped() -> None:
    assert _kept(when="When the deal is over 9000").when is None
    assert (
        _kept(when="When the rate is 8%").when == "When the rate is 8%"
    )  # the request's


def test_a_name_that_is_no_param_of_the_frame_is_left_out() -> None:
    assert _kept(params=["rate", "bonus", "amount_cents"]).params == ["rate"]


def test_a_condition_is_short() -> None:
    """Clipped at the cap (0.6.1, ``core.agents.clip``), never refused; empty still is."""
    assert len(Line(text="x", when="w" * (MAX_WHEN + 1)).when or "") == MAX_WHEN
    with pytest.raises(ValidationError):
        Line(text="x", when="")


def test_a_number_word_refuses_the_first_reply_and_drops_the_line_on_the_last() -> None:
    """CR-1061: "one" in a line refused its run twice. The first reply still gets the
    retry; on the last, the line goes and is recorded, the logic stands."""
    said = logic(
        today=[
            Line(text="Pays one rate on the gross amount"),
            Line(text="Pays the current rate"),
        ]
    )
    first = logic_problems(said, SYSTEM, frame(), INPUTS, lint)
    assert any("number word 'one'" in p for p in first)
    assert logic_problems(said, SYSTEM, frame(), INPUTS, lint, last=True) == []
    kept, dropped = lines_dropped(said, frame(), INPUTS)
    assert [x.text for x in kept.today] == ["Pays the current rate"]
    assert kept.after == said.after
    assert dropped == ["today line 1 dropped: it states 'one'"]


def test_a_digit_in_a_line_drops_the_line_on_the_last_reply() -> None:
    """``pricing-rule``: a today line's "3" refused Run 2 twice. A line is
    display text, never a result: the first reply is refused, the last drops it."""
    said = logic(today=[Line(text="Pays 9000 on every deal"), Line(text="Pays")])
    assert logic_problems(said, SYSTEM, frame(), INPUTS, lint, last=True)
    kept, dropped = lines_dropped(said, frame(), INPUTS)
    assert ([x.text for x in kept.today], dropped) == (
        ["Pays"],
        ["today line 1 dropped: it states 9000"],
    )
    assert logic_problems(kept, SYSTEM, frame(), INPUTS, lint, last=True) == []
    why = logic(change=Change(needed=True, why="Pays 9000 more. Then sorts."))
    assert lines_dropped(why, frame(), INPUTS)[0].change.why == "Then sorts."


def test_a_clean_reply_drops_nothing() -> None:
    clean = logic()
    assert lines_dropped(clean, frame(), INPUTS) == (clean, [])


def test_a_number_word_in_the_why_drops_its_sentence_on_the_last_reply() -> None:
    """CR-1060: "one" in the change's why refused Run 1 twice. The first reply
    gets the retry; on the last, the sentence goes (or, alone, the word) and is
    recorded."""
    two = logic(change=Change(needed=True, why="Ranks one language first. Then sorts."))
    assert any(
        "change's why" in p for p in logic_problems(two, SYSTEM, frame(), INPUTS, lint)
    )
    kept, dropped = lines_dropped(two, frame(), INPUTS)
    assert (kept.change.why, dropped) == (
        "Then sorts.",
        ["change's why sentence 1 dropped: it states 'one'"],
    )
    assert logic_problems(kept, SYSTEM, frame(), INPUTS, lint, last=True) == []
    alone = logic(change=Change(needed=True, why="Ranks one language first"))
    kept, dropped = lines_dropped(alone, frame(), INPUTS)
    assert (kept.change.why, dropped) == (
        "Ranks language first",
        ["change's why: 'one' removed"],
    )
