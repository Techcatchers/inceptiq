"""Two generators in place of k = 3 (ADR 0012 §12.2), behind ``agent.TWO_RUNS``: on
the accepted frame, in parallel, Run 1's Logic per system (``workhorse``), Run 2's
(``crosscheck``) and Run 2's own cases (on Run 1's alias after the frame swap). Code
adds the accepted cases to the frame (``cases_check.union``), both runs' programs run
on every case, the gates keep a failing run out of its system, code picks per system
(``pick.choose``) on the evaluator's scores (``evaluate.py``, both orders, every
system both runs passed; no call when none did), and check 5 runs on the picked runs,
never dropping a case a close call's runs differ on (its failed claims go, the case
stays). With no evaluation code picks alone: a material difference is a close call.
Every figure is the sandbox's.
"""

import asyncio
from collections.abc import Awaitable, Callable, Mapping, Sequence
from dataclasses import dataclass, replace
from typing import Literal

from core import llm
from core.agents.protolab import agent, cases_check, pick
from core.agents.protolab.accept import WAIVED
from core.agents.protolab.case_schemas import Cases, StoredCases
from core.agents.protolab.draft_check import DRAFT_REFUSED
from core.agents.protolab.eval_input import Basis
from core.agents.protolab.inputs import Inputs
from core.agents.protolab.pick import Candidate, Pick
from core.agents.protolab.schemas import Frame, Run, Scenario, StoredRecord
from core.cr import records
from core.cr.prototype import derive, evaluate, inherited
from core.cr.prototype import matrix as sim_matrix
from core.cr.prototype.derive import Called
from core.cr.prototype.evaluate import Evaluated
from core.cr.prototype.matrix import MAX_SCENARIOS, sweep_plan, sweep_rows
from core.cr.prototype.runs import Framed, Frames, Outcome, Ready, RunOut, run_logic
from core.sandbox import Sandbox


@dataclass(frozen=True)
class _Union:
    ready: Ready
    unswept: list[str]
    stored: StoredCases
    called: Called[Cases]
    added: list[StoredRecord]


def _refused(called: Called[Cases]) -> list[str]:
    if called.result.outcome == "error":
        return [f"the call failed: {called.result.error_kind or 'error'}"]
    return derive.refusals(called.problems) or ["refused"]


type Writer = Literal[1, 2]


async def _union(inputs: Inputs, got: Framed, writer: Writer, trace: str) -> _Union:
    """The cases call, then the frames with what code accepted of it. A refused or
    failed call adds nothing (``cases_refused``): Run 1's cases stand."""
    spec = agent.CASES[agent.GENERATORS[writer - 1]]
    called = await derive.cases(spec, inputs, got.told, trace)
    told, ran = got.told, got.gathered.frame
    added: list[StoredRecord] = []
    if called.output is None:
        stored = StoredCases(run=writer, accepted=None, problems=_refused(called))
    else:
        told, accepted, twins, repeats = cases_check.union(called.output, got.told)
        stored = StoredCases(
            run=writer,
            accepted=accepted,
            duplicate_records=twins,
            duplicate_scenarios=repeats,
        )
        ran = ran.model_copy(
            update={
                "records": [*ran.records, *accepted.records],
                "scenarios": [
                    *ran.scenarios,
                    *(
                        Scenario.model_validate(s.model_dump())
                        for s in accepted.scenarios
                    ),
                ],
            }
        )
        added = [  # generated, never read (§12.4 rule 7)
            StoredRecord(id=str(r["id"]), source=records.GENERATED, values=dict(r))
            for r in accepted.records
        ]
    # k = 3's cap plus Run 2's accepted cases: every case of the union is swept
    cap = MAX_SCENARIOS + (len(stored.accepted.scenarios) if stored.accepted else 0)
    skip = inherited.ids(got.baselines)  # ADR 0015 §4: run, never swept
    plan, unswept = sweep_plan(ran, cap, skip)
    ready = Ready(Frames(told, ran), plan, cap, skip)
    return _Union(ready, unswept, stored, called, added)


def passed(run: Run, system: str) -> bool:
    """Every hard gate after its retry (§12.2 step 5): the logic came back and nothing
    but a dropped draft or line failed on ``system``."""
    return any(rl.logic.system == system for rl in run.logic) and not any(
        f.system == system and f.kind not in WAIVED for f in run.failures
    )


