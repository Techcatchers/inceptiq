"""Inherited cases (ADR 0015 §4): each baseline's signed scenarios run again as
regression cases, added by code after the frame, as kept records are, and never shown
to a model. Pure: no I/O, no model, no sandbox.

- **What:** every scenario of the baseline version's signed ``behaviour.outcomes``, its
  record from the baseline's pinned simulation, its signed outputs the expected result.
  At most ``MAX_INHERITED`` in all, newest baseline first; code picks the IDs (``I-01``).
- **The fit:** a record that fails check 2 on the new ``record_schema``
  (``kept.problems``) is left out with ``schema_moved: <field>``; one that shares no
  output with ``outputs_gone``.
- **Never shown to a model:** the cases join the frame as run (``Frames.ran``), not as
  told, so the Logic, Cases and evaluator prompts never hold them; the sweep skips them
  (``ids``), so checks 3 and 5, the guess check and pricing never read them.
- **Systems the contract changes only:** after the run, a baseline version none of
  whose systems the picked logic changes keeps its overlap but loses its cases
  (``settle``).
- **The comparison** (``compare``), by code: ``same`` when the picked to-be gives the
  signed outputs, else ``changed`` with ``explained_by``, the differing params and new
  decisions the picked to-be trace ``uses`` that this CR's own say changed
  (``explained.py``).
"""

from collections.abc import Collection, Mapping, Sequence
from dataclasses import dataclass, replace

from pydantic import JsonValue, TypeAdapter

from core.agents.protolab import pick, rounding
from core.agents.protolab.inputs import DecisionIn, Signed, SignedParam
from core.agents.protolab.params import contract_label
from core.agents.protolab.pick import Pick
from core.agents.protolab.schemas import (
    INHERITED_ID,
    MAX_INHERITED,
    Cell,
    Frame,
    Matrix,
    Param,
    Run,
    Scalar,
    Scenario,
    StoredRecord,
)
from core.agents.protolab.signed_check import DECIDED
from core.cr import kept
from core.cr.conformance import matches
from core.cr.contract_schemas import Behaviour, DecisionCapture
from core.cr.coverage import Baseline, InheritedCase, LeftOut
from core.cr.prototype import explained
from core.cr.prototype.matrix import with_scenarios
from core.cr.prototype.runs import Outcome
from core.cr.records import Gathered
from core.db.cr_rows import ContractRow

PREFIX = INHERITED_ID
SOURCE = "contract:"
_RECORDS = TypeAdapter(list[StoredRecord])
_PARAMS = TypeAdapter(list[Param])
_DECISIONS = TypeAdapter(list[DecisionCapture])


@dataclass(frozen=True)
class Source:
    """One baseline version to inherit from: its systems the CR overlaps, its closed
    contract, and the frame and records of the simulation that contract pins."""

    baselines: Sequence[Baseline]
    contract: ContractRow
    frame: Mapping[str, JsonValue]
    records: Sequence[JsonValue]


def source_of(cr: str, version: int) -> str:
    """A record's ``source``: "From CR-1042's contract v2"."""
    return f"{SOURCE}{cr}:v{version}"


def skeleton(src: Source) -> Signed:
    """What the frame's ``<signed>`` block shows of one baseline version (check 10):
    the record schema and outputs of the simulation its contract pins, and the
    contract's params with their values and whether it decided each, never their
    sources. No record, row or signed output: code adds those after the frame
    (``join``)."""
    head = src.baselines[0]
    old = Frame.model_validate(src.frame)
    return Signed(
        contract=contract_label(head.cr, head.version),
        record_schema=old.record_schema,
        outputs=tuple(old.outputs),
        params=tuple(
            SignedParam(p.name, p.value, decided=isinstance(p.source, DECIDED))
            for p in _PARAMS.validate_python(src.contract.params)
        ),
    )


def ids(entries: Sequence[Baseline]) -> frozenset[str]:
    """The inherited cases' scenario IDs: run on every program, never swept."""
    return frozenset(c.id for e in entries for c in e.scenarios)


def _fit(
    frame: Frame, values: Mapping[str, Scalar], outputs: Mapping[str, Scalar]
) -> str:
    """Why a signed case doesn't fit the new frame; empty when it does."""
    problems = kept.problems(frame, values)
    if problems:
        return f"schema_moved: {problems[0].split(' ', 1)[0]}"
    names = {o.name for o in frame.outputs}
    return "" if any(k in names for k in outputs) else "outputs_gone"


def _next_id(taken: set[str]) -> str:
    n = 1
    while f"{PREFIX}{n:02d}" in taken:
        n += 1
    taken.add(f"{PREFIX}{n:02d}")
    return f"{PREFIX}{n:02d}"


@dataclass
class _Joined:
    records: list[dict[str, object]]
    scenarios: list[Scenario]
    stored: list[StoredRecord]
    entries: list[Baseline]


