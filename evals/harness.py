"""Eval harness (PRD 08 §3, 14 §3): runs an ADK eval set, through ``core.agents.runtime``,
with our custom metrics and the user simulator on the ``fast`` alias. It appends one JSONL
row per case and metric to ``evals/out/<run_id>.jsonl``, which ``evals.upload_results`` loads.
"""

import asyncio
import hashlib
import os
import subprocess
import uuid
from dataclasses import dataclass
from pathlib import Path

from core.agents.runtime.evaluation import Agent, EvalOutcome, run_eval_set
from evals.upload_results import OUT_DIR, ResultRow

SIMULATOR_ALIAS = "fast"  # PRD 08 §3: Gemini Flash, on the GCP credits
TOKENS_METRIC = "token_usage_v1"  # ADK reports it for every case


@dataclass(frozen=True)
class EvalRun:
    """One harness run. Every eval in it appends to the same file."""

    run_id: str
    git_sha: str
    subset: int | None = None
    out_dir: Path = OUT_DIR

    @property
    def path(self) -> Path:
        return self.out_dir / f"{self.run_id}.jsonl"


def git_sha() -> str:
    """CI's commit, else HEAD. With neither, results can't be versioned (08 §1), so it fails."""
    if sha := os.environ.get("GITHUB_SHA"):
        return sha
    return subprocess.run(
        ["git", "rev-parse", "HEAD"],  # noqa: S607 - git from PATH, fixed arguments
        check=True,
        capture_output=True,
        text=True,
    ).stdout.strip()


def start_run(subset: int | None = None) -> EvalRun:
    return EvalRun(run_id=f"ev_{uuid.uuid4().hex}", git_sha=git_sha(), subset=subset)


def _append_rows(
    run: EvalRun,
    eval_set_file: Path,
    outcome: EvalOutcome,
    model: str | None,
    prompt_hash: str | None,
) -> None:
    tokens = {s.case_id: s.score for s in outcome.scores if s.metric == TOKENS_METRIC}
    version = hashlib.sha256(eval_set_file.read_bytes()).hexdigest()[:12]
    rows = [
        ResultRow(
            run_id=run.run_id,
            eval=outcome.eval_set_id,
            case_id=s.case_id,
            metric=s.metric,
            value=s.score,
            model=model,
            prompt_hash=prompt_hash,
            dataset_version=version,
            git_sha=run.git_sha,
            tokens=None if (t := tokens.get(s.case_id)) is None else int(t),
        )
        for s in outcome.scores
    ]
    run.out_dir.mkdir(parents=True, exist_ok=True)
    with run.path.open("a", encoding="utf-8") as out:
        out.writelines(f"{row.model_dump_json()}\n" for row in rows)


async def evaluate(
    run: EvalRun,
    eval_set_file: Path,
    agent: Agent,
    *,
    model: str | None = None,
    prompt_hash: str | None = None,
) -> str | None:
    """Run ``eval_set_file`` against ``agent`` and append its rows, passing or not.

    ``model`` (the agent's alias) and ``prompt_hash`` describe the agent under test (14 §7).
    Returns ADK's failure report, or None when every case passed.
    """
    outcome = await run_eval_set(
        agent, eval_set_file, simulator_alias=SIMULATOR_ALIAS, subset=run.subset
    )
    await asyncio.to_thread(
        _append_rows, run, eval_set_file, outcome, model, prompt_hash
    )
    return outcome.failures


SET_CASE = "__set__"
"""The ``case_id`` of a row that scores a whole set, not one case."""


def record_set_mean(
    run: EvalRun, eval_set_id: str, metric: str, case_ids: set[str]
) -> float:
    """The mean of ``metric`` over ``case_ids`` in this run, appended as one row
    (``case_id`` ``__set__``, metric ``<metric>_mean``): a gate on the set, not a case.

    Raises:
        ValueError: the run holds no score for those cases.
    """
    rows = [
        ResultRow.model_validate_json(line)
        for line in run.path.read_text(encoding="utf-8").splitlines()
    ]
    scored = [
        r
        for r in rows
        if r.eval == eval_set_id and r.metric == metric and r.case_id in case_ids
    ]
    values = [r.value for r in scored if r.value is not None]
    if not values:
        msg = f"no {metric} scores for {eval_set_id} in {run.path}"
        raise ValueError(msg)
    mean = sum(values) / len(values)
    row = scored[0].model_copy(
        update={
            "case_id": SET_CASE,
            "metric": f"{metric}_mean",
            "value": mean,
            "tokens": None,
        }
    )
    with run.path.open("a", encoding="utf-8") as out:
        out.write(f"{row.model_dump_json()}\n")
    return mean


def record_scores(
    run: EvalRun, eval_set_id: str, metric: str, values: dict[str, float]
) -> None:
    """Append one row per case of ``values`` (a case ID, or ``__set__`` for the set)
    for ``metric``, copying an ADK row of this set for what produced it: for metrics
    scored after ADK's pass, such as a judge's.

    Raises:
        ValueError: the run holds no row for the set yet.
    """
    rows = [
        ResultRow.model_validate_json(line)
        for line in run.path.read_text(encoding="utf-8").splitlines()
    ]
    template = next((r for r in rows if r.eval == eval_set_id), None)
    if template is None:
        msg = f"no rows for {eval_set_id} in {run.path}"
        raise ValueError(msg)
    with run.path.open("a", encoding="utf-8") as out:
        out.writelines(
            template.model_copy(
                update={
                    "case_id": case,
                    "metric": metric,
                    "value": value,
                    "tokens": None,
                }
            ).model_dump_json()
            + "\n"
            for case, value in values.items()
        )
