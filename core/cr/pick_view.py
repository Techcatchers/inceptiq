"""The two-run read models (ADR 0012 §12.9, §12.12), from a simulation row's ``picks``,
``evaluation`` and ``runs``. Pure: no model, no database; every count and score is
code's sum or mean of what is stored. Rows written before migration 0018 have no picks
and no evaluation: their picks are empty, their evaluation and counts null, and every
system reads ``canonical`` (``pick.picked``)."""

from collections.abc import Mapping, Sequence
from typing import Literal

from pydantic import TypeAdapter

from core.agents.protolab import pick, scoring
from core.agents.protolab.case_schemas import StoredCases
from core.agents.protolab.draft_check import DRAFT_REFUSED
from core.agents.protolab.eval_input import cited, read_names
from core.agents.protolab.eval_schemas import (
    MAX_SCORE,
    Check,
    Section,
    StoredEvaluation,
)
from core.agents.protolab.pick import SUBSTANCE, Pick
from core.agents.protolab.schemas import Cell, Frame, Logic, Run
from core.cr.bundle import Bundle, label, ref
from core.cr.pick_schemas import (
    ContractPickOut,
    ContractRunOut,
    CoverageOut,
    EvalSectionOut,
    EvalSystemOut,
    EvaluationOut,
    MatrixCountsOut,
    OverallOut,
    ParamReadOut,
    PickOut,
    PickQuestionOut,
    PickReasonOut,
    RunCheckOut,
    RunScores,
    SideOut,
    SimRunSystemOut,
)
from core.cr.question_states import SETTLED
from core.cr.schemas import PersonRef
from core.db.cr_rows import QuestionRow, SimulationRow

_RUNS = TypeAdapter(list[Run])
MAX_REASONS = 3
FAILED_GATE: dict[Check, str] = {
    "cites": "Its cites didn't hold, after its retry",
    "ast": "The sandbox refused its code, after its retry",
    "trace": "Its trace didn't reach what it cites, after its retry",
    "execution": "A call failed, or its trace or figures didn't hold, after its retry",
    "figures": "It stated a figure it wasn't given, after its retry",
    "draft": "Check 6 refused the draft: it was dropped, and the figures stand",
    "claims": "A scenario's claim didn't move an output, so it was dropped",
}
"""Code's fixed lines for a failed gate: the problems' text quotes the run's values."""

SUBSTANCE_MAX = float(MAX_SCORE * len(SUBSTANCE))
"""The substance scale's top ("of 12"): the screens read it, never a number of their own."""


def run_label(index: int) -> str:
    return f"Run {index + 1}"


def scored(row: SimulationRow) -> StoredEvaluation | None:
    return StoredEvaluation.model_validate(row.evaluation) if row.evaluation else None


def cases(row: SimulationRow) -> StoredCases | None:
    return StoredCases.model_validate(row.cases) if row.cases else None


def api_cells(cells: Sequence[Cell]) -> list[Cell]:
    """Cells as the API sends them: every run reference 1-based (``picked``,
    ``dissent[].run``), as ``runs[].n``. Stored cells are 0-based ``runs`` indexes."""
    return [
        c.model_copy(
            update={
                "picked": None if c.picked is None else c.picked + 1,
                "dissent": [d.model_copy(update={"run": d.run + 1}) for d in c.dissent],
            }
        )
        for c in cells
    ]


def _by_run(values: Sequence[float] | None) -> RunScores | None:
    return None if values is None else {"1": values[0], "2": values[1]}


def scenario_by(
    scenario: str, provenance: str, stored: StoredCases | None
) -> Literal["run1", "run2", "kept", "inherited"]:
    """Whose case: a person's kept record; a signed contract's (ADR 0015 §4); the run
    that wrote the cases (``StoredCases.run``) for one of theirs; else the frame's run,
    the other one (Run 1 unless the frame swapped)."""
    if provenance.startswith("kept:"):
        return "kept"
    if provenance.startswith("contract:"):
        return "inherited"
    if stored is None:
        return "run1"
    mine = {s.id for s in stored.accepted.scenarios} if stored.accepted else set[str]()
    writer = stored.run if scenario in mine else 3 - stored.run
    return "run1" if writer == 1 else "run2"


