"""The simulate eval's stored runs (ADR 0012 §12.10): each case's frame, runs (their
Logic and cells), Run 2's cases, the picks and the evaluation, kept in the git-ignored
``evals/out/<run_id>.<eval_id>.runs.json`` so the Evaluation eval can build natural
pairs from them later, with no generator call.

**No read row is kept:** a ``row:`` record, its scenario (whose ``record_id`` is the
row's key) and every cell computed on one leave, so the evaluator never sees a read
scenario built from these, as ``eval_input.build`` shows none without a fallback.
Synthetic cases only, never uploaded.
"""

import json
from typing import Any

from core.agents.protolab.schemas import READ_ID
from core.cr.prototype.runs import Outcome
from evals.harness import EvalRun


def kept(done: Outcome) -> dict[str, Any]:
    frame = done.frame
    read = (
        {s.id for s in frame.scenarios if s.record_id.startswith(READ_ID)}
        if frame
        else set[str]()
    )
    runs = [
        r.model_copy(update={"cells": [c for c in r.cells if c.scenario not in read]})
        for r in done.runs
    ]
    shown = (
        frame.model_copy(
            update={
                "records": [
                    r for r in frame.records if not str(r.get("id")).startswith(READ_ID)
                ],
                "scenarios": [s for s in frame.scenarios if s.id not in read],
            }
        )
        if frame
        else None
    )
    return {
        "outcome": done.outcome,
        "frame": shown.model_dump(mode="json") if shown else None,
        "runs": [r.model_dump(mode="json") for r in runs],
        "cases": done.cases.model_dump(mode="json") if done.cases else None,
        "picks": [p.model_dump(mode="json") for p in done.pick_rows or []],
        "evaluation": (
            done.evaluation.model_dump(mode="json") if done.evaluation else None
        ),
    }


def keep(eval_run: EvalRun, eval_id: str, case_id: str, done: Outcome) -> None:
    """Add one case to its set's file (rewritten whole, as the failures file is)."""
    path = eval_run.out_dir / f"{eval_run.run_id}.{eval_id}.runs.json"
    stored: dict[str, Any] = (
        json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
    )
    stored[case_id] = kept(done)
    path.write_text(json.dumps(stored), encoding="utf-8")
