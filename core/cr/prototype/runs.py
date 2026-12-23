"""One run's logic, derived and executed (ADR 0012 §3, §4, §12.2): shared by k = 3
(``pipeline.py``), two runs (``two_runs.py``) and act 6's re-derivation. Each system's
Logic call starts at once; its programs wait for ``Ready``, the frame as run, so with
two runs Run 2's cases join the records while the Logic calls are out.

A system's logic that still fails check 4 or 8 after its one retry is **refused**: its
cells show as failures but never vote, prove a claim or set a pick, and keep no trace.
What goes back to a model for that retry never quotes the sandbox: an error becomes its
class name and a fixed reason. Only this package imports ``core.sandbox`` (§8.3).
"""

import asyncio
from collections.abc import Awaitable
from dataclasses import dataclass, field
from datetime import UTC, datetime

from core import llm
from core.agents.protolab.accept import LINE_DROPPED, PROSE_CLIPPED, WAIVED
from core.agents.protolab.case_schemas import StoredCases
from core.agents.protolab.draft_check import DRAFT_REFUSED
from core.agents.protolab.eval_schemas import StoredEvaluation
from core.agents.protolab.figures import allowed_figures
from core.agents.protolab.inputs import Inputs, SystemIn
from core.agents.protolab.pick import Pick
from core.agents.protolab.schemas import (
    Failure,
    Frame,
    Logic,
    Matrix,
    Outputs,
    Run,
    RunLogic,
    StoredRecord,
    code_hash,
)
from core.agents.runtime.run import AgentSpec
from core.cr.coverage import Baseline
from core.cr.prototype import derive
from core.cr.prototype.execute import Plan, Ran, execute, refuse
from core.cr.prototype.matrix import (
    MAX_SCENARIOS,
    AltKey,
    DroppedClaim,
    SweepRow,
    summed,
)
from core.cr.records import Gathered
from core.db.cr_rows import RunResult
from core.sandbox import Sandbox
from core.sandbox import check as lint

SANDBOX_REFUSED = (
    "check 3: the programs failed in the sandbox, so the reply was asked again"
)
"""What a run's row keeps of check 3's refusal: never the sandbox's own words."""


@dataclass(frozen=True)
class Outcome:
    """What a simulation ends with, for ``store.py`` to keep."""

    outcome: str
    """``ok``, ``no_logic``, ``schema_invalid`` or ``error``."""
    error_kind: str | None = None
    frame: Frame | None = None
    records: list[StoredRecord] = field(default_factory=list[StoredRecord])
    record_source: str = "generated"
    runs: list[Run] = field(default_factory=list[Run])
    matrix: Matrix | None = None
    canonical: int | None = None
    picks: dict[str, int] = field(default_factory=dict[str, int])
    """Each system's run index: k = 3's canonical for every system
    (``pick.everywhere``), or two runs' picks."""
    pick_rows: list[Pick] | None = None
    """The ``picks`` column (§12.7): two runs' picks, with each close call's state;
    None on k = 3, whose column stays null. ``picks`` stays the 0-based index map
    that the store, the guess check and pricing read."""
    cases: StoredCases | None = None
    """Two runs' ``simulation.cases`` (§12.4); None on k = 3."""
    evaluation: StoredEvaluation | None = None
    """Two runs' ``simulation.evaluation`` (§12.6); None on k = 3, and when no system
    had two passing runs (no call)."""
    ledger: list[tuple[str, datetime, RunResult]] = field(
        default_factory=list[tuple[str, datetime, RunResult]]
    )
    """``(alias, started, result)``: the frame's calls, then each run's calls summed,
    then (two runs) the cases call and the evaluator's two orders."""
    frames: int = 1
    """The frame calls at the head of ``ledger``: 2 after §12.4's swap."""
    dropped: int = 0
    """Scenario claims check 5 dropped (two runs: on the picked runs)."""
    dropped_claims: list[DroppedClaim] = field(default_factory=list[DroppedClaim])
    """Which claims, and why (``matrix.dropped_claims``), for the eval's failures
    file."""
    dropped_other: int = 0
    """Two runs: the claims check 5 would drop on the runs not picked, recorded."""
    swept: list[SweepRow] = field(default_factory=list[SweepRow])
    derivations: int = 0
    """The frame, each run's logic per system and the cases: what was asked of a
    model."""
    first_refused: int = 0
    """Of those, the ones whose first reply or first programs were refused."""
    frame_refused: str | None = None
    """Why the frame's last reply was refused, when it was: for the eval's report. On
    an accepted frame, the rounding problems its last reply was let through with
    (0.7.0): the ``refusals`` admins see."""
    baselines: list[Baseline] = field(default_factory=list[Baseline])
    """The ``simulation.baselines`` snapshot it ran with, its inherited cases in
    (ADR 0015 §3, §4)."""


