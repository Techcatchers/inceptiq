"""PROTOLAB's eval runner offline (the 21 Nov diagnosis): the A/B switch on ``logic.md``
(``IQ_EVAL_LOGIC_PROMPT``) refuses a typo, renders 0.3.1's text with today's schema
and puts today's back after; and a case's failures entry holds its refusals and
dropped claims but never Run 2's records or a scenario's values. No model is called."""

import pytest

from core.agents.protolab import agent
from core.agents.protolab.case_schemas import Cases, StoredCases
from core.cr.prototype import derive
from core.cr.prototype.pipeline import Outcome
from evals.protolab import run

V031 = "1cde0669d5362068"
"""``logic.md``'s hash at 0.3.1 (``faaec67``), the A/B's other arm."""


def test_the_switch_is_today_or_0_3_1_and_nothing_else() -> None:
    assert run.logic_arm("") is None
    assert run.logic_arm("0.3.1") == run.LOGIC_ARMS["0.3.1"]
    with pytest.raises(ValueError, match="IQ_EVAL_LOGIC_PROMPT"):
        run.logic_arm("0.3")


def test_the_arm_renders_0_3_1_with_todays_schema_and_puts_today_back() -> None:
    today = agent.logic_instruction()
    path = run.LOGIC_ARMS["0.3.1"]
    assert path is not None
    with run.logic_prompt(path):
        arm = agent.logic_instruction()
    assert arm.prompt_hash == V031
    assert "$" not in arm.text.split("# The schema")[0]  # every placeholder filled
    assert '"when"' in arm.text  # today's Line schema, its fields optional
    assert "Write `when` only" not in arm.text  # 0.3.1's words
    assert agent.logic_instruction() == today
    with run.logic_prompt(None):
        assert agent.logic_instruction() == today


def test_a_failures_entry_keeps_refusals_and_claims_never_values() -> None:
    accepted = Cases.model_validate(
        {
            "records": [{"id": "R-1", "amount_cents": 31_415_927}],
            "scenarios": [
                {
                    "id": "C1",
                    "kind": "normal",
                    "title": "t",
                    "record_id": "R-1",
                    "exercises": [],
                    "sets": {"tier": "gold-31415927"},
                }
            ],
        }
    )
    done = Outcome(
        "ok",
        cases=StoredCases(accepted=accepted),
        dropped_claims=[{"scenario": "S3", "claim": "D2", "why": "moved in 0 of 3"}],
    )
    refused = [derive.Refusal("protolab_logic", "crosscheck", 1, ["line 2: zero"])]
    entry = run._why(done, refused)
    assert entry["refusals"] == [
        {
            "agent": "protolab_logic",
            "model": "crosscheck",
            "attempt": 1,
            "problems": ["line 2: zero"],
        }
    ]
    assert entry["dropped_claims"] == [
        {"scenario": "S3", "claim": "D2", "why": "moved in 0 of 3"}
    ]
    assert "31415927" not in str(entry)
