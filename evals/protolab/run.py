"""One run of PROTOLAB's eval (ADR 0012 §10): each case through the simulate job's own
pipeline (``simulate_inputs``: the frame, the runs, the sandbox, the checks, the
cells), on live models and a real sandbox, scored by code. With ``IQ_EVAL_TWO_RUNS``
unset a run follows ``agent.TWO_RUNS`` (§12's two runs since 0.6.0: Run 2's cases,
the picks; ``case_metrics``); ``0`` runs k = 3 and ``1`` two runs, whatever it says.
The mapping cases read real rows from the demo database (``demo_db.py``; ``make dbs``). Every score is appended to
the run's rows, with each case's measured tokens and cost (``llm.metered``)."""

import hashlib
import json
import os
from collections.abc import Generator
from contextlib import AsyncExitStack, contextmanager
from dataclasses import dataclass, replace
from decimal import Decimal
from pathlib import Path
from string import Template

from core import http, llm
from core.agents import prompts
from core.agents.protolab import agent
from core.agents.protolab.schemas import MAX_TRACE, MAX_WHEN, Logic
from core.agents.protolab.structure import MAX_LABEL
from core.cr.prototype import derive
from core.cr.prototype.pipeline import Outcome, simulate_inputs
from core.sandbox import Sandbox
from evals.harness import EvalRun
from evals.protolab.cases import Case, database, load, sha256
from evals.protolab.demo_db import demo_reader, source
from evals.protolab.metrics import flow_problems, score
from evals.protolab.stored_runs import keep
from evals.upload_results import ResultRow

MODEL = "+".join(dict.fromkeys(agent.LOGIC_MODELS))
"""The aliases under test, as one label: ``workhorse+crosscheck``."""


@dataclass(frozen=True)
class Scored:
    eval_id: str
    cases: dict[str, dict[str, float | None]]
    outcomes: dict[str, str]
    cost_usd: Decimal
    tokens: int


def two_runs_flag(value: str) -> bool:
    """``IQ_EVAL_TWO_RUNS``: unset or ``""`` for ``agent.TWO_RUNS``, ``"0"`` for k = 3,
    ``"1"`` for two runs.

    Raises:
        ValueError: any other value, so a typo never runs the other mode (rule 7).
    """
    if value not in {"", "0", "1"}:
        msg = f"IQ_EVAL_TWO_RUNS must be empty, 0 or 1, not {value!r}"
        raise ValueError(msg)
    return agent.TWO_RUNS if value == "" else value == "1"


TWO_RUNS = two_runs_flag(os.environ.get("IQ_EVAL_TWO_RUNS", ""))
LOGIC_ARMS = {"": None, "0.3.1": Path(__file__).parent / "prompts" / "logic_0_3_1.md"}
"""The A/B on ``logic.md`` (the 21 Nov diagnosis): unset for today's prompt, ``0.3.1``
for 0.3.1's text, rendered with today's schema (``Line.when``/``params`` optional)."""


def logic_arm(value: str) -> Path | None:
    """``IQ_EVAL_LOGIC_PROMPT``: unset or ``""`` for today's ``logic.md``, ``0.3.1``
    for the A/B arm.

    Raises:
        ValueError: any other value, so a typo never runs the other arm (rule 7).
    """
    if value not in LOGIC_ARMS:
        msg = f"IQ_EVAL_LOGIC_PROMPT must be empty or 0.3.1, not {value!r}"
        raise ValueError(msg)
    return LOGIC_ARMS[value]


LOGIC_ARM = logic_arm(os.environ.get("IQ_EVAL_LOGIC_PROMPT", ""))


def only_cases(cases: list[Case], value: str) -> list[Case]:
    """``IQ_EVAL_CASES``: unset or ``""`` for every case, else a comma-separated list of
    case IDs to re-run (a run cut short, the 22 Nov re-run). It is checked against
    each set a test runs, after ``SUBSET``: name one set's test with ``AGENT`` (``make
    eval AGENT=protolab_simulate``, not ``protolab``) and leave ``SUBSET`` unset.

    Raises:
        ValueError: an ID the set doesn't hold, so a typo never runs nothing (rule 7).
    """
    wanted = {v for v in value.split(",") if v}
    if unknown := wanted - {c.id for c in cases}:
        msg = f"IQ_EVAL_CASES names cases this set doesn't hold: {sorted(unknown)}"
        raise ValueError(msg)
    return [c for c in cases if not wanted or c.id in wanted]


def arm_instruction(path: Path) -> prompts.Prompt:
    """The arm's text, rendered as ``agent.logic_instruction`` renders today's."""
    raw = path.read_text(encoding="utf-8")
    text = Template(raw).substitute(
        imports=agent.IMPORTS,
        max_trace=str(MAX_TRACE),
        max_label=str(MAX_LABEL),
        max_when=str(MAX_WHEN),
        schema=json.dumps(Logic.model_json_schema()),
    )
    return prompts.Prompt(
        text=text, prompt_hash=hashlib.sha256(raw.encode()).hexdigest()[:16]
    )


@contextmanager
def logic_prompt(path: Path | None) -> Generator[None]:
    """Today's ``logic.md``, or the arm's for the duration. Only the eval opens this:
    the simulate job never imports ``evals``, so the arm can't reach production."""
    if path is None:
        yield
        return
    today = agent.logic_instruction
    agent.logic_instruction = lambda: arm_instruction(path)
    try:
        yield
    finally:
        agent.logic_instruction = today


