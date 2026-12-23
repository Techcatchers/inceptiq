"""The keep's re-run, with no model (ADR 0012 §4): when only the kept records changed
since the CR's latest ``ok`` simulation (same ``basis``), its frame and every run's code
run again in the sandbox on the new record set: the earlier keeps' records out, the
current ones in as scenarios "Added by <person>". The cells, the canonical run and the
sweep are recomputed by code. A keep costs sandbox time only, and the figures are the
ones Try your own showed.

A close call answered with a run (§12.8) re-runs here too: ``basis`` leaves its
decision out, so a two-run row's stored picks are copied across and that system's is
fixed to the chosen run (``close_call.with_answers``); the figures are the ones the
person chose.

Note: check 4's trace problems on a kept record don't refuse code that passed on
the frame's records; the cell keeps its outputs and trace. Refuse per cell if a kept
record's trace ever shows a node the flow can't place.
"""

import asyncio
from collections.abc import Mapping, Sequence
from dataclasses import replace

from core.agents.protolab import cells, pick
from core.agents.protolab.eval_schemas import StoredEvaluation
from core.agents.protolab.figures import allowed_figures
from core.agents.protolab.inputs import Inputs, Piece, SystemIn
from core.agents.protolab.pick import Pick
from core.agents.protolab.schemas import (
    Frame,
    Matrix,
    Outputs,
    OutputSpec,
    Run,
    SystemRef,
)
from core.cr import coverage
from core.cr.bundle import Bundle
from core.cr.conformance import Pinned, pinned
from core.cr.kept import SOURCE, Kept, with_kept
from core.cr.prototype import close_call, inherited
from core.cr.prototype import matrix as sim_matrix
from core.cr.prototype.execute import Plan, execute, refuse
from core.cr.prototype.matrix import MAX_SCENARIOS, AltKey, sweep_plan, sweep_rows
from core.cr.prototype.pipeline import Outcome
from core.db.cr_rows import SimulationRow
from core.sandbox import Sandbox

type _Alts = dict[tuple[int, str], dict[AltKey, Outputs | None]]


def reusable(
    prior: SimulationRow | None,
    fingerprint: str,
    basis: str,
    bundle: Bundle | None = None,
) -> bool:
    """Whether ``prior`` (the CR's latest ``ok`` simulation) can be re-run without a
    model at ``fingerprint``: same basis, another fingerprint (Run again at the same
    fingerprint is a full run), a canonical run to re-run, and, given the CR's
    ``bundle``, a snapshot that hasn't moved (ADR 0015 §3, question 10): the re-run
    copies ``prior``'s baselines, so once a contract it overlaps closed after it
    started, only a full run takes the fresh snapshot."""
    return (
        prior is not None
        and prior.basis == basis
        and prior.fingerprint != fingerprint
        and not isinstance(pinned(prior), str)
        and not (bundle is not None and coverage.stale(bundle, prior))
    )


def _system(ref: SystemRef) -> SystemIn:
    """The system as it was read, from the slices the simulation stored."""
    pieces = tuple(
        Piece(
            ref=s.ref,
            path=s.path,
            start_line=s.start_line,
            lines=tuple(s.text.split("\n")),
        )
        for s in ref.sources
    )
    return SystemIn(ref, pieces)


async def _one(  # noqa: PLR0913, PLR0917 - one run's inputs, by name
    box: Sandbox,
    index: int,
    run: Run,
    frame: Frame,
    systems: dict[str, SystemIn],
    plan: Plan,
    allowed: set[str],
    cap: int,
    skip: frozenset[str],
) -> tuple[Run, _Alts, int]:
    refused = {c.system for c in run.cells if c.refused}
    found = await asyncio.gather(
        *(
            execute(
                box,
                frame,
                rl.logic,
                systems[rl.logic.system],
                plan,
                allowed,
                cap=cap,
                skip=skip,
            )
            for rl in run.logic
        )
    )
    ran = [
        refuse(r) if rl.logic.system in refused else r
        for rl, r in zip(run.logic, found, strict=True)
    ]
    alts = {
        (index, rl.logic.system): r.alts for rl, r in zip(run.logic, ran, strict=True)
    }
    updated = run.model_copy(update={"cells": [c for r in ran for c in r.cells]})
    return updated, alts, sum(r.calls for r in ran)


def reverdict(
    picks: Sequence[Pick], runs: Sequence[Run], specs: Sequence[OutputSpec]
) -> list[Pick]:
    """An ``agree`` pick whose cells differ now (a kept record split the runs) takes
    §12.7's verdict: ``close_call`` with no evaluation or a margin within
    ``CLOSE_MARGIN`` (its run stays, provisional), else ``clear`` on the higher
    substance (Run 1 on a tie). Every other pick as it was."""
    out: list[Pick] = []
    for p in picks:
        split = len(runs) == 2 and pick.differing(runs[0], runs[1], p.system, specs)
        if p.verdict != "agree" or not split:
            out.append(p)
            continue
        sub = p.substance
        if sub is None or abs(sub[0] - sub[1]) <= pick.CLOSE_MARGIN:
            out.append(p.model_copy(update={"verdict": "close_call", "by": "code"}))
        else:
            run = 0 if sub[0] >= sub[1] else 1
            update = {"verdict": "clear", "by": "evaluator", "run": run}
            out.append(p.model_copy(update=update))
    return out


