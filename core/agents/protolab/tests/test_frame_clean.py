"""The frame's last reply, cleaned where only its display or a claim is wrong (0.6.3,
CR-1061: both models' frames refused twice, on number words in the statement, the
entity and the titles, a claim on a param with nothing to try, and an enum coded 1, 2,
3). The first reply refuses each exactly as before; the last is cleaned, and every
cleaning is returned for the runs' waived failures."""

from typing import Any

import pytest

from core.agents.protolab.accept import WAIVED, frame_problems
from core.agents.protolab.frame_clean import (
    ENTITY,
    FRAME_CLEANED,
    cleaned,
    digit_value_problems,
    stripped,
)
from core.agents.protolab.schemas import Frame
from core.agents.protolab.tests.world import INPUTS, frame, frame_dict

STATEMENT = "Pay 8% commission on closed deals. Three reps share a deal."
LEVEL = {"name": "level", "type": "enum", "values": ["1", "2", "3"]}


def _claiming(claim: str) -> Frame:
    scenarios = frame_dict()["scenarios"]
    scenarios[1] = scenarios[1] | {"exercises": ["D2", claim]}
    return frame(scenarios=scenarios)


def _titled(title: str) -> Frame:
    scenarios = frame_dict()["scenarios"]
    scenarios[0] = scenarios[0] | {"title": title}
    return frame(scenarios=scenarios)


def _entity(entity: str) -> Frame:
    return frame(record_schema=frame_dict()["record_schema"] | {"entity": entity})


def _outputs(*more: dict[str, Any]) -> Frame:
    return frame(outputs=[*frame_dict()["outputs"], *more])


@pytest.mark.parametrize(
    ("broken", "refused"),
    [
        (frame(statement=STATEMENT), "statement: remove the number word 'three'"),
        (_entity("one deal"), "the entity: remove the number word 'one'"),
        (_titled("Two credits"), "scenario S1's title: remove the number word 'two'"),
        (_claiming("rate"), "scenario S2 claims rate: claim only a param with options"),
        (_claiming("D9"), "scenario S2 claims D9, which is no param, decision or"),
        (_outputs(LEVEL), "level's values 1, 2, 3 are figures: give each value a word"),
    ],
)
def test_the_first_reply_refuses_and_the_last_is_cleaned(
    broken: Frame, refused: str
) -> None:
    assert any(p.startswith(refused) for p in frame_problems(broken, INPUTS))
    clean, done = cleaned(broken, INPUTS)
    assert done  # never silent
    assert frame_problems(clean, INPUTS, last=True) == []


def test_each_cleaning_says_what_it_changed() -> None:
    clean, done = cleaned(frame(statement=STATEMENT), INPUTS)
    assert clean.statement == "Pay 8% commission on closed deals."
    assert done == ["statement sentence 2 dropped: it states 'three'"]
    clean, done = cleaned(_titled("Two credits"), INPUTS)
    assert clean.scenarios[0].title == "S1"
    assert done == ["scenario S1's title is its id: it stated 'two'"]
    clean, done = cleaned(_claiming("rate"), INPUTS)
    assert clean.scenarios[1].exercises == ["D2"]
    assert done == [
        "scenario S2's claim rate dropped: no param, decision or question with"
        " options or alternatives to try"
    ]
    clean, done = cleaned(_outputs(LEVEL), INPUTS)
    assert clean.outputs[-1].values == ["1", "2", "3"]  # the codes the logic returns
    assert done == ["level's values 1, 2, 3 kept as codes: they are figures"]
    assert cleaned(frame(), INPUTS) == (frame(), [])  # nothing to clean


def test_the_entity_loses_a_number_word_only_where_it_stands_alone() -> None:
    clean, done = cleaned(_entity("one deal"), INPUTS)
    assert clean.record_schema.entity == "deal"
    assert done == ["the entity reads 'deal': it stated 'one'"]
    assert cleaned(_entity("two-leg deal"), INPUTS)[0].record_schema.entity == ENTITY
    assert stripped("Two", {"two"}) is None  # no word left
    assert stripped("a deal split three ways", {"three"}) == "a deal split ways"


def test_a_figure_or_a_statement_all_number_words_still_refuses() -> None:
    every = frame(statement="Three reps share a deal. Two split it.")
    assert cleaned(every, INPUTS)[0].statement == every.statement
    assert any("statement" in p for p in frame_problems(every, INPUTS, last=True))
    digits = frame(statement="Pay 8% commission. Pay 9% above quota.")
    assert any(
        "9 isn't a param" in p for p in frame_problems(digits, INPUTS, last=True)
    )
    titled = _titled("A deal of 12")  # a digit: never cleaned away
    assert any(
        "12 isn't a param" in p for p in frame_problems(titled, INPUTS, last=True)
    )


def test_figures_as_values_are_refused_once_and_a_figure_inside_a_word_as_before() -> (
    None
):
    assert digit_value_problems(_outputs(LEVEL)) == [
        "level's values 1, 2, 3 are figures: give each value a word code that says"
        " what it means, never a digit"
    ]
    assert digit_value_problems(_outputs(LEVEL | {"values": ["low", "high"]})) == []
    mixed = _outputs(LEVEL | {"values": ["top 10", "rest"]})  # check 8's, both replies
    assert any(
        "10 isn't a param" in p for p in frame_problems(mixed, INPUTS, last=True)
    )
    assert FRAME_CLEANED in WAIVED  # it never counts against a run
