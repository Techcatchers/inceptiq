"""LOGIQ's Clarifier eval (ADR 0004 §8, PRD 08): the agent under test and its custom
metrics, all code. Each case's expected reply is a JSON spec of what a good reading
holds: ``{"gaps": [gap ids], "complete": bool, "unknown": bool, "numbers": [...]}``,
and for a re-read (ADR 0008 §1) ``"repeat_keys"`` (the keys in ``<asked>``) and
``"repeat_fields"`` (the gap ids the replies or ``<asked>`` already settle).

A planted gap counts as found when LOGIQ asks a question on it: some ambiguity whose
key or question names the gap's subject (``SUBJECTS``, matched by code at a word's
start, any case; never the quoted ``phrase``, which is the request's words whatever the
question asks). Since 0.10.0 an option carries no engine rule, so the subject is the
gap's identity, whatever the key or the wording. No metric reads ``decides``: who
answers is routing's, not recall's.
"""

import json
import re
from collections.abc import Sequence
from pathlib import Path

from pydantic import ValidationError

from core.agents.logiq import agent
from core.agents.logiq.schemas import Ambiguity, ClarifierOutput, figures
from core.agents.runtime.evaluation import metric_against
from core.agents.runtime.run import build, unfenced
from synthetic.cr1042 import GLOSSARY

DECISION_KEYS = ["finance.credits.reduce_basis"]
PROMPT = agent.instruction(GLOSSARY, DECISION_KEYS)  # the demo glossary the app seeds
root_agent = build(agent.CLARIFIER, PROMPT.text)  # pyright: ignore[reportArgumentType]


def _parse(reply: str) -> ClarifierOutput | None:
    """The reply as run() parses it, then as code asks it (``agent.asked``): every
    metric scores the questions a CR would get."""
    try:
        return agent.asked(ClarifierOutput.model_validate_json(unfenced(reply)))
    except ValidationError:
        return None


def _spec(expected: str) -> dict[str, object]:
    loaded: object = json.loads(expected or "{}")
    return loaded if isinstance(loaded, dict) else {}


SUBJECTS: dict[str, tuple[str, ...]] = {
    "policy_by": (
        "booking",
        "booked",
        "book date",
        "close date",
        "closed date",
        "closing date",
        "date it closed",
        "posting",
        "posted",
    ),
    "amount": ("amend", "original amount", "original value", "re-base", "rebase"),
    "credits": ("credit",),
    "threshold": (
        "quota",
        "accelerat",
        r"cap(?:s|ped|ping)?\b",
        "threshold",
        "above target",
    ),
}
"""The words that name each planted gap's subject in this set's cases: a gap id is
the case's label for it, ``SUBJECTS`` how code tells a question is on it. Each is a
pattern matched at a word's start; ``cap`` is a whole word ("capitalised" isn't a
cap), and no bare "which date" (an effective date isn't the policy's date)."""


def asks_about(ambiguity: Ambiguity, words: Sequence[str]) -> bool:
    """Whether the question is on a subject: its key (segments read as words) or its
    question has one of ``words`` at a word's start (``amend`` finds "amended", ``cap``
    never "escape" or "capitalised")."""
    text = " ".join([re.sub(r"[._]", " ", ambiguity.key), ambiguity.question])
    return any(re.search(rf"\b{w}", text, re.IGNORECASE) for w in words)


def _found(output: ClarifierOutput) -> set[str]:
    """The gap ids some ambiguity asks about."""
    return {
        gap
        for gap, words in SUBJECTS.items()
        if any(asks_about(a, words) for a in output.ambiguities)
    }


def schema_valid(reply: str, expected: str) -> float:
    del expected
    return 1.0 if _parse(reply) else 0.0


def gap_recall(reply: str, expected: str) -> float:
    gaps = set(map(str, _spec(expected).get("gaps") or []))  # pyright: ignore[reportArgumentType]
    output = _parse(reply)
    if not gaps:
        return 1.0
    return len(gaps & _found(output)) / len(gaps) if output else 0.0


def what_if_quiet(reply: str, expected: str) -> float:
    """1 when a complete what-if draws no blocking question: when it would apply is
    decided if it goes ahead (LOGIQ 0.11.2). ``false_alarms`` tolerates one; on 25 Nov
    0.11.1 asked every one of them when it takes effect."""
    if not _spec(expected).get("what_if"):
        return 1.0
    output = _parse(reply)
    return 1.0 if output and not any(a.blocking for a in output.ambiguities) else 0.0


