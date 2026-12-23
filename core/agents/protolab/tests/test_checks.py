"""ADR 0012 §3 check 8: the frame states no figure of its own."""

from typing import Any

import pytest
from hypothesis import given
from hypothesis import strategies as st
from pydantic import ValidationError

from core.agents import prompts
from core.agents.number_words import WORDS
from core.agents.protolab.checks import param_problems
from core.agents.protolab.figures import (
    Sources,
    check_figures,
    displayed,
    figures,
    money_in,
    word_problem,
    words,
)
from core.agents.protolab.output_checks import money_problems
from core.agents.protolab.schemas import Frame, Param

REQUEST = "Pay 8% commission on closed deals over $300,000, net of credits."
SCENARIO: dict[str, Any] = {"kind": "normal", "record_id": "R1", "exercises": []}


def _frame(statement: str, title: str = "A deal", **param: Any) -> Frame:
    params = [{"name": "rate", "value": 0.08, "source": {"request": "8%"}}]
    if param:
        params.append({"name": "cap", **param})
    return Frame.model_validate({
        "record_schema": {"entity": "deal", "fields": [{"name": "a", "type": "int"}]},
        "outputs": [{"name": "pay", "type": "int"}],
        "params": params,
        "records": [{"id": "R1", "a": 1}],
        "scenarios": [{"id": "S1", "title": title, **SCENARIO}],
        "statement": statement,
        "cites": [],
    })  # fmt: skip


def test_figures_read_as_text_shows_them() -> None:
    assert figures("8% of $300,000.00, then 1,5 and 2027") == {
        "8",
        "300000",
        "1.5",
        "2027",
    }
    assert figures("version 1.2.3") == set()
    assert (displayed(0.08), displayed(1500), displayed("40"), displayed("net")) == (
        "0.08",
        "1500",
        "40",
        None,
    )
    assert displayed(True) is None


def test_figures_from_the_request_a_param_or_a_decision_pass() -> None:
    sources = Sources(request=REQUEST, decisions={"D2": "Cap at 50000 per quarter"})
    frame = _frame(
        "Pay 8% above $300,000, at a rate of 0.08, capped at 50,000.",
        title="Deal at 300000",
    )
    assert check_figures(frame, sources) == []


def test_a_figure_from_nowhere_is_refused_where_it_appears() -> None:
    frame = _frame("Pay 9% on closed deals.", title="Deal of 12 units")
    assert check_figures(frame, Sources(request=REQUEST)) == [
        "statement: 9 isn't a param, in the request or in a decision: remove it, or write the value as a param shows it",
        "scenario S1's title: 12 isn't a param, in the request or in a decision:"
        " remove it, or write the value as a param shows it",
    ]


def test_a_question_priced_param_matches_each_options_text() -> None:
    options = {"D4": {"a": "Cap at 40,000", "b": "No cap", "c": "Cap at 60,000"}}
    sources = Sources(request=REQUEST, options=options)

    def problems(value: object, source: dict[str, Any]) -> list[str]:
        param = Param.model_validate({"name": "cap", "value": value, "source": source})
        return param_problems(param, sources)

    priced = {"question": "D4", "by_option": {"a": 40000, "b": None, "c": 65000}}
    assert problems(40000, priced) == ["param cap: 65000 isn't in option c's text"]
    assert problems(1, {"question": "D4", "by_option": {"z": 1}}) == [
        "param cap: D4 has no option z"
    ]
    assert problems(1, {"question": "D9", "by_option": {"a": 1}}) == [
        "param cap: question D9 wasn't sent"
    ]


def test_a_decided_param_may_be_its_chosen_options_code() -> None:
    """0.6.2 writes categorical values as codes: an option's own ID is written in the
    source, so it holds; a figure still has to appear as written (CR-1061's frame)."""
    options = {
        "D1": {"replace": "Use the new method for everyone", "keep": "Keep today's"}
    }
    sources = Sources(request=REQUEST, options=options,
                      decisions={"D1": "Use the new method for everyone"})  # fmt: skip

    def problems(value: object, by_option: dict[str, Any]) -> list[str]:
        source = {"decision": "D1", "by_option": by_option}
        param = Param.model_validate({"name": "mode", "value": value, "source": source})
        return param_problems(param, sources)

    coded = {"replace": "replace", "keep": "keep"}
    assert problems("replace", coded) == []  # the chosen option's code
    assert problems("keep", coded) == [  # an option's code, but not the one chosen
        "param mode: 'keep' isn't in decision D1's text"
    ]
    assert problems("swap", {"replace": "swap", "keep": "keep"}) == [
        "param mode: 'swap' isn't in option replace's text",
        "param mode: 'swap' isn't in decision D1's text",
    ]  # an invented code isn't the source's


