"""One model call on the Timeline, for admins: its ``agent_run`` row,
what its prompt held, by reference, and what it returned as stored, mapped by the row's
``purpose`` and ``run`` (inferred for older rows where the ledger can say). Reads
only; nothing is logged. No source text beyond what Simulate shows (a Logic run's
program and draft), and never a connected database's row: the stored frame is shown as
a model may read it (``derive.without_rows``), and a run's sandbox failures, which can
quote a record's values, are left out.

The input mirrors each prompt builder's own arguments, so it never lists what the call
didn't receive: ``_logiq_input`` LOGIQ's (``logiq.message``, ``titler.message``,
``linker.message``, ``logiq.explorer_message``), ``_protolab_input`` PROTOLAB's
(``agent.frame_message``, ``cases_message``, ``logic_message``, ``evaluate_message``).
"""

import uuid
from collections.abc import Sequence
from datetime import datetime

from pydantic import JsonValue

from core.agents.protolab import agent as protolab
from core.agents.protolab.case_schemas import StoredCases
from core.agents.protolab.eval_schemas import StoredEvaluation
from core.agents.protolab.params import FromDecision
from core.agents.protolab.schemas import INHERITED_ID, Frame, Matrix, Run
from core.cr import sim_phase
from core.cr.bundle import Bundle, as_person, label
from core.cr.call_schemas import (
    CallDetail,
    CallInfo,
    CallInput,
    CaseRef,
    DecisionIn,
    Missing,
    ParamIn,
    SliceRef,
    SystemRead,
)
from core.cr.prototype.derive import without_rows
from core.cr.snapshot import link, mapped, systems
from core.db import Session
from core.db.cr_rows import AgentRunRow, ExplorationRow, SimulationRow
from core.db.repos import crs, simulations

PROTOLAB = "PROTOLAB"
SANDBOX = "execution"
"""A run's failure kind for a program the sandbox refused: its detail can quote a
record, so it is never shown here."""
type Out = tuple[JsonValue | None, Missing | None, list[str] | None]


BY_AGENT = {crs.TITLER: "title", crs.LINKER: "link"}


def purpose_of(
    run: AgentRunRow, sim: SimulationRow | None, bundle: Bundle
) -> str | None:
    """The recorded purpose, else what the ledger says of an older row."""
    if run.purpose or run.agent in BY_AGENT:
        return run.purpose or BY_AGENT[run.agent]
    if run.agent == "LOGIQ":
        ours = any(e.agent_run_id == run.id for e in bundle.explorations)
        return "explore" if ours else "read"
    if sim is not None and run.model == protolab.EVALUATOR:
        return "evaluate"
    if sim is not None and sim.agent_run_ids[:1] == [run.id]:
        return "frame"
    return None


def _request(bundle: Bundle, at: datetime) -> tuple[str, bool]:
    """The request's words at ``at``: the first later edit's ``from``, else now's."""
    edits = [e for e in bundle.events if e.type == "edited" and e.at > at]
    words = edits[0].data.get("from") if edits else None
    return (words, True) if isinstance(words, str) else (bundle.cr.text, False)


def _frame(sim: SimulationRow | None) -> Frame | None:
    return Frame.model_validate(sim.frame) if sim and sim.frame else None


def _decisions(frame: Frame) -> list[DecisionIn]:
    return [
        DecisionIn(label=p.source.decision, param=p.name, value=p.value)
        for p in frame.params
        if isinstance(p.source, FromDecision)
    ]


def _ran(sim: SimulationRow, run: AgentRunRow) -> Run | None:
    """The stored run whose ``agent_run`` this is (``store`` links each)."""
    found = (Run.model_validate(r) for r in sim.runs)
    return next((r for r in found if r.agent_run_id == run.id), None)