@dataclass(frozen=True)
class Framed:
    """An accepted frame, its records gathered, and what its calls cost."""

    told: Frame
    """As the models see it: generated and kept records, never a read row."""
    gathered: Gathered
    base: Outcome
    """The ledger, the derivations and refusals so far, the records."""
    swapped: bool
    """Run 2's alias wrote the frame (§12.4's swap)."""
    baselines: list[Baseline] = field(default_factory=list[Baseline])
    """The snapshot, with the inherited cases joined to the frame as run."""
    cleaned: tuple[str, ...] = ()
    """What the frame's last reply had cleaned (0.6.3): each run's waived failures."""


@dataclass(frozen=True)
class Frames:
    """The frame the models saw (its generated records) and the frame as run (read
    rows in): rows never reach a model (§3a)."""

    told: Frame
    ran: Frame


@dataclass(frozen=True)
class Ready:
    """What the programs run on: the frames (with two runs, Run 2's cases in) and the
    sweep's plan over them."""

    frames: Frames
    plan: Plan
    cap: int = MAX_SCENARIOS
    """The sweep's scenarios a program runs alternatives on (``matrix.sweep_plan``)."""
    skip: frozenset[str] = frozenset()
    """The inherited cases (ADR 0015 §4): run, never swept."""


def ready_now(
    frames: Frames, plan: Plan, skip: frozenset[str] = frozenset()
) -> asyncio.Future[Ready]:
    """k = 3's and act 6's: the frame is ready when the runs start."""
    done: asyncio.Future[Ready] = asyncio.get_running_loop().create_future()
    done.set_result(Ready(frames, plan, skip=skip))
    return done


@dataclass(frozen=True)
class SystemOut:
    logic: Logic | None
    ran: Ran
    failures: list[Failure]
    results: list[RunResult]
    first_refused: bool