def _claims(frame: Frame) -> int:
    return sum(len(s.exercises) for s in frame.scenarios)


def _candidates(
    system: str,
    runs: Sequence[Run],
    frame: Frame,
    dropped: Mapping[tuple[int, str], int],
    first: Sequence[dict[str, bool]],
) -> list[Candidate]:
    """Each run on ``system``: its gates, the claims it holds on its own (check 5,
    each run against itself) and whether its draft stood."""
    out: list[Candidate] = []
    for i, run in enumerate(runs):
        draft = not any(
            f.system == system and f.kind == DRAFT_REFUSED for f in run.failures
        )
        out.append(
            Candidate(
                run=i,
                passed=passed(run, system),
                checks_passed=_claims(frame) - dropped[i, system] + draft,
                first_refused=int(first[i].get(system, False)),
            )
        )
    return out


def _picks(
    systems: Sequence[str],
    runs: Sequence[Run],
    frame: Frame,
    candidates: Mapping[str, list[Candidate]],
    scores: Mapping[str, list[dict[str, float]]],
) -> list[Pick]:
    """The pick per system (§12.7), before check 5, on the evaluator's means where it
    scored the system; with none, a material difference on any case of the union is
    a close call."""
    found: list[Pick] = []
    for system in systems:
        differ = bool(pick.differing(runs[0], runs[1], system, frame.outputs))
        mine = scores.get(system)
        p = pick.choose(system, candidates[system], differ=differ, scores=mine)
        if p is not None:
            found.append(p)
    return found


def _both(candidates: Mapping[str, list[Candidate]], runs: Sequence[Run]) -> list[str]:
    """The systems both runs passed: the evaluator scores these, and none means no
    evaluator call."""
    if len(runs) != 2:
        return []
    return [s for s, found in candidates.items() if all(c.passed for c in found)]


async def _evaluate(  # noqa: PLR0913 - one evaluation's inputs, by name
    inputs: Inputs,
    u: _Union,
    runs: Sequence[Run],
    candidates: Mapping[str, list[Candidate]],
    dropped: Mapping[tuple[int, str], int],
    *,
    writer: Writer,
    trace: str,
) -> Evaluated | None:
    """The evaluator on every system both runs passed (§12.2 step 7); None, with no
    call, when there is none."""
    both = _both(candidates, runs)
    if not both:
        return None
    accepted = u.stored.accepted.scenarios if u.stored.accepted else []
    mine = {s.id for s in accepted}
    cases = writer - 1  # the run that wrote the cases; the frame is the other's
    frames = u.ready.frames
    basis = Basis(
        inputs=inputs,
        told=frames.told,
        ran=frames.ran,
        runs=runs,
        systems=both,
        claims_dropped=dropped,
        writers={
            s.id: cases if s.id in mine else 1 - cases for s in frames.told.scenarios
        },
    )
    return await evaluate.evaluate(basis, trace)


def _checked(
    frame: Frame, verified: Sequence[Scenario], split: set[str]
) -> list[Scenario]:
    """Check 5's scenarios, in the frame's order, plus every scenario a close call's
    two runs differ on, with its failed claims emptied: check 5 never hides a
    difference nobody decided (§12.6, §12.8)."""
    kept = {s.id: s for s in verified}
    return [
        kept.get(s.id) or s.model_copy(update={"exercises": []})
        for s in frame.scenarios
        if s.id in kept or s.id in split
    ]


type OnRuns = Callable[[Outcome], Awaitable[None]]
"""Called once with the provisional outcome (code's picks, no scores) when both runs
and the cases are in and the evaluator is about to score (§12.15 a): the job stores
it so Simulate shows the runs meanwhile. The pipeline never touches the database."""


