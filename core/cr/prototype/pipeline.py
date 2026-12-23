"""PROTOLAB's simulation, no database of ours (ADR 0012 §3, §4): the frame, its records
(read from a connected source where it mapped one, §3a), then the logic runs in
parallel (§12's two since 0.6.0, k = 3 with the switch off), then every scenario by
system run in the sandbox, as-is and to-be (proposed fields only in to-be runs), the
to-be also under the sweep's alternative param values, so code can check each
scenario's claims (check 5), compare the runs cell by cell and pick. Every figure is the sandbox's.

With ``agent.TWO_RUNS`` (§12) the frame is the same, Run 2 writes it when Run 1's is
refused twice, and ``two_runs.py`` takes over from there. One run's derivation is
``runs.py``; only this package imports ``core.sandbox`` (§8.3). The job's database side
is ``store.py``; the job itself is the package's ``simulate``.
"""

import asyncio
from collections.abc import Awaitable, Sequence
from dataclasses import dataclass, replace
from datetime import datetime

from core import llm
from core.agents.protolab import agent, cells, pick, rounding
from core.agents.protolab.frame_clean import FRAME_CLEANED
from core.agents.protolab.inputs import Inputs
from core.agents.protolab.schemas import Failure, Finding, Frame, Logic, Matrix, Run
from core.agents.runtime.run import AgentSpec
from core.cr import kept as kept_records
from core.cr import records
from core.cr.prototype import derive, inherited, two_runs
from core.cr.prototype import matrix as sim_matrix
from core.cr.prototype.inputs import Read
from core.cr.prototype.matrix import sweep_plan, sweep_rows
from core.cr.prototype.runs import (
    Framed,
    Frames,
    Outcome,
    RunOut,
    ready_now,
    run_logic,
)
from core.db.cr_rows import RunResult
from core.sandbox import Sandbox, SandboxError

__all__ = ["Derived", "Outcome", "derive_runs", "simulate_inputs"]


@dataclass(frozen=True)
class Derived:
    """One of the k runs of a re-derivation: the run, its summed ledger result and
    when it started."""

    run: Run
    result: RunResult
    started: datetime


async def derive_runs(
    inputs: Inputs,
    frame: Frame,
    box: Sandbox,
    trace: str,
    specs: Sequence[AgentSpec[Logic]] = agent.LOGIC,
) -> tuple[list[Derived], bool]:
    """The k runs (``specs``: two runs' ``agent.TWO_LOGIC``, §12.9) on an accepted
    ``frame``, with no sweep: act 6's re-derivation of
    ``inputs.systems`` at a newer commit (``core.cr.rederive``, ADR 0012 §6). Each
    keeps its as-is alone, with every check the simulation's runs pass on it (cites,
    the AST, figures, the trace). Returns the runs that finished and whether the
    sandbox failed under any other (its run is lost, the finished ones are kept so
    their spend is recorded); any other error is raised."""
    told = derive.without_rows(frame)
    ready = ready_now(Frames(told, frame), [])
    done = await asyncio.gather(
        *(
            run_logic(
                i, spec, inputs, told, box, ready=ready, trace=trace, today_only=True
            )
            for i, spec in enumerate(specs)
        ),
        return_exceptions=True,
    )
    for d in done:
        if isinstance(d, BaseException) and not isinstance(d, SandboxError):
            raise d
    finished = [
        Derived(d.run, d.result, d.started) for d in done if isinstance(d, RunOut)
    ]
    return finished, len(finished) < len(done)


def _frame_failed(result: RunResult) -> str | None:
    if result.outcome == "schema_invalid":
        return "frame_invalid"
    failed = result.error_kind
    return failed if failed == llm.MODEL_AUTH else f"frame:{failed}"


async def _framed(read: Read, trace: str, *, swap: bool) -> Framed | Outcome:
    """The frame, with §12.4's swap when ``swap``: Run 1's refused twice, Run 2's
    alias writes it. Then its records, read where it mapped a source."""
    inputs = read.inputs
    framed = await derive.frame(inputs, trace)
    ledger = [(agent.FRAME.model, framed.started, framed.result)]
    first_refused = int(framed.attempts > 1)
    swapped = swap and framed.result.outcome == "schema_invalid"
    if swapped:
        spec = agent.FRAMES[agent.GENERATORS[1]]
        framed = await derive.frame(inputs, trace, spec)
        ledger.append((spec.model, framed.started, framed.result))
        first_refused += int(framed.attempts > 1)
    calls = len(ledger)
    if framed.output is None:
        return Outcome(
            framed.result.outcome,
            _frame_failed(framed.result),
            ledger=ledger,
            frames=calls,
            derivations=calls,
            first_refused=first_refused,
            frame_refused=framed.problems,
        )
    told = kept_records.with_kept(framed.output, read.kept)
    kept = {k.record_id: k.stored() for k in read.kept}
    gathered = await records.gather(told, kept, read.sources)
    # ADR 0015 §4: the signed cases join the frame as run, never the frame as told
    gathered, entries = inherited.join(
        gathered, read.inherited, inputs.decisions, inputs.bound
    )
    base = Outcome(
        "error",
        records=gathered.records,
        record_source=(gathered.sources or [records.GENERATED])[0],
        ledger=ledger,
        frames=calls,
        derivations=calls,
        first_refused=first_refused,
        # a decimal output let through without its rounding stays unrounded (0.7.0)
        frame_refused=rounding.waived(framed.output),
    )
    return Framed(told, gathered, base, swapped, entries, framed.cleaned)