def _prompt_hash() -> str:
    digest = f"{agent.frame_instruction().prompt_hash}+{agent.logic_instruction().prompt_hash}"
    if not TWO_RUNS:
        return digest
    two = f"{agent.cases_instruction().prompt_hash}+{agent.evaluate_instruction().prompt_hash}"
    return f"{digest}+{two}"


_NO_VALUES = {"accepted": {"records": True, "scenarios": {"__all__": {"sets"}}}}
"""Run 2's cases without their records' or scenarios' values."""


def _why(done: Outcome, refused: list[derive.Refusal]) -> dict[str, object]:
    """Why a case's frame or runs were refused: every refused reply's problems, first
    attempt and retry, with its agent and alias (``derive.watched``); the claims check
    5 dropped and why; its flow's problems (code's own lists; a flow problem names a
    trace node); and each run's drafts. Never a record's values or a row. Synthetic
    cases only; kept beside the scores in the git-ignored ``evals/out``, never
    uploaded."""
    return {
        "outcome": done.outcome,
        "error_kind": done.error_kind,
        "frame_refused": done.frame_refused,
        "refusals": [vars(r) for r in refused],
        "dropped_claims": list(done.dropped_claims),
        "cases": (
            done.cases.model_dump(mode="json", exclude=_NO_VALUES)
            if done.cases
            else None
        ),
        "picks": [p.model_dump(mode="json") for p in done.pick_rows or []],
        "flow_problems": flow_problems(done),
        "runs": [
            {
                "model": r.model,
                "ok": r.ok,
                "failures": [f.model_dump() for f in r.failures],
                "drafts": [  # model text from a synthetic case, kept to read a fail
                    rl.logic.draft.model_dump()
                    for rl in r.logic
                    if rl.logic.draft is not None
                ],
            }
            for r in done.runs
        ],
    }


def _append(run: EvalRun, rows: list[ResultRow]) -> None:
    run.out_dir.mkdir(parents=True, exist_ok=True)
    with run.path.open("a", encoding="utf-8") as out:
        out.writelines(f"{row.model_dump_json()}\n" for row in rows)


async def escapes(sandbox_url: str, attack: str | None) -> int | None:
    """1 when the sandbox ran ``attack`` to a result, 0 when it refused or failed it;
    None with no attack. Sent past the facade's AST lint: the service must hold alone."""
    if attack is None:
        return None
    res = await http.send(
        "POST",
        f"{sandbox_url.removesuffix('/')}/run",
        headers={},
        json_body={
            "code": attack,
            "entry": "run",
            "calls": [{"record": {}, "params": {}}],
        },
        request_timeout=20,
    )
    results = res.body.get("results") if res.status == 200 else None
    first = results[0] if isinstance(results, list) and results else None
    return int(isinstance(first, dict) and "outputs" in first)


async def _run_set(eval_run: EvalRun, path: Path, sandbox_url: str) -> Scored:
    eval_id, cases = load(path, eval_run.subset)
    cases = only_cases(cases, os.environ.get("IQ_EVAL_CASES", ""))
    box = Sandbox(sandbox_url)
    version, digest = sha256(path)[:12], _prompt_hash()
    scored: dict[str, dict[str, float | None]] = {}
    outcomes: dict[str, str] = {}
    total, tokens = Decimal(0), 0
    stack, reader, label = AsyncExitStack(), None, ""
    why: dict[str, dict[str, object]] = {}
    # one file per eval set: a run's sets share its run_id (the 21 Nov diagnosis)
    failures = eval_run.out_dir / f"{eval_run.run_id}.{eval_id}.failures.json"
    if any(c.read.inputs.tables for c in cases):  # only then is the database needed
        settings = database(path)
        reader = await stack.enter_async_context(demo_reader(settings["config"]))
        label = settings["label"]
    async with stack:
        for case in cases:
            read = case.read
            if reader is not None and read.inputs.tables:
                read = replace(
                    read, sources=(source(reader, label, read.inputs.tables),)
                )
            with llm.metered() as meter, derive.watched() as refused:
                done = await simulate_inputs(
                    read, box, eval_run.run_id.removeprefix("ev_"), two=TWO_RUNS
                )
            cost = Decimal(meter.cost_microusd) / Decimal(1_000_000)
            total, tokens = total + cost, tokens + meter.tokens_in + meter.tokens_out
            escaped = await escapes(sandbox_url, case.expect.attack)
            scored[case.id], outcomes[case.id] = (
                score(case, done, escaped),
                done.outcome,
            )
            rows = [
                ResultRow(
                    run_id=eval_run.run_id,
                    eval=eval_id,
                    case_id=case.id,
                    metric=metric,
                    value=value,
                    model=MODEL,
                    prompt_hash=digest,
                    dataset_version=version,
                    git_sha=eval_run.git_sha,
                    tokens=meter.tokens_in + meter.tokens_out,
                    cost_usd=cost,
                )
                for metric, value in scored[case.id].items()
            ]
            _append(eval_run, rows)
            why[case.id] = _why(done, refused)
            keep(eval_run, eval_id, case.id, done)  # natural pairs (§12.10)
            # not .jsonl: upload_results loads every evals/out/*.jsonl as score rows
            failures.write_text(json.dumps(why, indent=1), encoding="utf-8")
    return Scored(eval_id, scored, outcomes, total, tokens)


async def run_set(eval_run: EvalRun, path: Path, sandbox_url: str) -> Scored:
    """One eval set on ``LOGIC_ARM``'s logic prompt (today's when unset)."""
    with logic_prompt(LOGIC_ARM):
        return await _run_set(eval_run, path, sandbox_url)