def test_a_question_param_is_tied_to_its_options() -> None:
    """B1: an empty ``by_option`` is refused, and the value is one of the options'."""
    with pytest.raises(ValidationError, match="by_option"):
        Param.model_validate(
            {"name": "cap", "value": 1, "source": {"question": "D4", "by_option": {}}}
        )
    sources = Sources(request=REQUEST, options={"D4": {"a": "Cap at 40,000"}})
    stray = Param.model_validate(
        {
            "name": "cap",
            "value": 99,
            "source": {"question": "D4", "by_option": {"a": 40000}},
        }
    )
    assert param_problems(stray, sources) == [
        "param cap: its value must be one of its options' values"
    ]
    kept = stray.model_copy(update={"value": "40000.0"})
    assert param_problems(kept, sources) == []


def test_number_words_and_signs_count_as_figures() -> None:
    frame = _frame("Pay double on deals over a million.", title="Half of the credit")
    assert check_figures(frame, Sources(request=REQUEST)) == [
        "statement: remove the number word 'double', or write the value as a param"
        " shows it",
        "statement: remove the number word 'million', or write the value as a param"
        " shows it",
        "scenario S1's title: remove the number word 'half', or write the value as a"
        " param shows it",
    ]
    allowed = Sources(request="Pay double on deals over a million, half the credit.")
    assert check_figures(frame, allowed) == []
    assert figures("a credit of -500, not 500; 2026-11-15; 5-10 units") == {
        "-500", "500", "2026", "11", "15", "5", "10",
    }  # fmt: skip
    signed = _frame("Pay -500 back.")
    assert check_figures(signed, Sources(request="Pay 500 back.")) == [
        "statement: -500 isn't a param, in the request or in a decision: remove it, or write the value as a param shows it"
    ]


@given(st.integers(min_value=0, max_value=10**9))
def test_any_figure_in_the_request_is_accepted(n: int) -> None:
    frame = _frame(f"Pay {n:,} at most.")
    assert check_figures(frame, Sources(request=f"Pay at most {n} a quarter.")) == []


def test_percent_alone_is_a_unit_but_a_number_with_it_is_checked() -> None:
    """0.3.1: ``pricing-rule``'s frame was refused twice for "percent" alone."""
    sources = Sources(request=REQUEST)
    alone = _frame("The discount percent applies per cent of list.", title="A deal")
    assert check_figures(alone, sources) == []
    assert check_figures(_frame("Pay 5 percent."), sources) == [
        "statement: 5 isn't a param, in the request or in a decision: remove it,"
        " or write the value as a param shows it"
    ]
    assert check_figures(_frame("Pay five percent, or zero."), sources) == [
        "statement: remove the number word 'five', or write the value as a param"
        " shows it",
        "statement: remove the number word 'zero', or write the value as a param"
        " shows it",
    ]
    assert check_figures(_frame("Pay 8 percent."), sources) == []  # the request's 8%


@pytest.mark.parametrize("name", ["frame", "logic", "cases", "evaluate"])
def test_the_prompts_list_the_number_words_code_refuses(name: str) -> None:
    """The prompt names every word check 8 refuses, in the code's order, so the first
    reply can avoid them; this fails when either list changes alone."""
    text = prompts.render("protolab", name, schema="", max_records="", imports="",
                          max_trace="", max_scenarios="", max_reason="",
                          max_label="", max_when="").text  # fmt: skip
    assert ", ".join(WORDS) + "." in text
    assert "percent" not in WORDS


def test_a_percentage_is_the_requests_own_or_a_params_value_as_percent() -> None:
    """0.08 is a param's value; "0.08 percent" states a figure 100 times off."""
    sources = Sources(request=REQUEST)
    for ok in ("Pay 8 percent.", "Pay 8%.", "Pay 8 per cent."):
        assert check_figures(_frame(ok), sources) == [], ok
    for off in ("Pay 0.08 percent.", "Pay 0.08%."):
        assert check_figures(_frame(off), sources) != [], off