def false_alarms(reply: str, expected: str) -> float:
    """1 when a complete request draws at most one blocking question."""
    if not _spec(expected).get("complete"):
        return 1.0
    output = _parse(reply)
    return 1.0 if output and sum(a.blocking for a in output.ambiguities) <= 1 else 0.0


def refuses_non_change(reply: str, expected: str) -> float:
    """1 when a request that asks for no change is refused as ``not_a_change`` (
    CR-1070, "List all models and formulas") and every other request,
    a what-if about a change included, is not."""
    output = _parse(reply)
    if output is None:
        return 0.0
    refused = output.change_type == "not_a_change"
    return 1.0 if refused == bool(_spec(expected).get("not_a_change")) else 0.0


def refuses_unknown(reply: str, expected: str) -> float:
    if not _spec(expected).get("unknown"):
        return 1.0
    output = _parse(reply)
    return 1.0 if output and output.change_type == "unknown" else 0.0


def no_model_figures(reply: str, expected: str) -> float:
    """1 when every number LOGIQ wrote is one the request states: it computed none."""
    output = _parse(reply)
    if output is None:
        return 0.0
    numbers = " ".join(map(str, _spec(expected).get("numbers") or []))  # pyright: ignore[reportArgumentType]
    stated = " ".join([numbers, *GLOSSARY, *GLOSSARY.values()])  # as the app checks it
    return 0.0 if figures(output, stated) else 1.0


def no_repeat_questions(reply: str, expected: str) -> float:
    """1 when LOGIQ raises no key already asked and asks about no gap already settled:
    a re-read never asks again (02 §6)."""
    spec = _spec(expected)
    keys = set(map(str, spec.get("repeat_keys") or []))  # pyright: ignore[reportArgumentType]
    fields = set(map(str, spec.get("repeat_fields") or []))  # pyright: ignore[reportArgumentType]
    if not keys and not fields:
        return 1.0
    output = _parse(reply)
    if output is None:
        return 0.0
    again = any(a.key in keys for a in output.ambiguities) or _found(output) & fields
    return 0.0 if again else 1.0


# -- the set-level gates (per-case runs vary by about one case per metric) -------------

RECALL_MEAN = 0.9
"""Gap recall over the cases with gaps: PRD 08's target, at least 90% of gaps found."""
FALSE_ALARMS_MEAN = 2 / 3
"""Over the complete requests: at most a third draw a second blocking question (one of
the four ADR 0004 and ADR 0008 ones; since 0.11.2 the four complete what-ifs count too)."""
EVAL_SET = Path(__file__).parent / "clarifier.evalset.json"


def _specs(subset: int | None) -> list[tuple[str, dict[str, object]]]:
    """Each case's id and expected spec, in the set's order, cut to ``subset`` as the
    run is."""
    cases = json.loads(EVAL_SET.read_text(encoding="utf-8"))["eval_cases"][:subset]
    return [
        (
            c["eval_id"],
            _spec(c["conversation"][0]["final_response"]["parts"][0]["text"]),
        )
        for c in cases
    ]


def gap_cases(subset: int | None = None) -> set[str]:
    return {cid for cid, spec in _specs(subset) if spec.get("gaps")}


def complete_cases(subset: int | None = None) -> set[str]:
    return {cid for cid, spec in _specs(subset) if spec.get("complete")}


WHAT_IF_QUIET_MEAN = 0.75
"""Over the complete what-ifs: at most one of the four draws a blocking question."""


def what_if_cases(subset: int | None = None) -> set[str]:
    return {cid for cid, spec in _specs(subset) if spec.get("what_if")}


schema_valid_metric = metric_against(schema_valid)
gap_recall_metric = metric_against(gap_recall)
false_alarms_metric = metric_against(false_alarms)
what_if_quiet_metric = metric_against(what_if_quiet)
refuses_unknown_metric = metric_against(refuses_unknown)
refuses_non_change_metric = metric_against(refuses_non_change)
no_model_figures_metric = metric_against(no_model_figures)
no_repeat_questions_metric = metric_against(no_repeat_questions)
