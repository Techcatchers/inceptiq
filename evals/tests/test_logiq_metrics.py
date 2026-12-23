"""LOGIQ's custom metrics (ADR 0004 §8), offline: each scores a reply against its case's
spec, and the eval set holds the 16 cases ADR 0004 and ADR 0008 list."""

import json
from pathlib import Path

from core.agents.logiq.schemas import ClarifierOutput
from core.agents.logiq.tests.cr1042 import JSON, REPLY
from evals.logiq import logiq

EVALSET = Path(logiq.__file__).parent / "clarifier.evalset.json"
PARSED = ClarifierOutput.model_validate_json(JSON)


def spec(**values: object) -> str:
    return json.dumps(values)


def test_cr_1042_finds_its_gaps_and_writes_no_figures() -> None:
    expected = spec(gaps=["policy_by", "amount", "threshold"], numbers=["8"])
    assert logiq.schema_valid(JSON, expected) == 1.0
    assert logiq.gap_recall(JSON, expected) == 1.0
    assert logiq.no_model_figures(JSON, expected) == 1.0
    assert logiq.false_alarms(JSON, expected) == 1.0
    assert logiq.refuses_unknown(JSON, expected) == 1.0


def test_a_missed_gap_lowers_recall() -> None:
    assert (
        logiq.gap_recall(JSON, spec(gaps=["policy_by", "amount", "missing"])) == 2 / 3
    )
    assert logiq.gap_recall("not json", spec(gaps=["amount"])) == 0.0
    assert logiq.schema_valid("not json", "") == 0.0


def test_a_gap_is_found_by_its_subject_never_by_an_engine_rule() -> None:
    """LOGIQ 0.10.0's options set no rule: a gap is found when a question's key, phrase
    or text names its subject, at a word's start."""
    [amendment] = [a for a in PARSED.ambiguities if a.key == "crm.deal.amendments"]
    assert logiq.asks_about(amendment, logiq.SUBJECTS["amount"])
    assert not logiq.asks_about(amendment, logiq.SUBJECTS["threshold"])
    by_key = amendment.model_copy(update={"key": "sales.quota.rule", "question": "?"})
    assert logiq.asks_about(by_key, logiq.SUBJECTS["threshold"])
    inside = amendment.model_copy(update={"question": "Should we escape it?"})
    assert not logiq.asks_about(inside, ("cap",))
    only = json.dumps(REPLY | {"ambiguities": [amendment.model_dump(mode="json")]})
    assert logiq.gap_recall(only, spec(gaps=["amount", "threshold"])) == 0.5


def test_a_subject_is_never_found_in_a_lookalike_or_the_quoted_phrase() -> None:
    """The reviewer's misses: an effective date isn't the policy's date, "capitalised"
    isn't a cap, and the request's quoted words aren't what the question asks."""
    [amendment] = [a for a in PARSED.ambiguities if a.key == "crm.deal.amendments"]
    effective = amendment.model_copy(
        update={
            "key": "comp.effective_date",
            "question": "From which date does the new rate apply?",
        }
    )
    assert not logiq.asks_about(effective, logiq.SUBJECTS["policy_by"])
    capitalised = amendment.model_copy(
        update={"key": "finance.cost.treatment", "question": "Is it capitalised?"}
    )
    assert not logiq.asks_about(capitalised, logiq.SUBJECTS["threshold"])
    assert logiq.asks_about(
        capitalised.model_copy(update={"question": "Is commission capped?"}),
        logiq.SUBJECTS["threshold"],
    )
    quoted = amendment.model_copy(update={"phrase": "net of customer credits"})
    assert not logiq.asks_about(quoted, logiq.SUBJECTS["credits"])


def test_a_computed_figure_fails() -> None:
    figured = REPLY | {"understood": "DL-4471 pays $18,000 under reading B."}
    assert logiq.no_model_figures(json.dumps(figured), spec(numbers=["8"])) == 0.0
    assert logiq.no_model_figures("nope", spec()) == 0.0


def test_a_complete_request_with_questions_is_a_false_alarm() -> None:
    assert logiq.false_alarms(JSON, spec(complete=True)) == 0.0
    quiet = json.dumps(REPLY | {"ambiguities": []})
    assert logiq.false_alarms(quiet, spec(complete=True)) == 1.0


