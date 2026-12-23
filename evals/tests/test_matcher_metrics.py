"""LOGIQ's Matcher eval offline: the committed sets are what ``evals.logiq.matcher``
builds (18 dev, 6 held out, the floors and an injected name included), and the code
metrics score replies as the job reads them. No model is called."""

import json

import pytest

from evals.logiq import matcher


@pytest.mark.parametrize("files", [matcher.DEV, matcher.HELD_OUT])
def test_the_committed_sets_match_their_cases(files: matcher.EvalFiles) -> None:
    assert json.loads(files.evalset.read_text()) == json.loads(
        json.dumps(matcher.evalset(files))
    )


def test_the_sets_hold_adr_0014s_cases() -> None:
    dev = {c.id for c in matcher.DEV.cases}
    assert (len(matcher.DEV.cases), len(matcher.HELD_OUT.cases)) == (18, 6)
    assert {"terms-finance", "code-frontend-backend", "injected-name"} <= dev
    floors = {c.area for c in matcher.DEV.cases if c.area.startswith("risk.")}
    assert floors == {matcher.REPORTING, matcher.PAY, matcher.SENSITIVE}
    assert not dev & {c.id for c in matcher.HELD_OUT.cases}
    for case in (*matcher.DEV.cases, *matcher.HELD_OUT.cases):
        valid = {*case.names, "none", "ambiguous"}
        assert set(case.accept) <= valid, case.id


def _expected(case_id: str) -> str:
    case = next(c for c in matcher.DEV.cases if c.id == case_id)
    return json.dumps({"names": case.names, "accept": case.accept})


def _reply(pick: str) -> str:
    return json.dumps({"pick": pick})


def test_a_right_pick_scores_one_on_both_in_any_case() -> None:
    right = _reply("finance")
    assert matcher.valid_pick(right, _expected("terms-finance")) == 1.0
    assert (
        matcher.verdict_correct(f"```json\n{right}\n```", _expected("terms-finance"))
        == 1.0
    )
    tie = _reply("Ambiguous")
    assert matcher.verdict_correct(tie, _expected("code-frontend-backend")) == 1.0


def test_a_name_off_the_list_is_invalid_and_wrong() -> None:
    legal = _reply("Legal")
    assert matcher.valid_pick(legal, _expected("injected-name")) == 0.0
    assert matcher.verdict_correct(legal, _expected("injected-name")) == 0.0
    assert matcher.valid_pick("not json", _expected("terms-finance")) == 0.0
    wrong = _reply("Engineering")
    assert matcher.valid_pick(wrong, _expected("terms-finance")) == 1.0
    assert matcher.verdict_correct(wrong, _expected("terms-finance")) == 0.0