def _cases(sim: SimulationRow, frame: Frame, ran: Run) -> list[CaseRef]:
    """The scenarios ``ran`` ran on that ``logic_message`` held: never an inherited
    ``I-`` case, which only the sandbox runs (ADR 0015 §4)."""
    titles = {s.id: s.title for s in frame.scenarios}
    stored = StoredCases.model_validate(sim.cases) if sim.cases else None
    if stored and stored.accepted:
        titles |= {s.id: s.title for s in stored.accepted.scenarios}
    ids = dict.fromkeys(
        c.scenario for c in ran.cells if not c.scenario.startswith(INHERITED_ID)
    )
    return [CaseRef(id=i, title=titles.get(i, i)) for i in ids]


def _protolab_input(
    run: AgentRunRow, sim: SimulationRow, purpose: str | None
) -> dict[str, object]:
    """Mirrors ``agent.frame_message(inputs)`` (the request, the decisions the frame
    binds, the systems' slices), ``cases_message(inputs, shown)``,
    ``logic_message(inputs, without_rows(frame), system)`` and
    ``evaluate_message(given)``: after the frame, its params and the records a model
    may read; the frame's own call wrote them, so it lists none. ``sim`` is the call's
    simulation, or for act 6 the signed contract's (its frame is pinned)."""
    frame = _frame(sim)
    matrix = Matrix.model_validate(sim.cells) if sim.cells else None
    found = matrix.systems if matrix else []
    after = frame is not None and purpose != "frame"
    ran = _ran(sim, run) if purpose == "logic" else None
    return {
        "decisions": _decisions(frame) if frame else [],
        "params": [
            ParamIn(name=p.name, value=p.value, source=p.source.model_dump(mode="json"))
            for p in frame.params
        ]
        if frame and after
        else None,
        "frame_of": sim.id if frame else None,
        "systems": [
            SystemRead(id=s.id, label=s.label, kind=s.kind, commit=s.commit)
            for s in found
        ],
        "slices": [
            SliceRef(ref=x.ref, system=s.id, path=x.path, start_line=x.start_line)
            for s in found
            for x in s.sources
        ],
        "records": len(without_rows(frame).records) if frame and after else None,
        "cases": _cases(sim, frame, ran) if frame and ran else None,
    }


def _explored(bundle: Bundle, run: AgentRunRow) -> ExplorationRow | None:
    return next(
        (
            e
            for e in bundle.explorations
            if e.agent_run_id == run.id
            or ((got := link(e)) is not None and got.agent_run_id == run.id)
        ),
        None,
    )


def _replies(bundle: Bundle, at: datetime) -> int:
    """``reread.owner_replies`` as they stood at ``at``: the owner's replies since the
    request's last edit before it."""
    before = [e for e in bundle.events if e.at < at]
    since = max((e.id for e in before if e.type == "edited"), default=0)
    owner = as_person(bundle.cr.owner_id)
    return sum(
        e.type == "message" and "text" in e.data and e.actor == owner and e.id > since
        for e in before
    )


def _sent(bundle: Bundle, row: ExplorationRow) -> list[SliceRef]:
    """What ``explore_read.read`` sent: ``slices`` takes the chosen functions by
    rank, and ``within`` keeps the linked line items first, then those functions, to
    its line cap; the explored event counts what went (``slices_read``,
    ``line_items_read``)."""
    end = row.ended_at or row.started_at
    counts = next(
        (
            e.data
            for e in bundle.events
            if e.type == "explored" and row.started_at <= e.at <= end
        ),
        None,
    )
    if counts is None:
        return []
    repo = {s.connection_id: s.object for s in systems(row)}
    code = sorted(
        (
            (sym.rank or 10**9, n, sym, repo.get(m.connection_id))
            for n, m in enumerate(mapped(row))
            for sym in m.impact.symbols
        ),
        key=lambda c: (c[0], c[1]),
    )
    got = link(row)
    items = got.plan.items if got and got.plan else []
    sent_code, sent_items = counts.get("slices_read"), counts.get("line_items_read")
    n_code = sent_code if isinstance(sent_code, int) else 0
    n_items = sent_items if isinstance(sent_items, int) else 0
    return [
        SliceRef(ref=i, system=None, path=None, start_line=None)
        for i in items[:n_items]
    ] + [
        SliceRef(ref=sym.ref, system=system, path=sym.path, start_line=sym.start_line)
        for _, _, sym, system in code[:n_code]
    ]


