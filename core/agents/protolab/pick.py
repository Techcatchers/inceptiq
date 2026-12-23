"""The pick, by code (ADR 0012 §12.7): which of the two runs each system's figures, logic
and explanation come from. Pure: run cells and the evaluator's means come in, nothing
is called.

- **Differs materially:** integer money (``<ISO> cents``) differs when
  ``|a - b| > max(1 cent, 0.5% of the larger)``, a ``decimal`` when it is more than 0.5%
  of the larger; any other integer (a day, a count, a flag) and any other output differ
  on any difference. A cent of rounding is not a question; a day off a boundary is.
- **Substance** = ``logic + params + edge_cases`` (0 to 12); explanation and draft never
  decide a figure.
- **The verdicts:** ``single`` (one run passed the gates), ``agree`` (no cell differs),
  ``clear`` (cells differ, the substance margin above ``CLOSE_MARGIN``) and
  ``close_call`` (the margin within it, or no evaluation). The evaluator never decides
  a close call alone.

``picked(row)`` is the one reader of a stored simulation's picks: ``canonical`` for every
system on rows written before migration 0018.
"""

import re
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from decimal import Decimal
from typing import Annotated, Literal, Self

from pydantic import Field, TypeAdapter, model_validator

from core.agents.protolab.cells import CLOSE_CALL, by_cell, key, number
from core.agents.protolab.checks import same
from core.agents.protolab.schemas import (
    Agreement,
    Cell,
    Dissent,
    Logic,
    Matrix,
    Outputs,
    OutputSpec,
    Run,
    RunCell,
    Scalar,
    Traces,
)
from core.agents.protolab.structure import Out
from core.db.cr_rows import SimulationRow

MATERIAL_REL = Decimal("0.005")
MATERIAL_ABS = 1
"""Code constants, tuned by the eval (§12.10). The one-unit floor is money's minor unit
(a cent) alone."""
MONEY_UNIT = re.compile(r"^[A-Z]{3} cents$")
"""An integer money output's unit, ``<ISO> cents``."""
CLOSE_MARGIN = 2
"""A substance margin at or below it, on a material difference, is a close call."""
LOGIC_CLOSE_MARGIN = 1.0
"""Act 6's (§12.9): one rubric level on the 0 to 4 logic mean alone; at or below it the
cells the runs split on read ``not_run``. Tuned by the step-4 Evaluation eval."""
SUBSTANCE = ("logic", "params", "edge_cases")
type Verdict = Literal["single", "agree", "clear", "close_call"]
type By = Literal["evaluator", "code", "answer", "single"]
"""Who chose: the evaluator's scores, code's choice, a person's answer to the close
call (step 5), or the only run that passed. An answered close call keeps its verdict
and reads ``by="answer"``."""


class Pick(Out):
    """One entry of ``simulation.picks``: the run a system's figures follow."""

    system: str
    run: Annotated[int, Field(ge=0)]
    """The 0-based index in ``runs`` (the API sends it 1-based). On a close call
    nobody answered, the provisional run (the higher substance, Run 1 on a tie; code's
    choice with no evaluation): the flow and the code follow it."""
    verdict: Verdict
    by: By
    substance: list[float] | None = None
    """Per run index: logic + params + edge cases, each section the mean of the orders
    that came back (0 to 12); null with no evaluation."""
    total: list[float] | None = None
    """Substance plus explanation and draft, when scored."""
    question_id: str | None = None
    """The close call's question (step 5)."""
    left_out: bool = False
    """A close call still unresolved after the CR's one PROTOLAB round (§12.8): its
    differing cases are left out of the contract, and nobody is asked again."""
    read_again: bool = False
    """Left out although a person answered it: a full re-run's two runs didn't
    reproduce the reading they chose (step 5), so it isn't "nobody decided"."""

    @model_validator(mode="after")
    def _left_out_is_an_open_close_call(self) -> Self:
        if self.left_out and (self.verdict != "close_call" or self.by == "answer"):
            msg = "only a close call nobody answered is left out"
            raise ValueError(msg)
        if self.read_again and not self.left_out:
            msg = "a reading read again is left out"
            raise ValueError(msg)
        return self


PICKS = TypeAdapter(list[Pick])


@dataclass(frozen=True)
class Candidate:
    """One run on one system, as the code gates left it."""

    run: int
    passed: bool
    """Every hard gate passed, after its retry (§12.2 step 5)."""
    checks_passed: int = 0
    """Code checks passed (claims held, no draft refused)."""
    first_refused: int = 0
    """First-attempt refusals."""


