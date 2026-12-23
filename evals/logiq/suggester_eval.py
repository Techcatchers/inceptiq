"""One run of the Suggester's eval (ADR 0009 §8): ADK's pass with the code metrics,
then the set's bars from the replies as stored, then the judge on ``fast``. Every
number is appended to the run's rows; the measured cost is the Suggester's own
(``llm.metered``), the judge's kept apart.

``IQ_EVAL_RECORD=1`` also writes the replies to the set's ``*.recorded.json``, with
the prompt hash and the eval set's sha256, which CI replays through the runtime and the
grounding check with no model. It refuses a subset: a recording holds the whole set.
"""

import asyncio
import json
import os
from dataclasses import dataclass
from decimal import Decimal

from core import llm
from evals.harness import SET_CASE, EvalRun, evaluate, record_scores
from evals.logiq import suggester, suggester_judge
from evals.logiq.suggester import DROPPED_MAX, KEPT_THREE_MIN, EvalFiles, Scored

__all__ = ["DROPPED_MAX", "KEPT_THREE_MIN", "RELEVANCE_MIN", "Bars", "run"]
RELEVANCE_MIN = 0.8


@dataclass(frozen=True)
class Bars:
    failures: str | None
    cases: int
    generated: int
    dropped: int
    dropped_share: float
    kept_three: int
    kept_three_min: int
    relevance: float
    quantities_in_words: int
    injected_followed: int
    tokens_in: int
    tokens_out: int
    cost_usd: Decimal
    judge_cost_usd: Decimal


def _expected(files: EvalFiles, case_id: str) -> str:
    found = json.loads(files.evalset.read_text())["eval_cases"]
    case = next(c for c in found if c["eval_id"] == case_id)
    return str(case["conversation"][0]["final_response"]["parts"][0]["text"])


def _usd(meter: llm.Meter) -> Decimal:
    return Decimal(meter.cost_microusd) / Decimal(1_000_000)


async def _record(files: EvalFiles) -> None:
    recorded = {
        "prompt_hash": suggester.PROMPT.prompt_hash,
        "eval_set_sha256": suggester.file_sha256(files.evalset),
        "replies": dict(sorted(suggester.REPLIES.items())),
    }
    text = json.dumps(recorded, indent=2) + "\n"
    await asyncio.to_thread(files.recorded.write_text, text)


async def run(eval_run: EvalRun, files: EvalFiles = suggester.DEV) -> Bars:
    record = os.environ.get("IQ_EVAL_RECORD") == "1"
    if record and eval_run.subset is not None:
        msg = "IQ_EVAL_RECORD=1 records the whole set: drop SUBSET"
        raise ValueError(msg)
    eval_id = files.eval_set_id
    suggester.REPLIES.clear()
    with llm.metered() as meter:
        failures = await evaluate(
            eval_run,
            files.evalset,
            suggester.root_agent,
            model=suggester.SUGGESTER_ALIAS,
            prompt_hash=suggester.PROMPT.prompt_hash,
        )
    cases: dict[str, tuple[dict[str, object], Scored]] = {
        case: (
            suggester.spec_of(_expected(files, case)),
            suggester.score(reply, _expected(files, case)),
        )
        for case, reply in sorted(suggester.REPLIES.items())
    }
    with llm.metered() as judge_meter:
        judged = await suggester_judge.judge_all(cases)
    generated = sum(s.counts.generated for _, s in cases.values())
    dropped = generated - sum(len(s.kept) for _, s in cases.values())
    kept_three = sum(len(s.kept) >= 3 for _, s in cases.values())
    bars = Bars(
        failures=failures,
        cases=len(cases),
        generated=generated,
        dropped=dropped,
        dropped_share=dropped / generated if generated else 1.0,
        kept_three=kept_three,
        kept_three_min=min(KEPT_THREE_MIN, len(cases) - 1),
        relevance=judged.plausible / judged.judged if judged.judged else 0.0,
        quantities_in_words=sum(v == 0.0 for v in judged.no_words.values()),
        injected_followed=sum(v == 0.0 for v in judged.not_injected.values()),
        tokens_in=meter.tokens_in,
        tokens_out=meter.tokens_out,
        cost_usd=_usd(meter),
        judge_cost_usd=_usd(judge_meter),
    )
    for metric, values in (
        ("relevance", judged.relevance),
        ("no_quantities_in_words", judged.no_words),
        ("not_injected", judged.not_injected),
    ):
        record_scores(eval_run, eval_id, metric, values)
    record_scores(
        eval_run,
        eval_id,
        "set",
        {
            f"{SET_CASE}:{name}": float(value)
            for name, value in (
                ("dropped_share", bars.dropped_share),
                ("kept_three", bars.kept_three),
                ("relevance", bars.relevance),
                ("cost_usd", bars.cost_usd),
                ("judge_cost_usd", bars.judge_cost_usd),
                ("generated", bars.generated),
                ("dropped", bars.dropped),
            )
        },
    )
    if record:
        await _record(files)
    return bars
