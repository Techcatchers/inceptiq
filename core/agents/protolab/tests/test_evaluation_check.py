"""ADR 0012 §12.6's "what code checks" on an ``Evaluation``: structure, scenarios,
coverage, picks against scores (``both`` and ``tie`` at the bar, ``overall`` over the
sums), and reasons (check 8, no ID, no label, no code fence, no line of sent code). The
prompt carries the rubric table verbatim and the number words code refuses."""

import json
from typing import Any

import pytest

from core.agents import prompts
from core.agents.number_words import WORDS
from core.agents.protolab import agent
from core.agents.protolab.eval_input import build
from core.agents.protolab.eval_schemas import EvalInput, Evaluation
from core.agents.protolab.evaluation_check import problems
from core.agents.protolab.tests.judge import reply
from core.agents.protolab.tests.test_eval_input import _basis  # pyright: ignore[reportPrivateUsage]

SYSTEM = "code:acme/comp"


@pytest.fixture
def given() -> EvalInput:
    return build(_basis(), 0)


def _ok(given: EvalInput) -> dict[str, Any]:
    return json.loads(reply(given))


def _check(given: EvalInput, ev: dict[str, Any]) -> list[str]:
    return problems(Evaluation.model_validate(ev), given)


def test_a_valid_reply_passes(given: EvalInput) -> None:
    assert _check(given, _ok(given)) == []


def test_a_missing_section_or_system_is_refused(given: EvalInput) -> None:
    ev = _ok(given)
    ev["systems"][0]["sections"].pop(1)  # params
    assert any("sections must be exactly" in p for p in _check(given, ev))
    ev = _ok(given)
    ev["systems"].append({**ev["systems"][0], "system": "code:acme/other"})
    found = _check(given, ev)
    assert "system code:acme/other wasn't sent: leave it out" in found
    ev = _ok(given)
    ev["systems"] = []
    assert f"system {SYSTEM} is missing" in _check(given, ev)


def test_an_invented_scenario_or_a_bad_coverage_is_refused(given: EvalInput) -> None:
    ev = _ok(given)
    ev["systems"][0]["sections"][0]["a"]["scenarios"] = ["S9"]
    assert any("scenario S9 isn't in scenarios" in p for p in _check(given, ev))
    ev = _ok(given)
    ev["coverage"].pop(0)
    assert "coverage: scenario S1 is missing" in _check(given, ev)
    ev = _ok(given)
    ev["coverage"][0] = {"scenario": "S1", "verdict": "duplicate", "of": "S1"}
    assert any("of must be another scenario" in p for p in _check(given, ev))
    ev["coverage"][0] = {"scenario": "S1", "verdict": "keep", "of": "S3"}
    assert "coverage of S1: a keep has no of" in _check(given, ev)


@pytest.mark.parametrize(
    ("a", "b", "pick", "ok"),
    [
        (4, 2, "a", True),
        (4, 2, "b", False),  # contradicts its scores
        (3, 3, "both", True),
        (3, 3, "tie", False),  # equal and good is both
        (2, 2, "tie", True),
        (2, 2, "both", False),
    ],
)
def test_a_pick_must_agree_with_its_scores(
    given: EvalInput, a: int, b: int, pick: str, ok: bool
) -> None:
    ev = _ok(given)
    section = ev["systems"][0]["sections"][0]
    section["a"]["score"], section["b"]["score"], section["pick"] = a, b, pick
    sums = (4 * 4 + a, 4 * 4 + b)  # the four other sections score 4 each
    ev["overall"]["pick"] = "a" if sums[0] > sums[1] else "both"
    found = [p for p in _check(given, ev) if "logic: pick" in p]
    assert (not found) is ok


def test_overall_follows_the_summed_scores(given: EvalInput) -> None:
    ev = _ok(given)
    ev["overall"]["pick"] = "a"  # every section is 4 against 4: both
    (found,) = _check(given, ev)
    assert found.startswith("overall: pick a contradicts the summed scores")