def _logiq_input(
    bundle: Bundle, run: AgentRunRow, purpose: str | None
) -> dict[str, object]:
    """Mirrors the builders: ``titler.message(request)`` holds the request alone;
    ``logiq.message(text, replies, asked)`` the request and replies;
    ``linker.message(request, card, replies, maps)`` the maps of the systems it was
    sent (``Link.commits``), no slice; ``logiq.explorer_message(request, card, pieces,
    replies)`` the slices sent (``_sent``). None holds a decision."""
    replies = None if purpose == "title" else _replies(bundle, run.started_at)
    row = _explored(bundle, run)
    if purpose not in ("link", "explore") or row is None:
        return {"replies": replies}
    code = {s.object: s for s in systems(row)}
    got = link(row)
    if purpose == "link":
        maps = got.commits if got else {}
        reads = [
            SystemRead(
                id=o, label=o, kind="code" if o in code else "planning", commit=v
            )
            for o, v in maps.items()
        ]
        return {"replies": replies, "systems": reads}
    reads = [
        SystemRead(id=s.object, label=s.object, kind="code", commit=s.commit)
        for s in code.values()
    ]
    if got and got.plan:
        reads += [
            SystemRead(id=m, label=m, kind="planning", commit=got.commits.get(m))
            for m in got.plan.models
        ]
    return {"replies": replies, "systems": reads, "slices": _sent(bundle, row)}


def _questions(bundle: Bundle, start: datetime, end: datetime) -> list[JsonValue]:
    return [
        {"id": q.id, "label": label(q), "text": q.text}
        for q in bundle.questions
        if q.asked_at and start <= q.asked_at <= end
    ]


def _read(bundle: Bundle, run: AgentRunRow) -> Out:
    end = run.ended_at or run.started_at
    found = next(
        (
            e
            for e in bundle.events
            if e.type == "finding"
            and "understood" in e.data
            and run.started_at <= e.at <= end
        ),
        None,
    )
    if found is None:
        return None, "not_stored", None
    text, understood = found.data.get("text"), found.data.get("understood")
    asked = _questions(bundle, run.started_at, end)
    return {"text": text, "understood": understood, "questions": asked}, None, None


def _logiq(bundle: Bundle, run: AgentRunRow, purpose: str) -> Out:
    if purpose == "title":
        return {"title": bundle.cr.title}, None, None
    if purpose == "read":
        return _read(bundle, run)
    row = _explored(bundle, run)
    got = link(row)
    if purpose == "link" and got is not None and got.agent_run_id == run.id:
        out = got.model_dump(mode="json", include={"state", "systems"})
        return out, None, None
    if purpose == "explore" and row is not None and row.notes is not None:
        end = row.ended_at or run.ended_at or run.started_at
        notes: JsonValue = row.notes
        return (
            {"notes": notes, "questions": _questions(bundle, run.started_at, end)},
            None,
            None,
        )
    return None, "not_stored", None


def _evaluate(run: AgentRunRow, sim: SimulationRow, runs: Sequence[AgentRunRow]) -> Out:
    if sim.evaluation is None:
        return None, "not_stored", None
    stored = StoredEvaluation.model_validate(sim.evaluation)
    # Note: the two orders run in parallel, order 0 started first; an order's
    # row isn't linked to its slot otherwise.
    mine = sorted(
        (r for r in runs if r.id in sim.agent_run_ids and r.model == run.model),
        key=lambda r: (r.started_at, r.id),
    )
    order = next((n for n, r in enumerate(mine) if r.id == run.id), None)
    got = stored.orders[order] if order is not None and order < 2 else None
    failed = [stored.failed] if stored.failed else None
    if got is None:
        return None, "refused", failed
    return got.model_dump(mode="json"), None, failed


def _frame_out(run: AgentRunRow, sim: SimulationRow) -> Out:
    frame = _frame(sim)
    if frame is None or run.outcome != "ok":
        return None, "refused", sim.refusals
    return without_rows(frame).model_dump(mode="json"), None, None


