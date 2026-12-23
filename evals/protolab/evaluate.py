"""The Evaluation eval's runner (ADR 0012 §12.10): every labelled pair through the
simulate job's own evaluator call (``derive.evaluate``: the prompt, the strict schema,
``evaluation_check`` and the one retry), both orders in parallel, on the alias
``IQ_EVAL_EVALUATOR`` names, then scored by code (``evaluate_metrics``). It makes no
generator call: each case's ``EvalInput`` was built by code from stored runs
(``evaluate_build``).

``IQ_EVAL_EVALUATOR`` is eval-only: the simulate job always runs ``agent.EVALUATE``,
and only this module (which production never imports) swaps its alias.
"""

import asyncio
import json
from dataclasses import dataclass, replace
from decimal import Decimal
from pathlib import Path

from core import llm
from core.agents.protolab import agent
from core.agents.protolab.eval_schemas import EvalInput, Evaluation, StoredEvaluation
from core.agents.runtime.run import AgentSpec
from core.cr.prototype import derive
from evals.harness import EvalRun
from evals.protolab.cases import sha256
from evals.protolab.evaluate_build import SET
from evals.protolab.evaluate_metrics import Case, score, summary
from evals.upload_results import ResultRow

CANDIDATES = ("evaluator", "fast", "everyday")
"""§12.3's three candidates, by alias: ``evaluator`` (Gemini 4 Hydrogen since 21 Nov), ``fast`` (Gemini 3.5 Flash)
and ``everyday`` (Sonnet 5.5). Only
``config/models.yaml`` names their models."""
SET_ROW = "_set"
"""The case ID the set's own metrics are stored under."""


def evaluator_alias(value: str) -> str:
    """``IQ_EVAL_EVALUATOR``: one of ``CANDIDATES``.

    Raises:
        ValueError: any other value, so a typo never runs another model (rule 7).
    """
    if value not in CANDIDATES:
        msg = f"IQ_EVAL_EVALUATOR must be one of {', '.join(CANDIDATES)}, not {value!r}"
        raise ValueError(msg)
    return value


def load(path: Path = SET, subset: int | None = None) -> tuple[str, list[Case]]:
    data = json.loads(path.read_text(encoding="utf-8"))
    cases = [
        Case(
            id=c["id"],
            kind=c["kind"],
            right=c["right"],
            planted=c["planted"],
            material=c["material"],
            labels=c["labels"],
            given=EvalInput.model_validate(c["input"]),
        )
        for c in data["cases"]
    ]
    return data["eval_set_id"], cases[:subset] if subset else cases


def swap(given: EvalInput) -> EvalInput:
    """Order 1's input from order 0's: Run 2 is ``a`` (``eval_input.build``'s order
    1, which a test keeps equal)."""
    flip = {"a": "b", "b": "a"}
    return given.model_copy(
        update={
            "scenarios": [
                s.model_copy(update={"by": flip.get(s.by, s.by)})
                for s in given.scenarios
            ],
            "runs": [
                r.model_copy(update={"label": flip[r.label]})
                for r in reversed(given.runs)
            ],
        }
    )


def spec_for(alias: str) -> AgentSpec[Evaluation]:
    return replace(agent.EVALUATE, model=evaluator_alias(alias))


async def evaluate(spec: AgentSpec[Evaluation], case: Case) -> StoredEvaluation:
    """Both orders, as ``core.cr.prototype.evaluate`` calls them."""
    trace = "e" * 32
    called = await asyncio.gather(
        *(derive.evaluate(spec, g, trace) for g in (case.given, swap(case.given)))
    )
    return StoredEvaluation(
        alias=spec.model, version=spec.version, orders=[c.output for c in called]
    )


@dataclass(frozen=True)
class Scored:
    eval_id: str
    cases: dict[str, dict[str, float | None]]
    summary: dict[str, float | None]


def _rows(
    base: dict[str, str],
    case_id: str,
    scores: dict[str, float | None],
    cost: Decimal | None = None,
) -> list[ResultRow]:
    """One row per metric; ``base`` holds the run's provenance."""
    return [
        ResultRow.model_validate(
            {**base, "case_id": case_id, "metric": m, "value": v, "cost_usd": cost}
        )
        for m, v in scores.items()
    ]


async def run_set(eval_run: EvalRun, alias: str, path: Path = SET) -> Scored:
    """The set on ``alias``; each case's scores and cost, then the set's, appended to
    ``evals/out/<run_id>.jsonl``."""
    spec = spec_for(alias)
    eval_id, cases = load(path, eval_run.subset)
    base = {
        "run_id": eval_run.run_id,
        "eval": eval_id,
        "model": alias,
        "prompt_hash": agent.evaluate_instruction().prompt_hash,
        "dataset_version": sha256(path)[:12],
        "git_sha": eval_run.git_sha,
    }
    scored: dict[str, dict[str, float | None]] = {}
    rows: list[ResultRow] = []
    for case in cases:
        with llm.metered() as meter:
            stored = await evaluate(spec, case)
        cost = Decimal(meter.cost_microusd) / Decimal(1_000_000)
        scored[case.id] = {**score(case, stored), "cost_usd": float(cost)}
        rows += _rows(base, case.id, scored[case.id], cost)
    total = summary(cases, list(scored.values()))
    rows += _rows(base, SET_ROW, total)
    eval_run.out_dir.mkdir(parents=True, exist_ok=True)
    with eval_run.path.open("a", encoding="utf-8") as out:
        out.writelines(f"{row.model_dump_json()}\n" for row in rows)
    return Scored(eval_id, scored, total)
