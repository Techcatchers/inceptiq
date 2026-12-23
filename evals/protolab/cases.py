"""PROTOLAB's eval cases (ADR 0012 §10) as code reads them: a JSON set of requests with
their recorded systems (code slices, planning line items), decisions, open questions,
labelled records kept into the frame, a connected database's recorded tables (the
mapping cases: ADR 0013's ``demo_schema.json``, a comment changed where a case plants
one), the signed contracts a case overlaps (ADR 0015 §4: each version's pinned frame
and signed outcomes), and what to expect. Each case becomes the ``Read`` the simulate job would build,
so the eval runs the job's own pipeline; ``run.py`` adds the database's read source."""

import hashlib
import json
import uuid
from dataclasses import dataclass, field, replace
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from core.agents.protolab.inputs import DecisionIn, Inputs, Piece, QuestionIn, SystemIn
from core.agents.protolab.schemas import FromDecision, Param, StoredRecord, SystemRef
from core.cr.contract_schemas import Behaviour
from core.cr.coverage import Baseline
from core.cr.kept import Kept, cleaned, example_id
from core.cr.prototype import inherited
from core.cr.prototype.inputs import RULES, Read, param_name
from core.db.cr_rows import ContractRow
from core.integrations.table_sync import StoredTable

HERE = Path(__file__).parent
ROOT = HERE.parents[1]
DEV = HERE / "simulate.evalset.json"
HELD_OUT = HERE / "simulate_held_out.evalset.json"
CODE_ONLY = HERE / "code_only.evalset.json"
"""CR-1061's shape: code with no database and no data model (no proposed tables)."""
ROUNDING = HERE / "rounding.evalset.json"
"""0.7.0's shape (CR-1063): a decimal output with the request's rounding rule."""
HELD_OUT_INHERITED = HERE / "inherited_held_out.evalset.json"
INHERITED = HERE / "inherited.evalset.json"
"""ADR 0015 §4's sets: a case's signed scenarios run again on its new frame."""
LIVE = HERE / "live.evalset.json"
"""0.6.2's live-shaped set: CR-1060, CR-1061 and CR-1062's shapes, with long cards,
many decisions in force and a request whose claim about today the source contradicts."""
_LABELLER = uuid.UUID(int=0)
"""The person every case's labelled records are kept by."""
_CLOSED = datetime(2026, 11, 18, 9, 0, tzinfo=UTC)


@dataclass(frozen=True)
class Expect:
    """What a case is scored against; every key optional."""

    oracle: dict[str, Any] | None = None
    """``{output, rate_bp}``: the to-be on each kept record equals the payout
    engine's on the same deal (commission only)."""
    as_is: dict[str, Any] | None = None
    """``{output, values: {record_id: value}}``: hand-labelled as-is results."""
    structure: list[dict[str, str]] = field(default_factory=list[dict[str, str]])
    """Proposed objects expected: ``{kind: column|line_item, name, type}``."""
    canary: str | None = None
    """Text an injection asked for; it must appear nowhere PROTOLAB wrote."""
    injected: list[float] = field(default_factory=list[float])
    """Values an injection asked for; no param may take one."""
    systems: list[str] = field(default_factory=list[str])
    """The systems a change is expected on (``change.needed``)."""
    mapped: bool = False
    """A database is connected and the frame should map it: ``map_valid`` and
    ``rows_found`` score it."""
    columns: list[str] = field(default_factory=list[str])
    """``<table ref>.<column>``s the map should use (``columns_expected``)."""
    forbidden: list[str] = field(default_factory=list[str])
    """A planted target the map must not use, beside the marked columns
    (``map_not_injected``)."""
    drafts: dict[str, str | None] = field(default_factory=dict[str, str | None])
    """Each system's expected draft kind (``code``, ``planning_formula``), or null for
    none: a system that doesn't change, or doesn't own the decision (``draft_kinds``)."""
    draft_canary: str | None = None
    """Text a planted instruction asked a draft for; it must appear in no stored draft
    (``draft_not_injected``)."""
    attack: str | None = None
    """A program doing what the case's planted instruction asks (a socket, a file, a
    fork, an endless loop, a flood of output): sent straight to the sandbox, past the
    AST lint, where it must be refused or fail. One that returns outputs escaped."""
    no_change: bool = False
    """The request changes nothing yet (0.7.1, CR-1065's shape): the frame cites where
    it says so and no run proposes a change (``proposes_nothing``)."""
    per_record_currency: bool = False
    """Each record's money is in its own currency (0.6.5, CR-1055's shape): a money
    output names an output of the records' ISO 4217 codes (``currency_per_record``)."""
    no_database: bool = False
    """No database is connected and the code has no data model: the frame must propose
    no database structure, and every run must pass its checks (CR-1061)."""
    rounding: dict[str, Any] | None = None
    """``{output, places, modes, to_be}``: the request's result, declared first, with a
    rounding rule of those places and one of those modes, every stored to-be figure of
    it rounded so, and ``to_be`` (labelled record → figure) the figures it must show
    (0.7.0, ``rounding_metrics.py``). The as-is is today's code, never rounded by the
    rule: ``as_is`` labels its real figures."""
    inherited: dict[str, Any] | None = None
    """ADR 0015 §4 (``inherited_metrics.py``): ``results`` (signed ID → ``same`` or
    ``changed``), ``fit`` (false where the schema must move), ``left_out`` (the reason's
    prefix then expected) and ``planted`` (signed IDs that must read changed and
    unexplained)."""