def _lines(
    shown: Matrix, runs: Sequence[Run], picks: Sequence[Pick]
) -> list[SystemRef]:
    """Each system's today and after lines from its picked run."""
    by_system = {p.system: p.run for p in picks}
    out: list[SystemRef] = []
    for ref in shown.systems:
        index = by_system.get(ref.id)
        logic = next(
            (
                rl.logic
                for rl in (runs[index].logic if index is not None else [])
                if rl.logic.system == ref.id
            ),
            None,
        )
        update = (
            {"today": list(logic.today), "after": list(logic.after)} if logic else {}
        )
        out.append(ref.model_copy(update=update))
    return out


def marked(
    runs: Sequence[Run],
    picks: Sequence[Pick],
    shown: Matrix,
    specs: Sequence[OutputSpec],
) -> Matrix:
    """A two-run row's cells (§12.9) marked by its stored picks (``pick.cells``):
    each shows its system's picked run, with the other in ``dissent`` where it isn't
    the same, and each system its picked run's today and after lines. ``shown`` is
    the matrix as built, for its systems and each cell's ``waits_for``."""
    waits = {c.system: c.waits_for for c in shown.cells}
    return shown.model_copy(
        update={
            "cells": pick.cells(runs, picks, specs, waits),
            "systems": _lines(shown, runs, picks),
        }
    )


async def rerun(
    prior: SimulationRow,
    kept: Sequence[Kept],
    lite: Inputs,
    box: Sandbox,
    answered: Mapping[str, str] | None = None,
) -> Outcome:
    """``prior`` re-run on its records and ``kept``; ``lite`` is what PROTOLAB read
    less the systems (the request and decisions, for the figure check's set);
    ``answered``, each system whose close call picked a run, to that run's code
    hash."""
    p = pinned(prior)
    if not isinstance(p, Pinned):
        raise TypeError(p)  # reusable() checked it
    drop = [r.id for r in p.records.values() if r.source.startswith(SOURCE)]
    frame = with_kept(p.frame, kept, drop)
    systems = {s.id: _system(s) for s in p.matrix.systems}
    inputs = replace(lite, systems=tuple(systems.values()))
    # two runs sweep every stored case (Run 2's and kept ones can pass 50); k = 3 keeps 50
    cap = MAX_SCENARIOS if prior.picks is None else len(frame.scenarios)
    entries = coverage.stored(prior.baselines)  # its source's snapshot (ADR 0015 §3)
    skip = inherited.ids(entries)
    plan, unswept = sweep_plan(frame, cap, skip)
    allowed = allowed_figures(frame, inputs.sources())
    done = await asyncio.gather(
        *(
            _one(box, i, r, frame, systems, plan, allowed, cap, skip)
            for i, r in enumerate(p.runs)
        )
    )
    runs = [d[0] for d in done]
    alts = {k: v for d in done for k, v in d[1].items()}
    records = [r for r in p.records.values() if r.id not in drop]
    records += [k.stored() for k in kept]
    base = Outcome(
        "error",
        frame=frame,
        records=records,
        record_source=prior.record_source,
        runs=runs,
        baselines=entries,
        # the waived rounding its frame was stored with (0.7.0), kept as it was
        frame_refused="; ".join(prior.refusals) if prior.refusals else None,
    )
    calls = sum(d[2] for d in done)
    marks: list[Pick] | None = None
    if prior.picks is None:  # k = 3
        chosen = cells.canonical(runs)
        if chosen is None:
            return replace(base, error_kind="runs_failed")
        picks = pick.everywhere(systems, chosen)
    else:  # two runs: the stored picks stand, canonical stays null
        chosen = None
        stored = reverdict(pick.stored(prior), runs, frame.outputs)
        marks = close_call.with_answers(stored, runs, answered or {})
        picks = {p.system: p.run for p in marks}
    shown = sim_matrix.matrix(inputs, frame, runs, picks, calls, unswept)
    return replace(
        base,
        outcome="ok",
        matrix=shown if marks is None else marked(runs, marks, shown, frame.outputs),
        canonical=chosen,
        picks=picks,
        pick_rows=marks,
        swept=sweep_rows(frame, runs, alts, cap, skip),
        # the same runs, no model: the scores stand (a kept case has no coverage mark)
        evaluation=StoredEvaluation.model_validate(prior.evaluation)
        if prior.evaluation
        else None,
    )