async def _k3(read: Read, box: Sandbox, trace: str, got: Framed) -> Outcome:
    """The k = 3 runs on the accepted frame: majority cells and the canonical run."""
    inputs, frame = read.inputs, got.gathered.frame
    skip = inherited.ids(got.baselines)
    plan, unswept = sweep_plan(frame, skip=skip)
    ready = ready_now(Frames(got.told, frame), plan, skip)
    done = await asyncio.gather(
        *(
            run_logic(i, spec, inputs, got.told, box, ready=ready, trace=trace)
            for i, spec in enumerate(agent.LOGIC)
        )
    )
    ledger = got.base.ledger + [
        (agent.LOGIC[i].model, d.started, d.result) for i, d in enumerate(done)
    ]
    runs = [d.run for d in done]
    alts = {k: v for d in done for k, v in d.alts.items()}
    verified, dropped = sim_matrix.verified(frame, runs, alts)
    base = replace(
        got.base,
        ledger=ledger,
        dropped=dropped,
        dropped_claims=sim_matrix.dropped_claims(frame, verified, runs, alts),
        derivations=got.base.derivations + len(done) * len(inputs.systems),
        first_refused=got.base.first_refused + sum(d.first_refused for d in done),
    )
    auth = any(f.detail == llm.MODEL_AUTH for r in runs for f in r.failures)
    if not verified:
        kind = llm.MODEL_AUTH if auth else "no_scenarios"
        return replace(base, error_kind=kind, frame=frame, runs=runs)
    ids = {s.id for s in verified}
    frame = sim_matrix.with_scenarios(frame, verified)
    runs = [
        r.model_copy(update={"cells": [c for c in r.cells if c.scenario in ids]})
        for r in runs
    ]
    chosen = cells.canonical(runs)
    if chosen is None:
        kind = llm.MODEL_AUTH if auth else "runs_failed"
        return replace(base, error_kind=kind, frame=frame, runs=runs)
    calls = sum(d.calls for d in done)
    picks = pick.everywhere((s.ref.id for s in inputs.systems), chosen)  # k = 3
    matrix = sim_matrix.matrix(inputs, frame, runs, picks, calls, unswept)
    swept = sweep_rows(frame, runs, alts, skip=skip)
    return replace(
        base,
        outcome="ok",
        frame=frame,
        runs=runs,
        matrix=matrix,
        canonical=chosen,
        picks=picks,
        swept=swept,
    )


def _cleaned(done: Outcome, cleaned: tuple[str, ...]) -> Outcome:
    """Every run ran on the cleaned frame: each records what was cleaned, waived."""
    if not cleaned:
        return done
    waived = [Failure(kind=FRAME_CLEANED, detail=c) for c in cleaned]
    runs = [
        r.model_copy(update={"failures": [*r.failures, *waived]}) for r in done.runs
    ]
    return replace(done, runs=runs)


async def simulate_inputs(
    read: Read,
    box: Sandbox | None,
    trace: str,
    *,
    two: bool | None = None,
    on_runs: two_runs.OnRuns | None = None,
) -> Outcome:
    """The whole simulation on ``read``, no database: the frame, then §12's two runs,
    or k = 3 with ``two`` false (``agent.TWO_RUNS`` when None; the eval sets it per
    run). ``on_runs`` gets the two runs' provisional outcome, settled as the final one
    is, before the evaluator scores (§12.15); k = 3 never calls it."""
    two = agent.TWO_RUNS if two is None else two
    inputs = read.inputs
    if not inputs.systems:
        finding = Finding(kind="no_logic", read=read.read, tried=read.tried)
        return Outcome("no_logic", matrix=Matrix(systems=[], cells=[], finding=finding))
    if box is None:
        msg = "a system can be read but no sandbox is configured (IQ_SANDBOX_URL)"
        raise RuntimeError(msg)
    got = await _framed(read, trace, swap=two)
    if isinstance(got, Outcome):
        return got
    if not two:
        done = await _k3(read, box, trace, got)
    else:

        def settled(provisional: Outcome) -> Awaitable[None]:
            assert on_runs is not None  # noqa: S101 - passed only when given
            return on_runs(_settled(provisional, got))

        done = await two_runs.simulate(
            inputs, box, trace, got, settled if on_runs else None
        )
    return _settled(done, got)


def _settled(done: Outcome, got: Framed) -> Outcome:
    return inherited.settle(_cleaned(done, got.cleaned), got.baselines)