def _one(
    frame: Frame,
    src: Source,
    decisions: Sequence[DecisionIn],
    out: _Joined,
    bound: Sequence[Param] = (),
) -> None:
    """One baseline version's cases onto ``out``, its systems' entries with them."""
    behaviour = Behaviour.model_validate(src.contract.behaviour)
    old = Frame.model_validate(src.frame)
    records = {r.id: r for r in _RECORDS.validate_python(src.records)}
    scenarios = {s.id: s for s in old.scenarios}
    names = {o.name for o in frame.outputs}
    taken = {s.id for s in frame.scenarios} | {str(r["id"]) for r in frame.records}
    taken |= {s.id for s in out.scenarios}
    cases: list[InheritedCase] = []
    left: list[LeftOut] = []
    head = src.baselines[0]
    for o in behaviour.outcomes:
        s = scenarios.get(o.scenario)
        record = records.get(s.record_id) if s else None
        if s is None or record is None:
            left.append(LeftOut(signed_id=o.scenario, reason="no_record"))
            continue
        values = {**kept.cleaned(record.values), **s.sets}
        why = _fit(frame, values, dict(o.outputs))
        if not why and len(out.scenarios) >= MAX_INHERITED:
            why = "cap"
        if why:
            left.append(LeftOut(signed_id=o.scenario, reason=why))
            continue
        case = _next_id(taken)
        expected = {k: v for k, v in o.outputs.items() if k in names}
        cases.append(
            InheritedCase(
                id=case, signed_id=o.scenario, title=s.title, expected=expected
            )
        )
        out.records.append({"id": case, **values})
        out.scenarios.append(
            Scenario(id=case, kind=s.kind, title=s.title, record_id=case, exercises=[])
        )
        out.stored.append(
            StoredRecord(
                id=case,
                source=source_of(head.cr, head.version),
                values={"id": case, **values},
            )
        )
    explains, fresh = explained.explains(frame, src.contract, decisions, bound)
    unruled = [o.name for o in old.outputs if o.type == "decimal" and not o.rounding]
    out.entries += [
        b.model_copy(
            update={
                "scenarios": cases,
                "left_out": left,
                "explains": explains,
                "fresh": fresh,
                "unruled": unruled,
            }
        )
        for b in src.baselines
    ]


def join(
    gathered: Gathered,
    sources: Sequence[Source],
    decisions: Sequence[DecisionIn],
    bound: Sequence[Param] = (),
) -> tuple[Gathered, list[Baseline]]:
    """The frame as run with every source's cases at the end (newest baseline
    first, ``MAX_INHERITED`` in all), and the snapshot's entries with their cases and
    the cases left out; ``bound`` is the CR's bound params, for ``explained``."""
    frame = gathered.frame
    out = _Joined([], [], [], [])
    for src in sources:
        _one(frame, src, decisions, out, bound)
    if not out.scenarios:
        return gathered, out.entries
    ran = Frame.model_validate(
        frame.model_dump()
        | {
            "records": [*frame.records, *out.records],
            "scenarios": [
                *(s.model_dump() for s in frame.scenarios),
                *(s.model_dump() for s in out.scenarios),
            ],
        }
    )
    return replace(
        gathered, frame=ran, records=[*gathered.records, *out.stored]
    ), out.entries


def _changes(runs: Sequence[Run], picks: Mapping[str, int]) -> set[str]:
    """The systems whose picked logic says a change is needed."""
    out: set[str] = set()
    for system, i in picks.items():
        logic = next(
            (rl.logic for rl in runs[i].logic if rl.logic.system == system), None
        )
        if logic is not None and logic.change.needed:
            out.add(system)
    return out


def _unsplit(
    picks: Sequence[Pick] | None, runs: Sequence[Run], frame: Frame
) -> list[Pick] | None:
    """Two runs' picks once dropped cases are gone: a ``close_call`` or ``clear``
    whose runs differ on no case left reads ``agree`` (its run stands), as
    ``pick.choose`` gives with nothing differing."""
    if picks is None or len(runs) != 2:
        return None if picks is None else list(picks)
    return [
        p.model_copy(update={"verdict": "agree"})
        if p.verdict in {"close_call", "clear"}
        and not pick.differing(runs[0], runs[1], p.system, frame.outputs)
        else p
        for p in picks
    ]


def settle(done: Outcome, entries: Sequence[Baseline]) -> Outcome:
    """The run's outcome with its snapshot: a baseline version none of whose systems
    the picked logic changes keeps its overlap (the stale check reads it) but loses its
    cases, from the frame, the runs, the cells and the records; a two-run pick whose
    runs then differ on no case is no longer a close call (``_unsplit``). k = 3 has no
    close call: a split is per cell, and goes with its case.

    Note: k = 3's canonical run stays the one picked with the dropped cases in;
    re-pick it if a dropped case ever decides one."""
    if done.outcome != "ok" or done.frame is None or not done.picks:
        return replace(done, baselines=list(entries))
    changes = _changes(done.runs, done.picks)
    live = {(e.cr, e.version) for e in entries if e.system in changes}
    gone = {c.id for e in entries if (e.cr, e.version) not in live for c in e.scenarios}
    kept_ = [
        e
        if (e.cr, e.version) in live
        else e.model_copy(update={"scenarios": [], "left_out": []})
        for e in entries
    ]
    if not gone:
        return replace(done, baselines=kept_)
    frame = with_scenarios(
        done.frame, [s for s in done.frame.scenarios if s.id not in gone]
    )
    frame = frame.model_copy(
        update={"records": [r for r in frame.records if r.get("id") not in gone]}
    )
    runs = [
        r.model_copy(update={"cells": [c for c in r.cells if c.scenario not in gone]})
        for r in done.runs
    ]
    matrix = done.matrix
    if matrix is not None:
        cells = [c for c in matrix.cells if c.scenario not in gone]
        matrix = matrix.model_copy(update={"cells": cells})
    return replace(
        done,
        frame=frame,
        runs=runs,
        matrix=matrix,
        records=[r for r in done.records if r.id not in gone],
        baselines=kept_,
        pick_rows=_unsplit(done.pick_rows, runs, frame),
    )