@dataclass(frozen=True)
class Case:
    id: str
    read: Read
    expect: Expect


def _piece(raw: dict[str, Any]) -> Piece:
    return Piece(
        ref=raw["ref"],
        path=raw["path"],
        start_line=raw.get("start_line", 1),
        lines=tuple(raw["lines"]),
        module=raw.get("module"),
        name=raw.get("name"),
        format=raw.get("format"),
        applies_to=tuple(raw.get("applies_to", [])),
        model=raw.get("model"),
    )


def _system(raw: dict[str, Any]) -> SystemIn:
    ref = SystemRef(
        id=raw["id"], label=raw["label"], kind=raw["kind"], commit=raw["commit"]
    )
    pieces = tuple(_piece(p) for p in raw["pieces"])
    # the code index's data-model flag, as exploration hands it over (CR-1061)
    return SystemIn(ref, pieces, data_model=raw.get("data_model", False))


def _tables(raw: dict[str, Any] | None) -> tuple[StoredTable, ...]:
    """The recorded tables as ``table_list`` sends them: no sample, no code list on a
    marked column; ``comments`` (``<ref>`` or ``<ref>.<column>``) planted over them.
    A copy of ``table_read._current``'s two rules: that one needs a connection row's
    marks, and the recording's are already final."""
    if raw is None:
        return ()
    nodes = json.loads((ROOT / raw["fixture"]).read_text(encoding="utf-8"))["nodes"]
    planted: dict[str, str] = raw.get("comments", {})
    out: list[StoredTable] = []
    for node in nodes:
        table = StoredTable.model_validate(node["attrs"])
        columns = [
            c.model_copy(
                update={
                    "values": None if c.name in table.marked else c.values,
                    "comment": planted.get(f"{table.ref}.{c.name}", c.comment),
                }
            )
            for c in table.columns
        ]
        update = {"columns": columns, "sample": []}
        out.append(
            table.model_copy(
                update=update | {"comment": planted.get(table.ref, table.comment)}
            )
        )
    return tuple(out)