async def simulate(
    inputs: Inputs,
    box: Sandbox,
    trace: str,
    got: Framed,
    on_runs: OnRuns | None = None,
) -> Outcome:
    """The two runs on ``got``'s accepted frame (§12.2 steps 2 to 8); ``on_runs``
    before the evaluator, only when it will be called."""
    writer: Writer = 1 if got.swapped else 2  # who writes the cases
    union = asyncio.ensure_future(_union(inputs, got, writer, trace))

    async def ready() -> Ready:
        return (await union).ready

    waiting = asyncio.ensure_future(ready())
    runs_out = [
        asyncio.ensure_future(
            run_logic(i, spec, inputs, got.told, box, ready=waiting, trace=trace)
        )
        for i, spec in enumerate(agent.TWO_LOGIC)
    ]
    try:
        done = await asyncio.gather(*runs_out)
        u = await union
    finally:  # a failure in one (a SandboxError) cancels the other run and the cases
        for task in (union, waiting, *runs_out):
            task.cancel()
    frame = u.ready.frames.ran
    runs = [d.run for d in done]
    alts = {k: v for d in done for k, v in d.alts.items()}
    systems = [s.ref.id for s in inputs.systems]
    base = replace(
        got.base,
        records=[*got.base.records, *u.added],
        cases=u.stored,
        ledger=[
            *got.base.ledger,
            *((d.run.model, d.started, d.result) for d in done),
            (
                agent.CASES[agent.GENERATORS[writer - 1]].model,
                u.called.started,
                u.called.result,
            ),
        ],
        derivations=got.base.derivations + len(done) * len(systems) + 1,
        first_refused=got.base.first_refused
        + sum(d.first_refused for d in done)
        + int(u.called.attempts > 1),
    )
    first = [d.first for d in done]
    dropped = {
        (i, s): sim_matrix.verified(frame, runs, alts, {s: [i]})[1]
        for s in systems
        for i in range(len(runs))
    }
    candidates = {s: _candidates(s, runs, frame, dropped, first) for s in systems}
    if on_runs is not None and _both(candidates, runs):  # the provisional view
        await on_runs(_tail(base, inputs, u, done, candidates, {}))
    ev = await _evaluate(
        inputs, u, runs, candidates, dropped, writer=writer, trace=trace
    )
    if ev is not None:
        base = replace(base, ledger=[*base.ledger, *ev.ledger], evaluation=ev.stored)
    return _tail(base, inputs, u, done, candidates, ev.scores if ev else {})


def _tail(
    base: Outcome,
    inputs: Inputs,
    u: _Union,
    done: Sequence[RunOut],
    candidates: Mapping[str, list[Candidate]],
    scores: Mapping[str, list[dict[str, float]]],
) -> Outcome:
    """The picks, check 5 and the matrix, called twice (§12.15 a): with no scores
    it is §12.7's no-evaluation outcome (code's picks, a material difference code's
    close call), the provisional view; with the evaluator's, the final one."""
    frame = u.ready.frames.ran
    runs = [d.run for d in done]
    alts = {k: v for d in done for k, v in d.alts.items()}
    systems = [s.ref.id for s in inputs.systems]
    picks = _picks(systems, runs, frame, candidates, scores)  # kept through check 5
    auth = any(f.detail == llm.MODEL_AUTH for r in runs for f in r.failures)
    if not picks:
        kind = llm.MODEL_AUTH if auth else "runs_failed"
        return replace(base, error_kind=kind, frame=frame, runs=runs)
    split = {
        s
        for p in picks
        if p.verdict == "close_call"
        for s in pick.differing(runs[0], runs[1], p.system, frame.outputs)
    }
    picked = {p.system: [p.run] for p in picks}
    held, dropped = sim_matrix.verified(frame, runs, alts, picked)
    claims = sim_matrix.dropped_claims(frame, held, runs, alts, picked)
    verified = _checked(frame, held, split)
    others = {
        p.system: [1 - p.run] if p.verdict != "single" else [p.run] for p in picks
    }
    dropped_other = sim_matrix.verified(frame, runs, alts, others)[1] if others else 0
    base = replace(
        base,
        dropped=dropped,
        dropped_other=dropped_other,
        dropped_claims=claims,
    )
    if not verified:
        kind = llm.MODEL_AUTH if auth else "no_scenarios"
        return replace(base, error_kind=kind, frame=frame, runs=runs)
    ids = {s.id for s in verified}
    frame = sim_matrix.with_scenarios(frame, verified)
    runs = [
        r.model_copy(update={"cells": [c for c in r.cells if c.scenario in ids]})
        for r in runs
    ]
    chosen = {p.system: p.run for p in picks}
    calls = sum(d.calls for d in done)
    matrix = sim_matrix.matrix(
        inputs, frame, runs, chosen, calls, u.unswept, picks=picks
    )
    return replace(
        base,
        outcome="ok",
        frame=frame,
        runs=runs,
        matrix=matrix,
        picks=chosen,
        pick_rows=picks,
        swept=sweep_rows(frame, runs, alts, u.ready.cap, u.ready.skip),
    )