def _unmoved(case: InheritedCase, cell: Cell) -> bool:
    """The picked as-is, on the signed outputs' keys, already gives the to-be: the
    change from what was signed is today's code, not this CR (a merged trace step, a
    headroom step or a flag in ``uses`` can't make it read explained)."""
    if cell.as_is is None or cell.to_be is None:
        return False
    keys = case.expected.keys()
    if not keys <= cell.as_is.keys():
        return False
    return matches({k: cell.as_is[k] for k in keys}, cell.to_be)


def _signed(
    case: InheritedCase, e: Baseline, rules: Mapping[str, rounding.Rule | None]
) -> dict[str, Scalar]:
    """The signed figures as this frame rounds them: an output the baseline rounded
    by no rule (signed before 0.7.0) is rounded by this frame's, so the rounding alone
    never reads ``changed``; any other figure as signed."""
    return {
        k: rounding.rounded(v, rule)
        if k in e.unruled and (rule := rules.get(k)) is not None
        else v
        for k, v in case.expected.items()
    }


def _rounded_by(frame: Frame | None, e: Baseline, moved: Collection[str]) -> set[str]:
    """The rounding params of the outputs that moved, where the baseline rounded them
    by a rule too: code applies them, so a trace never names them (``explained``)."""
    outputs = frame.outputs if frame is not None else []
    return {
        name
        for o in outputs
        if o.rounding is not None and o.name in moved and o.name not in e.unruled
        for name in (o.rounding.places, o.rounding.mode)
    }


def compare(
    entries: Sequence[Baseline],
    matrix: Matrix,
    records: Mapping[str, Mapping[str, Scalar]] | None = None,
    frame: Frame | None = None,
) -> list[Baseline]:
    """Each case's result on its system's shown (picked) to-be: ``same`` when it
    gives the signed outputs (rounded by ``frame``'s rule where the baseline had
    none, ``_signed``), else ``changed`` with what explains it
    (``explained.explained_by``, on the case's ``records`` values by ID); null when
    the cell has no figure. A case whose picked as-is already gives its to-be reads
    unexplained (``_unmoved``). Run again on the same entries gives the same."""
    shown = {(c.scenario, c.system): c for c in matrix.cells}
    values = records or {}
    rules = (
        rounding.rules(frame, {p.name: p.value for p in frame.params}) if frame else {}
    )
    out: list[Baseline] = []
    for e in entries:
        cases: list[InheritedCase] = []
        for case in e.scenarios:
            cell = shown.get((case.id, e.system))
            if cell is None or cell.to_be is None:
                cases.append(
                    case.model_copy(update={"result": None, "explained_by": []})
                )
                continue
            signed = _signed(case, e, rules)
            if matches(signed, cell.to_be):
                cases.append(
                    case.model_copy(update={"result": "same", "explained_by": []})
                )
                continue
            moved = [k for k, v in signed.items() if not matches({k: v}, cell.to_be)]
            why = (
                []  # today's logic gives this already: this CR moved nothing here
                if _unmoved(case, cell)
                else explained.explained_by(
                    e.explains,
                    e.fresh,
                    cell.trace.to_be,
                    values.get(case.id, {}),
                    _rounded_by(frame, e, moved),
                )
            )
            cases.append(
                case.model_copy(update={"result": "changed", "explained_by": why})
            )
        out.append(e.model_copy(update={"scenarios": cases}))
    return out


def counts(entries: Collection[Baseline]) -> dict[str, int]:
    """``simulation.inherited``'s counts: cases (once per version), left out,
    changed and unexplained (on any system)."""
    versions = {(e.cr, e.version): e for e in entries}
    cases = {(e.cr, e.version, c.signed_id) for e in entries for c in e.scenarios}
    changed = {
        (e.cr, e.version, c.signed_id)
        for e in entries
        for c in e.scenarios
        if c.result == "changed"
    }
    bare = {
        (e.cr, e.version, c.signed_id)
        for e in entries
        for c in e.scenarios
        if c.result == "changed" and not c.explained_by
    }
    return {
        "cases": len(cases),
        "left_out": sum(len(e.left_out) for e in versions.values()),
        "changed": len(changed),
        "unexplained": len(bare),
    }