def _checks(run: Run, system: str) -> list[RunCheckOut]:
    """The gates known from what a run stores: its logic came back, so the cites and
    the AST lint passed; execution (check 4, with the trace and figures checks it
    stores under one kind) and the draft (check 6) from its failures."""
    kinds = {f.kind for f in run.failures if f.system == system}
    # Note: trace, figures and claims fold into execution or aren't stored per
    # run; the two-run gates (step 2) record each check on its own.
    found: dict[Check, bool] = {
        "cites": True,
        "ast": True,
        "execution": "execution" not in kinds,
        "draft": DRAFT_REFUSED not in kinds,
    }
    return [
        RunCheckOut(check=check, ok=ok, detail="" if ok else FAILED_GATE[check])
        for check, ok in found.items()
    ]


def wrote_frame(row: SimulationRow, index: int) -> bool:
    """Whether run ``index`` (0-based) wrote the frame: the run that didn't write the
    stored cases (§12.4's swap). False with no ``cases`` (k = 3)."""
    stored = cases(row)
    return stored is not None and index == 2 - stored.run


def _params_read(logic: Logic, frame: Frame | None) -> list[ParamReadOut]:
    if frame is None:
        return []
    names = {p.name for p in frame.params}
    used = {*read_names(logic.as_is.code, names), *read_names(logic.to_be.code, names)}
    return [ParamReadOut(name=p.name, used=p.name in used) for p in frame.params]


def run_systems(
    run: Run, systems: Sequence[str], frame: Frame | None = None
) -> list[SimRunSystemOut]:
    """Each system's gates on ``run`` and the run's own logic: its lines, cites and
    which of ``frame``'s params its programs read; empty where it didn't come back."""
    out: list[SimRunSystemOut] = []
    for system in systems:
        logic = next((rl.logic for rl in run.logic if rl.logic.system == system), None)
        checks = _checks(run, system) if logic else []
        out.append(
            SimRunSystemOut(
                system=system,
                ok=logic is not None
                and all(c.ok for c in checks if c.check != "draft"),
                checks=checks,
                today=logic.today if logic else [],
                after=logic.after if logic else [],
                cites=cited(logic, "full") if logic else [],
                params_read=_params_read(logic, frame) if logic else [],
            )
        )
    return out


def picked_for(row: SimulationRow) -> dict[int, list[str]]:
    """Each run index's systems, from ``pick.picked``."""
    out: dict[int, list[str]] = {}
    for system, run in pick.picked(row).items():
        out.setdefault(run, []).append(system)
    return out


def _sides(
    p: Pick, found: Sequence[scoring.Scored]
) -> tuple[list[Section], list[PickReasonOut]]:
    """The sections the picked run scored higher on, and its reasons there (else on
    the substance sections), at most three."""
    if p.verdict == "single":
        return [], []
    other = 1 - p.run
    higher: list[Section] = [
        s.section for s in found if s.runs[p.run].mean > s.runs[other].mean
    ]
    sections = set(higher) or set(SUBSTANCE)
    reasons: dict[str, list[str]] = {}
    for s in found:
        if s.section in sections:
            side = s.runs[p.run]
            for text in side.reasons:
                reasons.setdefault(text, side.scenarios)
    shown = [PickReasonOut(text=t, scenarios=sc) for t, sc in reasons.items()]
    return higher, shown[:MAX_REASONS]


def _question(p: Pick, questions: Mapping[str, QuestionRow]) -> PickQuestionOut | None:
    q = questions.get(p.question_id or "")
    if q is None:
        return None
    return PickQuestionOut(
        id=q.id,
        label=label(q),
        text=q.text,
        state="answered" if q.status in SETTLED else "open",
        answer_run=p.run + 1 if p.by == "answer" else None,
    )


def answered(bundle: Bundle) -> dict[str, PersonRef]:
    """Each settled question's answerer in force, by question ID: its decision's
    ``decided_by``, else its latest answer's person; a person not in the project is
    left out."""
    out: dict[str, PersonRef] = {}
    for q in bundle.questions:
        if q.status not in SETTLED:
            continue
        decision = bundle.decisions.get(q.decision_id or "")
        given = bundle.answers.get(q.id, ())
        who = decision.decided_by if decision and decision.decided_by else None
        found = ref(bundle, who or (given[-1].person_id if given else None))
        if found:
            out[q.id] = found
    return out


