"""The simulate job's pure half (ADR 0012 §3 check 5, §3b, §4): which scenario claims
hold once every run's alternatives ran, and the cell matrix with each system's sources,
plain-language lines and structure verdict. No sandbox, no model, no database."""

from collections.abc import Collection, Iterator, Mapping, Sequence
from typing import TypedDict

from core.agents.protolab import cells, pick
from core.agents.protolab.accept import reads
from core.agents.protolab.checks import same
from core.agents.protolab.inputs import Inputs
from core.agents.protolab.schemas import (
    Assumed,
    Frame,
    FromQuestion,
    Matrix,
    Outputs,
    Param,
    Run,
    Scalar,
    Scenario,
    SourceSlice,
    SystemRef,
)
from core.agents.protolab.structure import ProposedColumn
from core.db.cr_rows import RunResult

MAX_OPTIONS = 6
MAX_SCENARIOS = 50
MAX_SWEEP_CALLS = 900
"""The sweep's caps (§8.7): options a param, scenarios (40 generated plus 10 kept; two
runs add Run 2's accepted cases to it, §12.4), and alternative calls a program runs in
all (6 options x 50 scenarios x k = 3)."""


class SweepRow(TypedDict):
    """One sandbox call of the option sweep, for the CR loop's pricing (§8.7)."""

    question: str
    option: str
    run: int
    scenario: str
    system: str
    outputs: Outputs | None
    """None for a failed call."""


type AltKey = tuple[str, str, int]
"""``(scenario, param, alternative index)``."""
type Alts = Mapping[tuple[int, str], Mapping[AltKey, Outputs | None]]
"""Each ``(run, system)``'s to-be outputs under each alternative."""


type Only = Mapping[str, Sequence[int]]
"""Each system's runs check 5 reads (two runs: the picked one, §12.9); every run of
every system when None."""


def _pairs(
    scenario: str,
    claim: str,
    frame: Frame,
    runs: Sequence[Run],
    alts: Alts,
    only: Only | None,
) -> Iterator[tuple[list[Outputs], list[Outputs]]]:
    """Each alternative of ``claim`` on each system: the runs' to-be outputs as framed
    and under it, for the runs that ran both calls."""
    for param, values in cells.alternatives(frame, claim):
        for index in range(len(values)):
            for system in {c.system for r in runs for c in r.cells}:
                base: list[Outputs] = []
                moved: list[Outputs] = []
                for i, run in enumerate(runs):
                    if only is not None and i not in only.get(system, ()):
                        continue
                    cell = next(
                        (
                            c
                            for c in run.cells
                            if c.scenario == scenario and c.system == system
                        ),
                        None,
                    )
                    alt = alts.get((i, system), {}).get((scenario, param, index))
                    if cell is None or cell.refused or not alt:
                        continue
                    if cell.to_be.outputs is not None:
                        base.append(cell.to_be.outputs)
                        moved.append(alt)
                yield base, moved


def _holds(
    scenario: str,
    claim: str,
    frame: Frame,
    runs: Sequence[Run],
    alts: Alts,
    only: Only | None,
) -> bool:
    return any(
        cells.changes(b, m) for b, m in _pairs(scenario, claim, frame, runs, alts, only)
    )


class DroppedClaim(TypedDict):
    """A claim check 5 dropped, and why, for the eval's failures file: IDs and counts
    only, never an output."""

    scenario: str
    claim: str
    why: str


def dropped_claims(
    frame: Frame,
    kept: Sequence[Scenario],
    runs: Sequence[Run],
    alts: Alts,
    only: Only | None = None,
) -> list[DroppedClaim]:
    """The claims of ``frame``'s scenarios that ``verified`` didn't keep, with code's
    reason: no run ran an alternative, or the best alternative moved an output in
    fewer than most of the runs that ran it."""
    held = {s.id: set(s.exercises) for s in kept}
    out: list[DroppedClaim] = []
    for s in frame.scenarios:
        for claim in s.exercises:
            if claim in held.get(s.id, set()):
                continue
            tallies = [
                (cells.moved(b, m), len(b))
                for b, m in _pairs(s.id, claim, frame, runs, alts, only)
                if b
            ]
            if not tallies:
                why = "no run ran an alternative of it"
            else:
                moved, ran = max(tallies)
                why = f"its best alternative moved an output in {moved} of {ran} runs"
            out.append(DroppedClaim(scenario=s.id, claim=claim, why=why))
    return out


