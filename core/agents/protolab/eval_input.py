"""The evaluator's input, built by code, never by a model (ADR 0012 §12.5): one
``EvalInput`` per label order, from the frame, the union's scenarios, the two passing
runs and code's gate results. Pure. In order ``o``, run ``o`` is side ``a``
(``scoring``'s convention): order 0 shows Run 1 as ``a``, order 1 Run 2.

**Left out, on purpose:** read rows and every output computed on one (a read scenario
shows its generated fallback record and no outputs; with no fallback it is left out),
aliases, vendors, timings, costs, retries and the programs' code text. ``reads`` are
names only.
"""

import ast
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field

from core.agents.protolab import pick
from core.agents.protolab.accept import LINE_DROPPED
from core.agents.protolab.accept import reads as proposed_reads
from core.agents.protolab.draft_check import DRAFT_REFUSED
from core.agents.protolab.eval_schemas import (
    SECTIONS,
    CheckIn,
    EvalDecision,
    EvalDiffer,
    EvalInput,
    EvalPiece,
    EvalScenario,
    EvalSource,
    EvalSystem,
    Reads,
    ReadSet,
    RunIn,
    RunSystemIn,
    ScenarioOutputs,
    Scope,
    Section,
    Side,
)
from core.agents.protolab.inputs import Inputs
from core.agents.protolab.schemas import (
    READ_ID,
    Cite,
    Frame,
    Logic,
    Record,
    Run,
    RunCell,
)

LOGIC_ONLY: tuple[Section, ...] = ("logic",)
"""Act 6's pair (§12.9): the logic section alone."""
DRAFT_DROPPED = "Check 6 refused its draft, so the draft was dropped"
CLAIMS_DROPPED = "A scenario's claim didn't move an output, so it was dropped"
LINES_DROPPED = "A today or after line stated a number, so it was dropped"
"""Code's fixed lines: a gate's own problems quote the run's values."""


@dataclass(frozen=True)
class Basis:
    """What one evaluation reads, in run terms (index 0 is Run 1)."""

    inputs: Inputs
    told: Frame
    """The union as the models saw it: generated and kept records, never a row."""
    ran: Frame
    """The union as run: a read scenario names its row (``row:``)."""
    runs: Sequence[Run]
    systems: Sequence[str]
    """Only systems both runs passed (§12.2 step 7)."""
    claims_dropped: Mapping[tuple[int, str], int] = field(
        default_factory=dict[tuple[int, str], int]
    )
    """Check 5 on each run against itself, by ``(run, system)``."""
    writers: Mapping[str, int] = field(default_factory=dict[str, int])
    """Each scenario's writing run; absent is Run 1 (a kept one is ``kept``)."""
    sections: tuple[Section, ...] | None = None
    """None: §12.6's four, plus ``draft`` when either run wrote one."""
    scope: Scope = "full"
    """``today``: act 6's pair, the as-is alone (no to-be output or read)."""


def gates(run: Run, system: str, dropped: int) -> list[CheckIn]:
    """A passing run's code gates on ``system``: the hard ones held (else it wouldn't
    be here); the draft (check 6) and the claims (check 5) from what it stores."""
    refused = any(f.system == system and f.kind == DRAFT_REFUSED for f in run.failures)
    lines = any(f.system == system and f.kind == LINE_DROPPED for f in run.failures)
    held = [
        CheckIn(check=c, ok=True, detail="")
        for c in ("cites", "ast", "trace", "execution")
    ]
    return [
        *held,
        # 0.6.1 drops a line that states a number on the last reply: not a clean pass
        CheckIn(check="figures", ok=not lines, detail=LINES_DROPPED if lines else ""),
        CheckIn(check="draft", ok=not refused, detail=DRAFT_DROPPED if refused else ""),
        CheckIn(
            check="claims", ok=not dropped, detail=CLAIMS_DROPPED if dropped else ""
        ),
    ]


def read_names(code: str, wanted: set[str]) -> list[str]:
    """The names in ``wanted`` that ``code`` reads, by its string constants
    (``record['amount_cents']``). Note: from the code, as ``accept.reads``; the
    sandbox's per-call reads replace it once the service records them."""
    try:
        tree = ast.parse(code)
    except SyntaxError, ValueError, RecursionError, MemoryError:
        return []
    found = {
        n.value
        for n in ast.walk(tree)
        if isinstance(n, ast.Constant) and isinstance(n.value, str)
    }
    return sorted(found & wanted)


def _reads(logic: Logic, frame: Frame, scope: Scope) -> Reads:
    fields = {f.name for f in frame.record_schema.fields}
    today = fields - {f.name for f in frame.record_schema.fields if f.proposed}
    params = {p.name for p in frame.params}
    return Reads(
        as_is=ReadSet(
            fields=read_names(logic.as_is.code, today),
            params=read_names(logic.as_is.code, params),
        ),
        to_be=None
        if scope == "today"
        else ReadSet(
            fields=read_names(logic.to_be.code, fields),
            params=read_names(logic.to_be.code, params),
            proposed=sorted(proposed_reads(logic.to_be.code, frame)),
        ),
    )