async def system_logic(  # noqa: PLR0913 - one derivation's inputs, by name
    spec: AgentSpec[Logic],
    inputs: Inputs,
    told: Frame,
    system: SystemIn,
    box: Sandbox,
    *,
    ready: Awaitable[Ready],
    trace: str,
    today_only: bool = False,
) -> SystemOut:
    """One run's logic for one system on ``told`` (the accepted frame), executed on
    ``ready``'s frame; one retry with what failed. ``today_only``: act 6's as-is half
    alone (``derive.as_is_only``)."""
    called = await derive.logic(
        spec, inputs, told, system, lint, trace=trace, today_only=today_only
    )
    results = [called.result]
    if called.output is None:
        kind = (
            "provider_error" if called.result.outcome == "error" else "schema_invalid"
        )
        failure = Failure(
            kind=kind,
            detail=called.problems or called.result.error_kind or kind,
            system=system.ref.id,
        )
        return SystemOut(
            None, Ran([], {}, [], 0), [failure], results, called.attempts > 1
        )
    got = await ready
    frame, plan = got.frames.ran, got.plan
    allowed = allowed_figures(frame, inputs.sources())
    logic = called.output
    ran = await execute(
        box, frame, logic, system, plan, allowed, cap=got.cap, skip=got.skip
    )
    first_refused = called.attempts > 1 or bool(ran.problems)
    dropped, lines, clipped = (
        called.draft_refused,
        called.lines_dropped,
        called.clipped,
    )
    if ran.problems:
        # check 3 refused the reply's programs and asks again: a refusal on its row.
        # Its words name no sandbox detail, which can quote a record's values.
        llm.refused(SANDBOX_REFUSED)
        first = results[0]
        results[0] = RunResult.model_validate(  # validated: the row's cap holds
            first.model_dump()
            | {
                "refusals": first.refusals + 1,
                "refused": [*(first.refused or []), SANDBOX_REFUSED],
            }
        )
        again = await derive.logic(
            spec,
            inputs,
            got.frames.told,
            system,
            lint,
            trace=trace,
            ran=derive.joined(ran.problems),
            today_only=today_only,
        )
        results.append(again.result)
        if again.output is not None:
            calls = ran.calls
            dropped, lines, clipped = (
                again.draft_refused,
                again.lines_dropped,
                again.clipped,
            )
            logic = again.output
            ran = await execute(
                box, frame, logic, system, plan, allowed, cap=got.cap, skip=got.skip
            )
            ran.calls += calls
    if ran.problems:
        ran = refuse(ran)
    failures = [
        Failure(kind="execution", detail=p, system=system.ref.id)
        for p in ran.problems[: derive.MAX_PROBLEMS]
    ]
    if dropped is not None:  # only the draft goes: the logic and its cells stand
        failures.append(
            Failure(kind=DRAFT_REFUSED, detail=dropped, system=system.ref.id)
        )
    if lines is not None:  # only the lines go, recorded (0.6.1)
        failures.append(Failure(kind=LINE_DROPPED, detail=lines, system=system.ref.id))
    if clipped:  # by field name, never the text (0.6.1)
        detail = f"clipped to its cap at a word: {', '.join(sorted(set(clipped)))}"
        failures.append(
            Failure(kind=PROSE_CLIPPED, detail=detail, system=system.ref.id)
        )
    return SystemOut(logic, ran, failures, results, first_refused)


@dataclass(frozen=True)
class RunOut:
    run: Run
    alts: dict[tuple[int, str], dict[AltKey, Outputs | None]]
    result: RunResult
    started: datetime
    calls: int
    first_refused: int
    first: dict[str, bool]
    """Each system's first reply or first programs refused (code's choice, §12.7)."""


def _hash(logic: Logic) -> dict[str, str]:
    return {"as_is": logic.as_is.code, "to_be": logic.to_be.code}


async def run_logic(  # noqa: PLR0913 - one run's inputs, by name
    index: int,
    spec: AgentSpec[Logic],
    inputs: Inputs,
    told: Frame,
    box: Sandbox,
    *,
    ready: Awaitable[Ready],
    trace: str,
    today_only: bool = False,
) -> RunOut:
    """Run ``index`` on ``spec``: every system's logic in parallel."""
    started = datetime.now(UTC)
    outs = await asyncio.gather(
        *(
            system_logic(
                spec,
                inputs,
                told,
                s,
                box,
                ready=ready,
                trace=trace,
                today_only=today_only,
            )
            for s in inputs.systems
        )
    )
    logic = [
        RunLogic(logic=o.logic, code_hash=code_hash(_hash(o.logic)))
        for o in outs
        if o.logic is not None
    ]
    run = Run(
        model=spec.model,
        ok=all(
            o.logic is not None and all(f.kind in WAIVED for f in o.failures)
            for o in outs
        ),
        code_hash=code_hash({rl.logic.system: _hash(rl.logic) for rl in logic}),
        logic=logic,
        cells=[c for o in outs for c in o.ran.cells],
        failures=[f for o in outs for f in o.failures],
    )
    alts = {
        (index, s.ref.id): o.ran.alts for s, o in zip(inputs.systems, outs, strict=True)
    }
    calls = sum(o.ran.calls for o in outs)
    result = summed([r for o in outs for r in o.results]).model_copy(
        update={"run": index + 1}
    )
    first = {
        s.ref.id: o.first_refused for s, o in zip(inputs.systems, outs, strict=True)
    }
    return RunOut(run, alts, result, started, calls, sum(first.values()), first)