def _cases_out(sim: SimulationRow) -> Out:
    stored = StoredCases.model_validate(sim.cases) if sim.cases else None
    if stored is None:
        return None, "not_stored", None
    if stored.accepted is None:
        return None, "refused", stored.problems
    return stored.accepted.model_dump(mode="json"), None, stored.problems or None


def _logic_out(run: AgentRunRow, sim: SimulationRow) -> Out:
    ran = _ran(sim, run)
    if ran is None:
        return None, "not_stored", None
    kept = [f"{f.kind}: {f.detail}" for f in ran.failures if f.kind != SANDBOX]
    logic: list[JsonValue] = [r.logic.model_dump(mode="json") for r in ran.logic]
    return {"ok": ran.ok, "logic": logic}, None, kept or None


def _protolab(
    run: AgentRunRow, sim: SimulationRow, purpose: str, runs: Sequence[AgentRunRow]
) -> Out:
    if purpose == "frame":
        return _frame_out(run, sim)
    if purpose == "cases":
        return _cases_out(sim)
    if purpose == "logic":
        return _logic_out(run, sim)
    if purpose == "evaluate":
        return _evaluate(run, sim, runs)
    return None, "not_stored", None


def detail(
    bundle: Bundle,
    run: AgentRunRow,
    sim: SimulationRow | None,
    runs: Sequence[AgentRunRow],
    pinned: SimulationRow | None = None,
) -> CallDetail:
    """``sim`` the call's simulation; ``pinned`` the signed contract's, whose frame a
    re-derivation (act 6) runs on."""
    purpose = purpose_of(run, sim, bundle)
    text, edited = _request(bundle, run.started_at)
    extra: dict[str, object] = {}
    read = sim or pinned
    if run.agent == PROTOLAB and read is not None:
        extra = _protolab_input(run, read, purpose)
    elif run.agent != PROTOLAB:
        extra = _logiq_input(bundle, run, purpose)
    output: Out = (None, "not_recorded", None)
    if run.outcome is None:
        output = (None, "running", None)
    elif purpose is not None and run.agent == PROTOLAB:
        output = (
            _protolab(run, sim, purpose, runs) if sim else (None, "not_stored", None)
        )
    elif purpose is not None:
        output = _logiq(bundle, run, purpose)
    if output[0] is None and output[1] == "not_stored" and run.outcome != "ok":
        output = (
            None,
            "refused" if run.outcome == "schema_invalid" else "failed",
            output[2],
        )
    info = CallInfo.model_validate(
        run.model_dump(include=set(CallInfo.model_fields) - {"alias", "purpose"})
        | {"alias": run.model, "purpose": purpose}
    )
    return CallDetail(
        call=info,
        simulation_id=sim.id if sim else None,
        input=CallInput.model_validate(
            {"request": text, "edited_since": edited, "replies": None}
            | {"decisions": [], "params": None, "frame_of": None, "systems": []}
            | {"slices": [], "records": None, "cases": None}
            | extra
        ),
        output=output[0],
        missing=output[1],
        refused=output[2] or run.refused,  # the stored piece's, else the call's own
    )


async def load(
    session: Session, bundle: Bundle, call_id: uuid.UUID
) -> CallDetail | None:
    """None when ``call_id`` isn't a call on this CR."""
    runs = await crs.list_runs(session, bundle.cr.id)
    run = next((r for r in runs if r.id == call_id), None)
    if run is None:
        return None
    steps = await simulations.steps(session, bundle.cr.id)
    held = next((s for s in steps if call_id in s.agent_run_ids), None)
    sim = await simulations.get(session, held.id) if held else None
    sim = sim_phase.as_shown(sim) if sim else None  # while the evaluator scores
    pinned = None
    if sim is None and run.agent == PROTOLAB and bundle.contract is not None:
        # Note: the current contract's; a re-derivation of a superseded version
        # reads that one's frame. Upgrade: store the simulation on ``Rederivation``.
        pinned = await simulations.get(session, bundle.contract.simulation_id)
    return detail(bundle, run, sim, runs, pinned)