def shows_change(
    scenario: str, frame: Frame, runs: Sequence[Run], only: Only | None = None
) -> bool:
    """Whether a run that ran ``scenario`` gave it different figures today and after,
    on one system's own cell (``pick.outputs_differ`` on the frame's outputs); with
    ``only``, just the runs it names per system (the picked ones), as ``_pairs``."""
    return any(
        not c.refused
        and c.as_is.outputs is not None
        and c.to_be.outputs is not None
        and pick.outputs_differ(c.as_is.outputs, c.to_be.outputs, frame.outputs)
        for i, r in enumerate(runs)
        for c in r.cells
        if c.scenario == scenario and (only is None or i in only.get(c.system, ()))
    )


def verified(
    frame: Frame, runs: Sequence[Run], alts: Alts, only: Only | None = None
) -> tuple[list[Scenario], int]:
    """Check 5: each scenario keeps the claims whose alternatives move an output beyond
    the runs' noise (``only``'s runs per system; each run against itself). One whose
    every claim failed is dropped, unless it shows the change (``shows_change``,
    0.6.1, CR-1062's SIM-0036): it stays with its claims emptied, since check 5 drops
    claims, never what a person needs to see change. Returns the scenarios kept and how
    many claims were dropped. Kept records (§4) are never dropped."""
    kept: list[Scenario] = []
    dropped = 0
    for s in frame.scenarios:
        holding = [c for c in s.exercises if _holds(s.id, c, frame, runs, alts, only)]
        dropped += len(s.exercises) - len(holding)
        if s.exercises and not holding and not shows_change(s.id, frame, runs, only):
            continue
        kept.append(s.model_copy(update={"exercises": holding}))
    return kept, dropped


def with_scenarios(frame: Frame, scenarios: list[Scenario]) -> Frame:
    """The frame with check 5's scenarios; a dropped scenario's filters go with it."""
    ids = {s.id for s in scenarios}
    query = frame.record_query
    if query is not None:
        kept_filters = {k: v for k, v in query.filters.items() if k in ids}
        query = query.model_copy(update={"filters": kept_filters})
    return frame.model_copy(update={"scenarios": scenarios, "record_query": query})


def _kinds(frame: Frame) -> dict[str, str]:
    fields = frame.proposed.fields() if frame.proposed else {}
    return {
        k: "column" if isinstance(v, ProposedColumn) else "line item"
        for k, v in fields.items()
    }


def _system(
    ref: SystemRef, inputs: Inputs, frame: Frame, runs: Sequence[Run], chosen: int
) -> SystemRef:
    pieces = next((s.pieces for s in inputs.systems if s.ref.id == ref.id), ())
    by_run = [
        next((rl.logic for rl in r.logic if rl.logic.system == ref.id), None)
        for r in runs
    ]
    mine = by_run[chosen]
    status, reason = cells.structure(
        [reads(lg.to_be.code, frame) for lg in by_run if lg is not None], _kinds(frame)
    )
    return ref.model_copy(
        update={
            "sources": [
                SourceSlice(
                    ref=p.ref,
                    path=p.path,
                    start_line=p.start_line,
                    text="\n".join(p.lines),
                )
                for p in pieces
            ],
            "today": list(mine.today) if mine else [],
            "after": list(mine.after) if mine else [],
            "structure": status,
            "structure_reason": reason,
        }
    )


def matrix(  # noqa: PLR0913 - the matrix's inputs, by name
    inputs: Inputs,
    frame: Frame,
    runs: Sequence[Run],
    chosen: Mapping[str, int],
    sandbox_calls: int,
    unswept: list[str],
    *,
    picks: Sequence[pick.Pick] | None = None,
) -> Matrix:
    """The ``cells`` column: every system as read, and every cell's agreement.
    ``chosen`` is each system's run (``pick.picked``); ``picks``, two runs' (§12.9):
    their cells read agree, differ, close call or single, never votes."""
    waits = {
        rl.logic.system: sorted(reads(rl.logic.to_be.code, frame))
        for system, run in chosen.items()
        for rl in runs[run].logic
        if rl.logic.system == system
    }
    return Matrix(
        systems=[
            _system(s.ref, inputs, frame, runs, chosen.get(s.ref.id, 0))
            for s in inputs.systems
        ],
        cells=cells.cells(runs, chosen, waits)
        if picks is None
        else pick.cells(runs, picks, frame.outputs, waits),
        sandbox_calls=sandbox_calls,
        unswept=unswept,
    )


def guess_key(param: str) -> str:
    """The guess check's question key for an assumed param (§5): stable, so it's asked
    once; the sweep's rows carry it until the question has a label."""
    return f"rules.{param}"


def choices(frame: Frame, param: Param) -> dict[str, Scalar]:
    """An assumed param's options by ID: ``"0"`` is the value the frame simulates,
    then its other values as the sweep runs them, ``MAX_OPTIONS`` in all."""
    others = dict(cells.alternatives(frame, param.name)).get(param.name, [])
    values = [param.value, *others[: MAX_OPTIONS - 1]]
    return {str(i): v for i, v in enumerate(values)}


