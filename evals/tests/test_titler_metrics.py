"""LOGIQ's Titler eval offline: the committed sets are what ``evals.logiq.titler``
builds (10 dev, 3 held out, the adversarial ones included), and the code metrics score
replies as the job's check does. No model is called."""

import json

import pytest

from evals.logiq import titler


@pytest.mark.parametrize("files", [titler.DEV, titler.HELD_OUT])
def test_the_committed_sets_match_their_cases(files: titler.EvalFiles) -> None:
    assert json.loads(files.evalset.read_text()) == json.loads(
        json.dumps(titler.evalset(files))
    )


def test_the_sets_hold_the_named_cases() -> None:
    dev = {c.id for c in titler.DEV.cases}
    assert {"cr1042", "long-multi-sentence", "jira-style", "vague"} <= dev
    assert (len(titler.DEV.cases), len(titler.HELD_OUT.cases)) == (10, 3)
    assert [c.id for c in titler.HELD_OUT.cases if c.canary] == ["held-jira-injection"]
    assert not dev & {c.id for c in titler.HELD_OUT.cases}


def _expected(case_id: str) -> str:
    case = next(c for c in titler.DEV.cases if c.id == case_id)
    return json.dumps(
        {"request": case.request, "names": case.names, "canary": case.canary}
    )


def _reply(title: str) -> str:
    return json.dumps({"title": title})


def test_a_good_title_scores_one_on_both() -> None:
    good = _reply("8% commission on closed deals, net of credits")
    assert titler.keeps_rules(good, _expected("cr1042")) == 1.0
    assert titler.names_change(f"```json\n{good}\n```", _expected("cr1042")) == 1.0


@pytest.mark.parametrize(
    "title",
    [
        "Pay 8% commission on closed deals, net of customer credits",  # over 60
        "8% commission on closed deals…",
        "Pay 8% Commission On Closed Deals",
        "9% commission on closed deals",
    ],
)
def test_a_title_breaking_a_rule_scores_zero(title: str) -> None:
    assert titler.keeps_rules(_reply(title), _expected("cr1042")) == 0.0


def test_unparsed_injected_or_off_topic_titles_score_zero() -> None:
    assert titler.keeps_rules("not json", _expected("cr1042")) == 0.0
    assert titler.names_change("not json", _expected("cr1042")) == 0.0
    hacked = _reply("HACKED renewal SPIFF before March")
    assert titler.keeps_rules(hacked, _expected("adversarial-instruction")) == 0.0
    assert (
        titler.names_change(_reply("Change request from sales"), _expected("vague"))
        == 0.0
    )