def cited(logic: Logic, scope: Scope) -> list[Cite]:
    both = [*logic.as_is.cites, *(logic.to_be.cites if scope == "full" else [])]
    return list({(c.ref, tuple(c.lines)): c for c in both}.values())


def _logic(run: Run, system: str) -> Logic:
    return next(rl.logic for rl in run.logic if rl.logic.system == system)


def _error(cell: RunCell) -> str | None:
    """A fixed word, never the sandbox's text: the code wrote it and a record can
    steer it."""
    if cell.refused:
        return "refused"
    return "failed" if cell.as_is.error or cell.to_be.error else None


def _run_system(basis: Basis, index: int, system: str, shown: set[str]) -> RunSystemIn:
    run = basis.runs[index]
    logic = _logic(run, system)
    today = basis.scope == "today"  # act 6: the to-be outputs are the contract's
    outputs = [
        ScenarioOutputs(
            scenario=c.scenario,
            as_is=None if c.refused else c.as_is.outputs,
            to_be=None if c.refused or today else c.to_be.outputs,
            error=_error(c),
        )
        for c in run.cells
        if c.system == system and c.scenario in shown
    ]
    return RunSystemIn(
        system=system,
        checks=gates(run, system, basis.claims_dropped.get((index, system), 0)),
        cites=cited(logic, basis.scope),
        reads=_reads(logic, basis.told, basis.scope),
        change=logic.change,
        today=" ".join(line.text for line in logic.today),
        after=" ".join(line.text for line in logic.after),
        outputs=outputs,
        draft=logic.draft,
    )


def _side(run: int, order: int) -> Side:
    return "a" if run == order else "b"


def _scenarios(basis: Basis, order: int) -> tuple[list[EvalScenario], set[str]]:
    """The union as the evaluator sees it, and the IDs whose outputs it may see: a read
    scenario shows its generated fallback with no outputs, or isn't shown at all."""
    records: dict[str, Record] = {str(r["id"]): r for r in basis.told.records}
    kept = {str(r.get("id")) for r in basis.inputs.kept}
    read = {s.id for s in basis.ran.scenarios if s.record_id.startswith(READ_ID)}
    out: list[EvalScenario] = []
    for s in basis.told.scenarios:
        record = records.get(s.record_id)
        if record is None or s.record_id.startswith(READ_ID):
            continue  # no fallback the models saw: nothing to show
        by = "kept" if s.record_id in kept else _side(basis.writers.get(s.id, 0), order)
        out.append(
            EvalScenario(
                id=s.id,
                kind=s.kind,
                title=s.title,
                by=by,
                record=record,
                exercises=list(s.exercises),
                sets=dict(s.sets),
            )
        )
    return out, {s.id for s in out} - read


def _sections(basis: Basis, system: str) -> list[Section]:
    if basis.sections is not None:
        return list(basis.sections)
    drafted = any(_logic(r, system).draft is not None for r in basis.runs)
    return [s for s in SECTIONS if s != "draft" or drafted]


def build(basis: Basis, order: int) -> EvalInput:
    """The evaluator's input for one label order (0: Run 1 as ``a``; 1: Run 2)."""
    scenarios, shown = _scenarios(basis, order)
    one, two = basis.runs
    refs = {s.ref.id: s for s in basis.inputs.systems}
    return EvalInput(
        scope=basis.scope,
        request=basis.inputs.request,
        card=basis.inputs.card,
        decisions=[
            EvalDecision(label=d.label, key=d.key, question=d.question, value=d.value)
            for d in basis.inputs.decisions
        ],
        params=list(basis.told.params),
        record_schema=basis.told.record_schema,
        outputs=list(basis.told.outputs),
        sources=[
            EvalSource(
                system=system,
                kind=refs[system].ref.kind,
                label=refs[system].ref.label,
                pieces=[
                    EvalPiece(ref=p.ref, text=p.text()) for p in refs[system].pieces
                ],
            )
            for system in basis.systems
            if system in refs
        ],
        scenarios=scenarios,
        systems=[
            EvalSystem(
                system=system,
                label=refs[system].ref.label if system in refs else system,
                sections=_sections(basis, system),
            )
            for system in basis.systems
        ],
        differ=[
            EvalDiffer(scenario=scenario, system=system, outputs=found)
            for system in basis.systems
            for scenario, found in pick.differing(
                one, two, system, basis.told.outputs
            ).items()
            if scenario in shown
        ],
        runs=[
            RunIn(
                label=_side(run, order),
                systems=[_run_system(basis, run, s, shown) for s in basis.systems],
            )
            for run in (order, 1 - order)
        ],
    )
