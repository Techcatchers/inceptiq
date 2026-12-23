"""Simulate's view (ADR 0012 §9, §12.12): a simulation row to ``CrSimulationOut``.
Pure: the route loads the rows. Every figure is a stored sandbox output or a count
code makes here (the agreement share, the matrix counts); nothing is computed by a
model. Each system's figures, logic and flow follow its picked run (``pick.picked``:
``canonical`` for every system on rows written before migration 0018)."""

import uuid
from collections.abc import Collection, Mapping, Sequence

from pydantic import TypeAdapter

from core.agents.protolab.schemas import Frame, Matrix, Run, StoredRecord
from core.agents.protolab.structure import Guess
from core.cr import (
    conformance,
    contract_drafts,
    coverage,
    flow_path,
    format_only,
    held,
    pick_view,
    sim_phase,
)
from core.cr.conformance import Pinned
from core.cr.contract_schemas import (
    CrSimulationOut,
    RunCodeOut,
    RunDraftOut,
    SimRunOut,
    SimScenarioOut,
    SimSystemOut,
    SimulationState,
)
from core.cr.inherit_schemas import (
    InheritedLeftOut,
    InheritedResult,
    SimBaselineOut,
    SimInheritedOut,
)
from core.cr.pick_schemas import EvaluationOut
from core.cr.schemas import PersonRef
from core.db.cr_rows import QuestionRow, SimulationRow

_RECORDS = TypeAdapter(list[StoredRecord])
_RUNS = TypeAdapter(list[Run])
_GUESSES = TypeAdapter(list[Guess])
_STATE = TypeAdapter(SimulationState)
KEPT = "kept:"
AGREE = frozenset({"agree", "agreed"})
"""A cell the runs agree on: two runs' ``agree``, k = 3's ``agreed``."""


def _kept_by(source: str, names: Mapping[uuid.UUID, str]) -> str | None:
    """``kept:<person id>``'s display name; None for any other provenance."""
    if not source.startswith(KEPT):
        return None
    try:
        return names.get(uuid.UUID(source.removeprefix(KEPT)))
    except ValueError:
        return None


def _inherited(row: SimulationRow) -> dict[str, SimInheritedOut]:
    """Each inherited case across the systems it inherits (ADR 0015 §4): ``changed``
    when any system's picked to-be differs, with every system's ``explained_by``."""
    out: dict[str, SimInheritedOut] = {}
    for b in coverage.stored(row.baselines):
        for c in b.scenarios:
            had = out.get(c.id)
            results = {c.result, had.result if had else None}
            result: InheritedResult | None = (
                "changed"
                if "changed" in results
                else "same"
                if "same" in results
                else None
            )
            out[c.id] = SimInheritedOut(
                cr=b.cr,
                version=b.version,
                signed_id=c.signed_id,
                expected=c.expected,
                result=result,
                explained_by=sorted(
                    {*c.explained_by, *(had.explained_by if had else ())}
                ),
            )
    return out


def _left_out(row: SimulationRow) -> list[InheritedLeftOut]:
    """Each signed scenario that didn't fit, once per baseline version."""
    seen: dict[tuple[str, int, str], InheritedLeftOut] = {}
    for b in coverage.stored(row.baselines):
        for x in b.left_out:
            seen.setdefault(
                (b.cr, b.version, x.signed_id),
                InheritedLeftOut(
                    cr=b.cr,
                    version=b.version,
                    title=b.title or b.cr,
                    signed_id=x.signed_id,
                    reason=x.reason,
                ),
            )
    return list(seen.values())


def _baselines(
    row: SimulationRow, departments: Mapping[uuid.UUID, str]
) -> list[SimBaselineOut]:
    """Each baseline system whose cases ran or were left out, with who signed it."""
    return [
        SimBaselineOut(
            cr=b.cr,
            version=b.version,
            title=b.title or b.cr,
            system=b.system,
            system_label=b.label or b.system,
            signed_by=[departments[d] for d in b.signed_by if d in departments],
            closed_at=b.closed_at,
        )
        for b in coverage.stored(row.baselines)
        if b.scenarios or b.left_out
    ]


def _scenarios(
    frame: Frame,
    row: SimulationRow,
    names: Mapping[uuid.UUID, str],
    evaluation: EvaluationOut | None,
) -> list[SimScenarioOut]:
    records = {r.id: r for r in _RECORDS.validate_python(row.records)}
    written = pick_view.cases(row)
    hidden = {
        c.scenario
        for c in (evaluation.coverage if evaluation else [])
        if not c.in_combined
    }
    signed = _inherited(row)
    out: list[SimScenarioOut] = []
    for s in frame.scenarios:
        record = records.get(s.record_id)
        source = record.source if record else row.record_source
        out.append(
            SimScenarioOut(
                id=s.id,
                kind=s.kind,
                title=s.title,
                provenance=source,
                added_by=_kept_by(source, names),
                source_label=record.label if record else None,
                fallback=record.fallback if record else None,
                example_id=record.example_id if record else None,
                record=record.values if record else None,
                exercises=s.exercises,
                by=pick_view.scenario_by(s.id, source, written),
                inherited=signed.get(s.id) if source.startswith("contract:") else None,
                in_combined=s.id not in hidden,
            )
        )
    return out