def picks_out(
    row: SimulationRow,
    questions: Mapping[str, QuestionRow] | None = None,
    answered_by: Mapping[str, PersonRef] | None = None,
) -> list[PickOut]:
    """``answered_by`` is ``answered(bundle)``: who answered each settled question."""
    by_system = scoring.systems(scored(row))
    out: list[PickOut] = []
    for p in pick.stored(row):
        open_call = p.verdict == "close_call" and p.by != "answer"  # or left out
        higher, reasons = _sides(p, by_system.get(p.system, []))
        out.append(
            PickOut(
                system=p.system,
                run=None if open_call else p.run + 1,
                verdict=p.verdict,
                by=p.by,
                substance=_by_run(p.substance),
                substance_max=SUBSTANCE_MAX,
                total=_by_run(p.total),
                higher_on=higher,
                reasons=reasons,
                question=_question(p, questions or {}),
                provisional_run=p.run + 1 if open_call else None,
                left_out=p.left_out,
                answered_by=(answered_by or {}).get(p.question_id or ""),
            )
        )
    return out


def _side(side: scoring.RunSide) -> SideOut:
    return SideOut(
        mean=side.mean,
        scores=side.scores,
        reasons=side.reasons,
        scenarios=side.scenarios,
    )


def evaluation_out(
    row: SimulationRow, frame: Frame | None, runs: Sequence[Run]
) -> EvaluationOut | None:
    ev = scored(row)
    if ev is None:
        return None
    state = scoring.state(ev)
    totals = scoring.totals(ev)
    coverage = scoring.coverage(ev)  # both orders, by scenario
    specs = frame.outputs if frame else []
    return EvaluationOut(
        state=state,
        failed=ev.failed,
        overall=OverallOut(
            pick=totals.pick,
            total={"1": totals.total[0], "2": totals.total[1]},
            max=totals.max,
            reasons=totals.reasons,
        )
        if totals
        else None,
        systems=[
            EvalSystemOut(
                system=system,
                sections=[
                    EvalSectionOut(
                        section=s.section,
                        pick=s.pick,
                        order_flip=s.order_flip,
                        runs={"1": _side(s.runs[0]), "2": _side(s.runs[1])},
                    )
                    for s in found
                ],
            )
            for system, found in scoring.systems(ev).items()
        ],
        coverage=[
            CoverageOut(
                scenario=c.scenario,
                verdict=c.verdict,
                of=c.of,
                reasons=list(c.reasons),
                in_combined=c.verdict == "keep"
                or pick.in_combined(c.scenario, c.of, runs, specs),
            )
            for c in coverage
        ],
    )


def matrix_counts(row: SimulationRow, cells: Sequence[Cell]) -> MatrixCountsOut | None:
    """The headline's counts; null on a row with no picks (k = 3)."""
    if row.picks is None:
        return None
    picks = pick.stored(row)
    marks = [c.agreement for c in cells]
    return MatrixCountsOut(
        cells=len(cells),
        agree=marks.count("agree"),
        differ=marks.count("differ"),
        close_call=marks.count("close_call"),
        single=marks.count("single"),
        close_call_systems=sum(
            p.verdict == "close_call" and p.by != "answer" for p in picks
        ),
        single_systems=[p.system for p in picks if p.verdict == "single"],
    )


def contract_picks(
    row: SimulationRow,
    questions: Mapping[str, QuestionRow],
    answered_by: Mapping[str, PersonRef] | None = None,
) -> list[ContractPickOut]:
    """The pinned simulation's picks, read on the Contract page, never copied."""
    return [
        ContractPickOut(
            system=p.system,
            run=p.run,
            verdict=p.verdict,
            by=p.by,
            substance=p.substance,
            substance_max=SUBSTANCE_MAX,
            total=p.total,
            reasons=p.reasons,
            question_label=p.question.label if p.question else None,
            left_out=p.left_out,
            answered_by=p.answered_by,
        )
        for p in picks_out(row, questions, answered_by)
    ]


def contract_runs(row: SimulationRow) -> list[ContractRunOut]:
    systems = picked_for(row)
    return [
        ContractRunOut(
            label=run_label(i), model=run.model, picked_for=systems.get(i, [])
        )
        for i, run in enumerate(_RUNS.validate_python(row.runs))
    ]