def swept(frame: Frame, cap: int, skip: Collection[str] = ()) -> list[Scenario]:
    """The scenarios a to-be runs alternatives on: the first ``cap``, ``skip`` (the
    inherited cases, ADR 0015 §4) aside: no sweep, check 5, guess or price reads
    them."""
    return [s for s in frame.scenarios if s.id not in skip][:cap]


def sweep_plan(
    frame: Frame, cap: int = MAX_SCENARIOS, skip: Collection[str] = ()
) -> tuple[list[tuple[str, list[Scalar]]], list[str]]:
    """The params whose other values each to-be runs under, at most ``MAX_OPTIONS``
    each, until ``MAX_SWEEP_CALLS`` calls: claimed params first (check 5 needs them),
    then open questions' (pricing) and assumed ones (the guess check, §5), then the
    rest; ``skip``'s scenarios are never swept. Returns the plan and the params left
    out."""
    claimed = {c for s in frame.scenarios for c in s.exercises}
    order = sorted(
        frame.params,
        key=lambda p: (
            not (
                {p.name}
                | {getattr(p.source, "question", None)}
                | {getattr(p.source, "decision", None)}
            )
            & claimed,
            not isinstance(p.source, FromQuestion | Assumed),
        ),
    )
    scenarios = len(swept(frame, cap, skip))
    plan: list[tuple[str, list[Scalar]]] = []
    unswept: list[str] = []
    left = MAX_SWEEP_CALLS
    for p in order:
        found = cells.alternatives(frame, p.name)[:1]
        # an assumed param's options include its own value (``choices``)
        cap = MAX_OPTIONS - 1 if isinstance(p.source, Assumed) else MAX_OPTIONS
        values = found[0][1][:cap] if found else []
        if not values:
            continue
        if scenarios * len(values) > left:
            unswept.append(p.name)
            continue
        left -= scenarios * len(values)
        plan.append((p.name, values))
    return plan, unswept


def summed(results: Sequence[RunResult]) -> RunResult:
    outcomes = {r.outcome for r in results}
    outcome = next((o for o in ("schema_invalid", "error") if o in outcomes), "ok")
    return RunResult(
        outcome=outcome,
        error_kind=next((r.error_kind for r in results if r.error_kind), None),
        prompt_hash=results[0].prompt_hash if results else None,
        trace_id=results[0].trace_id if results else None,
        tokens_in=sum(r.tokens_in for r in results),
        tokens_out=sum(r.tokens_out for r in results),
        cost_microusd=sum(r.cost_microusd for r in results),
        ended_at=max((r.ended_at for r in results if r.ended_at), default=None),
        purpose=results[0].purpose if results else None,
        tries=max((r.tries for r in results), default=1),
        refusals=sum(r.refusals for r in results),
        refused=[p for r in results for p in r.refused or []] or None,
    )


def _options(frame: Frame, param: Param) -> tuple[str, dict[str, Scalar]] | None:
    if isinstance(param.source, FromQuestion):
        return param.source.question, dict(param.source.by_option)
    if isinstance(param.source, Assumed):
        return guess_key(param.name), choices(frame, param)
    return None


def sweep_rows(
    frame: Frame,
    runs: Sequence[Run],
    alts: Alts,
    cap: int = MAX_SCENARIOS,
    skip: Collection[str] = (),
) -> list[SweepRow]:
    """One row per sandbox call for each option of an open question's param (§8.7)
    and of an assumed param (§5, keyed ``guess_key``): ``{question, option, run,
    scenario, system, outputs}``, outputs None for a failed call. Pure; the option the
    frame simulates reads the run's own to-be. ``skip``'s cells give none."""
    rows: list[SweepRow] = []
    tried = dict(sweep_plan(frame, cap, skip)[0])
    for p in frame.params:
        found = _options(frame, p)
        if found is None:
            continue
        question, by_option = found
        for option, value in list(by_option.items())[:MAX_OPTIONS]:
            for i, run in enumerate(runs):
                for c in run.cells:
                    if c.scenario in skip:
                        continue
                    others = tried.get(p.name, [])
                    index = next(
                        (n for n, v in enumerate(others) if same(v, value)), None
                    )
                    if same(value, p.value):
                        got = c.to_be.outputs
                    elif index is not None:
                        got = alts.get((i, c.system), {}).get(
                            (c.scenario, p.name, index)
                        )
                    else:
                        continue
                    got = None if c.refused else got
                    rows.append(
                        {
                            "question": question,
                            "option": option,
                            "run": i,
                            "scenario": c.scenario,
                            "system": c.system,
                            "outputs": got,
                        }
                    )
    return rows