def _runs(
    row: SimulationRow, runs: Sequence[Run], systems: Sequence[str], frame: Frame | None
) -> list[SimRunOut]:
    chosen = pick_view.picked_for(row)
    return [
        SimRunOut(
            n=index + 1,
            label=pick_view.run_label(index),
            model=run.model,
            ok=run.ok,
            code_hash=run.code_hash,
            canonical=bool(chosen.get(index)),
            picked_for=chosen.get(index, []),
            code=[
                RunCodeOut(
                    system=part.logic.system,
                    as_is=part.logic.as_is.code,
                    to_be=part.logic.to_be.code,
                    draft=RunDraftOut.model_validate(part.logic.draft.model_dump())
                    if part.logic.draft
                    else None,
                )
                for part in run.logic
            ],
            systems=pick_view.run_systems(run, systems, frame),
            failures=sorted({f.kind for f in run.failures}),
            failure=held.failure(run),
            wrote_frame=pick_view.wrote_frame(row, index),
        )
        for index, run in enumerate(runs)
    ]


def _systems(ran: Pinned | str, matrix: Matrix | None) -> list[SimSystemOut]:
    return [
        SimSystemOut(
            **s.model_dump(),
            roles=[] if isinstance(ran, str) else contract_drafts.roles(ran, s.id),
            drafts=[] if isinstance(ran, str) else contract_drafts.rendered(ran, s.id),
        )
        for s in (matrix.systems if matrix else [])
    ]


def simulation_out(  # noqa: PLR0913 - the view's inputs, by name
    row: SimulationRow,
    names: Mapping[uuid.UUID, str] | None = None,
    *,
    can_rerun: bool = False,
    last_ok_id: str | None = None,
    admin: bool = False,
    questions: Sequence[QuestionRow] = (),
    departments: Mapping[uuid.UUID, str] | None = None,
    links: Collection[flow_path.Link] = (),
    answered_by: Mapping[str, PersonRef] | None = None,
) -> CrSimulationOut:
    """``names`` are people's display names, for a kept record's ``added_by``;
    ``can_rerun`` whether the caller may Run again (the route's ``may_steer``);
    ``admin`` whether the caller sees the frame's refusals; ``questions`` the CR's,
    for a close call's question; ``departments`` the org's names, for who signed a
    baseline; ``links`` the index's edges among its slices, for the code path
    (``flow_links``); ``answered_by`` who answered each settled question
    (``pick_view.answered``), for a close call's answerer. While the evaluator
    scores, the view is over the provisional columns (``sim_phase.as_shown``): the
    outcome stays null, so ``state`` stays ``running`` and ``held``, ``evaluation``
    and ``asked`` stay empty; ``phase`` says ``evaluating`` (§12.15 e)."""
    shown_phase = sim_phase.phase(row)
    row = sim_phase.as_shown(row)
    frame = Frame.model_validate(row.frame) if row.frame is not None else None
    matrix = Matrix.model_validate(row.cells) if row.cells is not None else None
    cells = matrix.cells if matrix else []
    agreed = sum(c.agreement in AGREE for c in cells)
    ran = conformance.pinned(row)  # once: the systems, the flow and the pins read it
    runs = _RUNS.validate_python(row.runs)
    evaluation = pick_view.evaluation_out(row, frame, runs)
    return CrSimulationOut(
        id=row.id,
        fingerprint=row.fingerprint,
        state=_STATE.validate_python(row.outcome or "running"),
        phase=shown_phase,
        at=row.ended_at or row.started_at,
        held=held.held(row) if row.outcome == "ok" else None,
        error_kind=row.error_kind,
        statement=frame.statement if frame else None,
        record_schema=frame.record_schema if frame else None,
        outputs=frame.outputs if frame else [],
        params=frame.params if frame else [],
        no_change=frame.no_change if frame else None,
        scenarios=_scenarios(frame, row, names or {}, evaluation) if frame else [],
        systems=_systems(ran, matrix),
        cells=pick_view.api_cells(format_only.aligned(cells, frame)),
        agreement_share=agreed / len(cells) if cells else None,
        canonical=row.canonical,
        sandbox_calls=matrix.sandbox_calls if matrix else 0,
        finding=matrix.finding if matrix else None,
        runs=_runs(row, runs, [s.id for s in matrix.systems] if matrix else [], frame),
        picks=pick_view.picks_out(row, {q.id: q for q in questions}, answered_by),
        evaluation=evaluation,
        matrix=pick_view.matrix_counts(row, cells),
        asked=[
            g.question
            for g in _GUESSES.validate_python(row.guessed)
            if g.status == "asked" and g.question
        ],
        flow=None if isinstance(ran, str) else flow_path.flow_of(ran, links),
        proposed=[] if isinstance(ran, str) else contract_drafts.pins(ran),
        can_rerun=can_rerun,
        last_ok_id=last_ok_id,
        refusals=row.refusals if admin else None,
        inherited_left_out=_left_out(row),
        baselines=_baselines(row, departments or {}),
    )