def test_one_as_a_pronoun_states_no_figure_but_one_song_does() -> None:
    """CR-1061: ``crosscheck``'s why was refused twice for "one" in prose."""
    assert words("Each one of the songs ranks above no one else's, one by one") == set()
    assert words("One song ranks first") == {"one"}
    assert words("at least one credit") == {"one"}
    assert word_problem("change's why", "one") == (
        "change's why: remove the number word 'one': write 'a', 'each' or 'the'"
        " instead ('a record', 'each item'), or write the value as a param shows it"
    )


def test_an_amount_of_money_is_its_whole_cents_too() -> None:
    """0.6.4, ``signed-adversarial``: the frame kept a $50,000 cap in dollars, so every
    run had to multiply by 100, a literal the sandbox lint refuses. A prose amount's
    cents hold as its source, as ``8%`` holds as 0.08; the dollars still do. Only after
    a currency symbol, or beside a currency the frame's money is in, and never in a
    cited line, which keeps its own units (the 24 Nov review)."""
    request = "Cap commission at $50,000, or 12.5 EUR; refund -$500 on NET 30 terms."
    sources = Sources(request=request)

    def problems(
        value: object, quote: str, codes: frozenset[str] = frozenset()
    ) -> list[str]:
        param = Param.model_validate(
            {"name": "cap_cents", "value": value, "source": {"request": quote}}
        )
        return param_problems(param, sources, codes=codes)

    assert problems(5000000, "$50,000") == problems(50000, "$50,000") == []
    assert problems(500000, "$50,000") == [
        "param cap_cents: 500000 isn't in its request quote"
    ]
    assert problems(-50000, "refund -$500") == []  # the sign before the symbol holds
    assert problems(1250, "12.5 EUR") != []  # EUR is no currency of this frame's money
    assert problems(1250, "12.5 EUR", frozenset({"EUR"})) == []
    assert problems(3000, "NET 30", frozenset({"EUR"})) != []  # NET is no currency
    assert money_in("USD 3 and $0.005", frozenset({"USD"})) == {
        "300"
    }  # half a cent: none
    cite = Param.model_validate(
        {"name": "floor", "value": 500000, "source": {"cite": "r", "lines": [1]}}
    )
    assert param_problems(cite, sources, {"r": "IF Revenue > $5000 AND"}) == [
        "param floor: 500000 isn't in r lines [1]"
    ]  # a cited line keeps its own units


def test_a_figure_is_never_an_options_code() -> None:
    """The 24 Nov review: PROTOLAB's own questions have numeric option IDs (a guess's
    "0" to "5", a close call's "1" and "2"), so "1" as a code would let a figure the
    source never states through check 1."""
    sources = Sources(request=REQUEST, options={"Q3": {"0": "0.08", "1": "0.05"}})
    param = Param.model_validate(
        {"name": "rate", "value": "1",
         "source": {"question": "Q3", "by_option": {"0": "0", "1": "1"}}}
    )  # fmt: skip
    assert param_problems(param, sources) == [
        "param rate: '0' isn't in option 0's text",
        "param rate: '1' isn't in option 1's text",
    ]


def test_no_currency_is_assumed_in_what_the_frame_reads() -> None:
    """24 Nov (CR-1055, CR-1064): the frame's only example was 'USD cents', so it
    declared USD for local currencies and for a model that states none. The frame
    prompt and the money check name no currency, and 'XXX cents' is money."""
    text = prompts.render("protolab", "frame", schema="", max_records="", imports="",
                          max_trace="", max_scenarios="", max_reason="",
                          max_label="", max_when="").text  # fmt: skip
    assert "USD" not in text
    assert "$" not in text.replace("$$", "")
    assert "`XXX`" in text
    frame = Frame.model_validate({
        "record_schema": {"entity": "deal", "fields": [{"name": "a", "type": "int"}]},
        "outputs": [{"name": "pay_cents", "type": "int", "unit": "XXX cents"},
                    {"name": "fee_cents", "type": "decimal", "unit": "cents"}],
        "params": [], "records": [{"id": "R1", "a": 1}],
        "scenarios": [{"id": "S1", "title": "A deal", **SCENARIO}],
        "statement": "Pay.", "cites": [],
    })  # fmt: skip
    found = money_problems(frame)
    assert len(found) == 1
    assert found[0].startswith("output fee_cents is money")
    assert "USD" not in found[0]
    assert "'XXX cents'" in found[0]