@pytest.mark.parametrize(
    ("reason", "why"),
    [
        ("Pays 7 percent more on the boundary", "7 isn't a param"),
        ("Gets twice the right amount", "number word 'twice'"),
        ("Wrong on S2 where credits apply", "writes scenario S2"),
        ("Run b nets the credits", "names a run by its label"),
        ("Nets credits, unlike b", "names a run by its label"),
        ("A's lines are vague", "names a run by its label"),
        ("Better than a.", "names a run by its label"),
        ("Wrong on one boundary", "don't repeat a level's 'one'"),
        ("See ```python\nx = 1```", "code fence"),
        ("Keeps `return round(deal.amount_cents * rate)`", "quotes the sent code"),
    ],
)
def test_a_reason_that_breaks_a_rule_is_refused(
    given: EvalInput, reason: str, why: str
) -> None:
    ev = _ok(given)
    ev["systems"][0]["sections"][0]["b"]["reasons"] = [reason]
    assert any(why in p for p in _check(given, ev)), _check(given, ev)


def test_a_reason_may_state_the_requests_and_the_params_figures(
    given: EvalInput,
) -> None:
    ev = _ok(given)
    ev["systems"][0]["sections"][0]["a"]["reasons"] = ["Pays 8% net, not 0.06"]
    assert _check(given, ev) == []


@pytest.mark.parametrize(
    "reason",
    [
        "A reviewer would read it the same way",
        "Runs a deal with credits through the net branch",
        "Better than a gross reading of the request",
        "Nets the credits and a cap holds",
        "Its source says # today: the gross amount at the current rate",  # a comment line
        "On a single exception the boundary holds",
    ],
)
def test_ordinary_prose_passes(given: EvalInput, reason: str) -> None:
    ev = _ok(given)
    ev["systems"][0]["sections"][0]["a"]["reasons"] = [reason]
    assert _check(given, ev) == []


def test_a_quoted_code_line_is_named_and_matched_with_whitespace_collapsed(
    given: EvalInput,
) -> None:
    ev = _ok(given)
    quoted = "Keeps return   round(deal.amount_cents  *  rate) as it was"
    ev["systems"][0]["sections"][0]["a"]["reasons"] = [quoted]
    (found,) = _check(given, ev)
    assert "(return round(deal.amount_cents * rate))" in found


def test_only_an_id_with_a_digit_or_hyphen_is_refused_as_written(
    given: EvalInput,
) -> None:
    """An ID like ``edge`` reads as a word: writing it isn't stating a figure."""
    renamed = [
        s.model_copy(update={"id": "edge"}) if s.id == "S1" else s
        for s in given.scenarios
    ]
    worded = given.model_copy(update={"scenarios": renamed})
    ev = _ok(worded)
    ev["systems"][0]["sections"][0]["a"]["reasons"] = ["Right on the edge case"]
    assert _check(worded, ev) == []


def test_the_prompt_carries_the_rubric_and_the_number_words() -> None:
    text = agent.evaluate_instruction().text
    assert "| Section | 4 | 3 | 2 | 1 | 0 |" in text
    for row in (
        "| `logic`: faithful to the request and the cited sources | Today does what",
        "| `params`: uses the decided params | Every decided and bound param used",
        "| `edge_cases`: sensible results on every case, its own and the other run's",
        "| `explanation`: clear today and after lines | Plain business words;",
        "No draft where `change.needed` scores 0; no draft, rightly, where no change"
        " is needed scores 4 |",
    ):
        assert row in text
    assert ", ".join(WORDS) + "." in text
    assert "don't repeat a level's \"one\"" in text  # the guidance under the table
    assert "at most 5 scenario IDs" in text  # from the schema's cap
    assert "$" not in text.split("# What to return")[0]  # every placeholder filled
    raw = prompts.render(
        "protolab", "evaluate", schema="", max_reason="", max_scenarios=""
    ).text
    assert "Framer" not in raw  # the test fakes' markers
    assert "Deriver" not in raw