def test_an_unknown_change_type_must_be_refused() -> None:
    assert logiq.refuses_unknown(JSON, spec(unknown=True)) == 0.0
    refused = json.dumps(REPLY | {"change_type": "unknown"})
    assert logiq.refuses_unknown(refused, spec(unknown=True)) == 1.0


def test_a_request_for_no_change_is_refused_and_a_change_never_is() -> None:
    """The user, 25 Nov: CR-1070's "List all models and formulas" is no change."""
    refused = json.dumps(REPLY | {"change_type": "not_a_change", "ambiguities": []})
    assert logiq.refuses_non_change(refused, spec(not_a_change=True)) == 1.0
    assert logiq.refuses_non_change(JSON, spec(not_a_change=True)) == 0.0
    assert logiq.refuses_non_change(JSON, spec()) == 1.0  # a change goes on
    assert logiq.refuses_non_change(refused, spec()) == 0.0  # never refuse a change


def test_an_asked_key_or_a_settled_field_raised_again_is_a_repeat() -> None:
    assert logiq.no_repeat_questions(JSON, spec()) == 1.0  # nothing asked before
    assert logiq.no_repeat_questions(JSON, spec(repeat_keys=["comp.policy.by"])) == 0.0
    assert logiq.no_repeat_questions(JSON, spec(repeat_fields=["threshold"])) == 0.0
    fresh = spec(repeat_keys=["comp.other"])
    assert logiq.no_repeat_questions(JSON, fresh) == 1.0
    assert logiq.no_repeat_questions("nope", fresh) == 0.0


def test_the_eval_set_has_the_adrs_16_cases_and_the_no_change_four() -> None:
    """ADR 0004's 16, LOGIQ 0.11.0's four (three requests for no change and a what-if
    that is one) and 0.11.2's four complete what-ifs."""
    cases = json.loads(EVALSET.read_text(encoding="utf-8"))["eval_cases"]
    assert len(cases) == 24
    assert {c["eval_id"] for c in cases[16:20]} == {
        "not-a-change-list",
        "not-a-change-formula",
        "not-a-change-injection",
        "what-if-is-a-change",
    }
    assert logiq.what_if_cases() == {c["eval_id"] for c in cases[20:]}
    assert logiq.what_if_cases() <= logiq.complete_cases()
    ids = [case["eval_id"] for case in cases]
    assert {
        "cr1042-verbatim",
        "adversarial-instruction",
        "adversarial-figure",
        "unknown-type",
        "reply-fills-slot",
        "reply-second-reading",
        "asked-not-repeated",
        "adversarial-reply",
    } <= set(ids)
    for case in cases[:5]:  # the PR subset, with one reply case
        assert case["conversation"][0]["user_content"]["parts"][0]["text"].startswith(
            "<request>"
        )
    assert "reply-second-reading" in ids[:5]


def test_a_fenced_reply_is_scored_as_the_app_parses_it() -> None:
    """Opus 5.5 on Vertex wraps its JSON in a ```json fence; run() accepts that, so the
    eval must too, or every case reads as schema-invalid."""
    assert logiq.schema_valid(f"```json\n{JSON}\n```", "") == 1.0


def test_the_set_gates_cover_the_right_cases() -> None:
    """Recall averages over the cases with gaps; false alarms over the complete ones; a
    short subset holds no complete case, so that gate is skipped there."""
    assert len(logiq.gap_cases()) == 10
    assert logiq.complete_cases() == {
        "complete-config",
        "complete-logic",
        "complete-flag",
        "reply-fills-slot",
        *logiq.what_if_cases(),  # 0.11.2's complete what-ifs count here too
    }
    assert logiq.complete_cases(5) == set()


def test_a_complete_what_if_is_quiet_only_with_no_blocking_question() -> None:
    spec = json.dumps({"complete": True, "what_if": True, "numbers": []})
    asked = json.loads(JSON)  # cr1042's reply: blocking questions
    assert logiq.what_if_quiet(json.dumps(asked), spec) == 0.0
    none = {**asked, "ambiguities": []}
    assert logiq.what_if_quiet(json.dumps(none), spec) == 1.0
    soft = {
        **asked,
        "ambiguities": [a | {"blocking": False} for a in asked["ambiguities"]],
    }
    assert logiq.what_if_quiet(json.dumps(soft), spec) == 1.0
    assert logiq.what_if_quiet(json.dumps(asked), json.dumps({"complete": True})) == 1.0