def differs(a: Scalar, b: Scalar, spec: OutputSpec) -> bool:
    """Whether two figures of one output differ materially."""
    if spec.type in {"int", "decimal"}:
        x, y = number(a), number(b)
        if x is not None and y is not None:
            money = spec.type == "int" and MONEY_UNIT.match(spec.unit or "")
            if spec.type == "int" and not money:
                return x != y  # a day, a count, a flag: every step is material
            unit = Decimal(MATERIAL_ABS if money else 0)
            return abs(x - y) > max(unit, MATERIAL_REL * max(abs(x), abs(y)))
    return not same(a, b)


def outputs_differ(
    a: Outputs | None, b: Outputs | None, specs: Sequence[OutputSpec]
) -> list[str]:
    """The declared outputs ``a`` and ``b`` differ on materially; all of them when only
    one side has outputs. None when neither has: two failed calls state no figure to
    disagree on, and the gates already count the failure."""
    if a is None or b is None:
        return [] if a is None and b is None else [s.name for s in specs]
    return [s.name for s in specs if differs(a.get(s.name), b.get(s.name), s)]


def cell_differs(x: RunCell, y: RunCell, specs: Sequence[OutputSpec]) -> list[str]:
    """The outputs two runs' cells differ on, as-is or to-be, in declared order."""
    found = {
        *outputs_differ(x.as_is.outputs, y.as_is.outputs, specs),
        *outputs_differ(x.to_be.outputs, y.to_be.outputs, specs),
    }
    return [s.name for s in specs if s.name in found]


def _system_cells(run: Run, system: str) -> dict[str, RunCell]:
    return {c.scenario: c for c in run.cells if c.system == system}


def differing(
    one: Run, two: Run, system: str, specs: Sequence[OutputSpec]
) -> dict[str, list[str]]:
    """Each scenario both runs ran on ``system`` whose figures differ materially, with
    the outputs that do (``EvalInput.differ``)."""
    mine, theirs = _system_cells(one, system), _system_cells(two, system)
    return {
        s: found
        for s, c in mine.items()
        if s in theirs and (found := cell_differs(c, theirs[s], specs))
    }


def same_to_be(one: Run, two: Run, system: str) -> bool:
    """Both runs' to-be outputs equal on every case of ``system`` (no tolerance): only
    then may a system's draft come from the run not picked (§12.7)."""
    mine, theirs = _system_cells(one, system), _system_cells(two, system)
    if mine.keys() != theirs.keys():
        return False
    for s, c in mine.items():
        a, b = c.to_be.outputs, theirs[s].to_be.outputs
        if a is None or b is None or a.keys() != b.keys():
            return False
        if not all(same(v, b[k]) for k, v in a.items()):
            return False
    return True


def substance(means: Mapping[str, float]) -> float:
    return sum(means[s] for s in SUBSTANCE)


def code_choice(passing: Sequence[Candidate]) -> int:
    """More code checks passed, then fewer first-attempt refusals, then Run 1."""
    return min(passing, key=lambda c: (-c.checks_passed, c.first_refused, c.run)).run


def choose(
    system: str,
    candidates: Sequence[Candidate],
    *,
    differ: bool,
    scores: Sequence[Mapping[str, float]] | None,
) -> Pick | None:
    """One system's pick. ``differ``: some cell differs materially between the two
    runs; ``scores``: each run's section means (index = run), None when the evaluator
    failed. None when no run passed the gates."""
    passing = [c for c in candidates if c.passed]
    if not passing:
        return None
    if len(passing) == 1:
        return Pick(system=system, run=passing[0].run, verdict="single", by="single")
    mine = code_choice(passing)
    if scores is None:
        verdict: Verdict = "close_call" if differ else "agree"
        return Pick(system=system, run=mine, verdict=verdict, by="code")
    sub = [substance(s) for s in scores]
    tot = [sum(s.values()) for s in scores]
    if not differ:
        by: By = "code" if tot[0] == tot[1] else "evaluator"
        run = mine if by == "code" else (0 if tot[0] > tot[1] else 1)
        verdict = "agree"
    else:
        by, run = "evaluator", 0 if sub[0] >= sub[1] else 1  # Run 1 on a tie (§12.8)
        verdict = "clear" if abs(sub[0] - sub[1]) > CLOSE_MARGIN else "close_call"
    return Pick(
        system=system, run=run, verdict=verdict, by=by, substance=sub, total=tot
    )