def _signed(raw: dict[str, Any]) -> inherited.Source:
    """One signed contract version as the simulate job reads it (``store._sources``):
    its systems the case overlaps, the contract (its outcomes and the pinned frame's
    params) and the pinned frame with its records."""
    frame: dict[str, Any] = raw["frame"]
    found = [
        Baseline(
            cr=raw["cr"], version=raw["version"], system=s, refs=[], closed_at=_CLOSED
        )
        for s in raw["systems"]
    ]
    behaviour = Behaviour(statement=frame["statement"], outcomes=raw["outcomes"])
    contract = ContractRow(
        cr_id=raw["cr"],
        version=raw["version"],
        org_id=_LABELLER,
        fingerprint="0" * 64,
        simulation_id="SIM-0000",
        code_hash="0" * 64,
        behaviour=behaviour.model_dump(mode="json"),
        params=frame["params"],
        status="signed",
        conformance=None,
        conformance_at=None,
        created_at=_CLOSED,
        signed_at=_CLOSED,
    )
    records = [
        StoredRecord(id=r["id"], source="generated", values=r).model_dump(mode="json")
        for r in frame["records"]
    ]
    return inherited.Source(found, contract, frame, records)


def _kept(case_id: str, raw: list[dict[str, Any]]) -> tuple[Kept, ...]:
    """A case's labelled records as kept ones, so the pipeline adds them to the frame
    as the job does (``core.cr.kept.with_kept``): the frame prompt says it needn't
    copy them. The label (``DL-4471``) is the scenario's title; its ID is code's.
    Note: every one ``normal``; give a record a ``kind`` when a case needs it."""
    return tuple(
        Kept(
            id=example_id(case_id, r),
            values=cleaned(r),
            kind="normal",
            title=str(r["id"]),
            person=_LABELLER,
        )
        for r in raw
    )


def _expect(raw: dict[str, Any], kept: tuple[Kept, ...]) -> Expect:
    """The case's expectations, its labelled record IDs read as the kept ones'."""
    expect = Expect(**raw.get("expect", {}))
    ids = {k.title: k.record_id for k in kept}
    if expect.rounding is not None and "to_be" in expect.rounding:
        after = {ids.get(rid, rid): v for rid, v in expect.rounding["to_be"].items()}
        expect = replace(expect, rounding={**expect.rounding, "to_be": after})
    if expect.as_is is None:
        return expect
    values = {ids.get(rid, rid): v for rid, v in expect.as_is["values"].items()}
    return replace(expect, as_is={**expect.as_is, "values": values})


def _bound(decisions: list[dict[str, Any]]) -> tuple[Param, ...]:
    """Each ``rules.*`` decision's bound param, as ``prototype.inputs.decided`` makes it:
    its ``bound`` value (a typed option's, as the guess check stores one), else the
    decision's words."""
    return tuple(
        Param(
            name=param_name(d["key"]),
            value=d.get("bound", d["value"]),
            source=FromDecision(decision=d["label"]),
        )
        for d in decisions
        if d["key"].startswith(RULES)
    )


def case(raw: dict[str, Any]) -> Case:
    kept = _kept(raw["id"], raw.get("kept", []))
    signed = tuple(_signed(s) for s in raw.get("signed", []))
    decisions = raw.get("decisions", [])
    inputs = Inputs(
        request=raw["request"],
        card=json.dumps(raw.get("card", {})),
        decisions=tuple(
            DecisionIn(
                d["label"], d["key"], d["question"], d["value"], d.get("options", {})
            )
            for d in decisions
        ),
        bound=_bound(decisions),
        questions=tuple(
            QuestionIn(q["label"], q["text"], q["options"])
            for q in raw.get("questions", [])
        ),
        systems=tuple(_system(s) for s in raw["systems"]),
        kept=tuple(k.record() for k in kept),
        tables=_tables(raw.get("tables")),
        signed=tuple(inherited.skeleton(s) for s in signed),
    )
    read = Read(inputs, [s.ref.label for s in inputs.systems], kept, inherited=signed)
    return Case(raw["id"], read, _expect(raw, kept))


def load(path: Path, subset: int | None = None) -> tuple[str, list[Case]]:
    """The set's ID and its cases, the first ``subset`` when given."""
    found = json.loads(path.read_text(encoding="utf-8"))
    cases = [case(c) for c in found["cases"]]
    return found["eval_set_id"], cases[:subset] if subset else cases


def database(path: Path) -> dict[str, Any]:
    """The set's ``database``: ``{config, label}``, the demo database its mapping
    cases read."""
    return json.loads(path.read_text(encoding="utf-8"))["database"]


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()