def draft_run(pick: Pick, *, to_be_equal: bool, drafts: Sequence[float] | None) -> int:
    """The run a system's draft comes from: the picked run's, or the other run's only
    when every case's to-be is equal (``same_to_be``) and its draft scored higher."""
    if pick.verdict == "single" or not to_be_equal or drafts is None:
        return pick.run
    other = 1 - pick.run
    return other if drafts[other] > drafts[pick.run] else pick.run


def in_combined(
    scenario: str, of: str | None, runs: Sequence[Run], specs: Sequence[OutputSpec]
) -> bool:
    """A coverage duplicate leaves Combined only when every run gives it outputs no
    different from its ``of`` scenario's on every system (§12.6): code never hides a
    scenario the runs split on."""
    if of is None:
        return True
    for run in runs:
        for system in {c.system for c in run.cells}:
            cells = _system_cells(run, system)
            mine, twin = cells.get(scenario), cells.get(of)
            if mine is None or twin is None or cell_differs(mine, twin, specs):
                return True
    return False


def picked_logic(runs: Sequence[Run], picks: Mapping[str, int]) -> dict[str, Logic]:
    """Each system's logic from its picked run; absent where that run has none."""
    return {
        rl.logic.system: rl.logic
        for system, run in picks.items()
        for rl in runs[run].logic
        if rl.logic.system == system
    }


def _mark(
    p: Pick | None, mine: RunCell | None, other: RunCell | None, *, found: bool
) -> Agreement:
    """A two-run cell's mark (§12.9): ``single`` unless both runs passed and ran it;
    then ``agree``, or on a material difference ``close_call`` while nobody answered
    the system's close call, else ``differ``."""
    if p is None or p.verdict == "single" or mine is None or other is None:
        return "single"
    if not found:
        return "agree"
    return CLOSE_CALL if p.verdict == CLOSE_CALL and p.by != "answer" else "differ"


def cells(
    runs: Sequence[Run],
    picks: Sequence[Pick],
    specs: Sequence[OutputSpec],
    waits: Mapping[str, list[str]] | None = None,
) -> list[Cell]:
    """Two runs' cells: each shows its system's picked run's figures and trace, the
    other run's outputs in ``dissent`` when they aren't the same. A system no run
    passed has no pick: its cells show nothing (``single``, none ran), and its runs'
    failures say why. A refused cell never counts as ran."""
    by_system = {p.system: p for p in picks}
    out: list[Cell] = []
    for (scenario, system), slots in by_cell(runs).items():
        p = by_system.get(system)
        good = [s if s is not None and key(s) is not None else None for s in slots]
        mine = good[p.run] if p is not None else None
        other = good[1 - p.run] if p is not None and len(good) == 2 else None
        differs = cell_differs(mine, other, specs) if mine and other else []
        found = bool(differs)
        dissent = (
            [
                Dissent(
                    run=1 - p.run, as_is=other.as_is.outputs, to_be=other.to_be.outputs
                )
            ]
            if p is not None and mine and other and key(other) != key(mine)
            else []
        )
        out.append(
            Cell(
                scenario=scenario,
                system=system,
                agreement=_mark(p, mine, other, found=found),
                picked=p.run if mine is not None and p is not None else None,
                ran=sum(g is not None for g in good),
                as_is=mine.as_is.outputs if mine else None,
                to_be=mine.to_be.outputs if mine else None,
                trace=Traces(
                    as_is=mine.as_is.trace if mine else None,
                    to_be=mine.to_be.trace if mine else None,
                ),
                dissent=dissent,
                waits_for=list((waits or {}).get(system, [])),
                differs=differs,
            )
        )
    return out


def everywhere(systems: Iterable[str], run: int | None) -> dict[str, int]:
    """One run for every system: a k = 3 row's ``canonical``."""
    return {} if run is None else dict.fromkeys(systems, run)


def stored(row: SimulationRow) -> list[Pick]:
    """The row's picks; empty before migration 0018."""
    return PICKS.validate_python(row.picks or [])


def picked(row: SimulationRow) -> dict[str, int]:
    """Each system's run index: the picks, or ``canonical`` for every system of the
    matrix on rows written before 0018. Empty when neither is set."""
    if row.picks is not None:
        return {p.system: p.run for p in stored(row)}
    systems = Matrix.model_validate(row.cells).systems if row.cells else []
    return everywhere((s.id for s in systems), row.canonical)
