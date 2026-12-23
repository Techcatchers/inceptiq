"""PROTOLAB's contract (ADR 0012 §3, §3a, §4): the ``Frame`` and ``Logic`` it returns,
and the shapes a ``simulation`` row stores (records, runs, the cell matrix, guesses).

PROTOLAB states no figure: its code, params and records are inputs, and every output
here comes from a sandbox run. These models type the row's JSON; the acceptance checks
(cites, the AST, boundaries, exercises, bound params; §3) are code that runs on them.
"""

import hashlib
import json
import uuid
from collections import Counter
from collections.abc import Mapping
from typing import Annotated, Literal, Self

from pydantic import Field, JsonValue, PositiveInt, StringConstraints, model_validator

from core.agents.clip import clipping
from core.agents.protolab.params import (
    Assumed,
    FromCite,
    FromContract,
    FromDecision,
    FromQuestion,
    FromRequest,
    Lines,
    Param,
    ParamSource,
    Rounding,
)
from core.agents.protolab.structure import (
    Finding,
    Name,
    Out,
    Proposed,
    Prose,
    RecordQuery,
    Scalar,
    SourceSlice,
)

__all__ = [  # re-exported: the param sources live in ``params.py``
    "Assumed", "FromCite", "FromContract", "FromDecision", "FromQuestion", "FromRequest",
    "ParamSource",
]  # fmt: skip
K = 3
"""Independent derivations per simulation: two on ``workhorse``, one on ``crosscheck``
(§4)."""
MAX_GENERATED = 40
"""Records PROTOLAB writes itself (§3a)."""
MAX_KEPT = 10
"""Records a person may keep into one CR's scenarios (§4)."""
MAX_CASE_RECORDS = 20
"""Run 2's own records (§12.4): with the frame's 40 and 10 kept, at most 70."""
MAX_INHERITED = 20
"""A signed contract's scenarios run again as regression cases (ADR 0015 §4): code adds
them after the frame, never a model."""
MAX_READ_RECORDS = 100
"""Read records a stored frame may hold, one per scenario (§3a): ``records.MAX_READ``
rows over ``mapping.ROWS_PER_SCENARIO`` a read, the budget's bound (a test keeps it)."""
READ_ID = "row:"
"""A read record's ID prefix (``row:<scenario>``): code's, never the model's, so a
model prompt can drop read rows by it."""
INHERITED_ID = "I-"
"""An inherited case's scenario and record ID prefix (``I-01``, ADR 0015 §4): code's,
never a model's, so every prompt drops them by it, as it drops read rows."""
MAX_TRACE = 30
"""Trace steps a call (§3)."""
type Outputs = dict[str, Scalar]
type Record = dict[str, Scalar]
type FieldType = Literal["int", "decimal", "str", "date", "bool", "enum"]
type ScenarioKind = Literal["normal", "boundary", "exception"]
type Agreement = Literal[
    "agree", "differ", "close_call", "single", "agreed", "majority", "disagree"
]
"""Two runs (§12.9): ``agree``, ``differ`` (the other run's figure beside it),
``close_call`` or ``single``. Rows written before migration 0018 hold k = 3's
``agreed``, ``majority`` or ``disagree``: still readable, never written by two runs."""
K3_AGREEMENT = frozenset({"agreed", "majority", "disagree"})
Sha256 = Annotated[str, StringConstraints(pattern=r"^[0-9a-f]{64}$")]
RecordSource = Annotated[
    str,
    StringConstraints(
        pattern=r"^(generated|(connection|kept):[0-9a-f-]{36}|contract:CR-\d{4,}:v\d+)$"
    ),
]
"""``generated``; ``connection:<id>`` for rows read from a connected database;
``kept:<person id>`` for a record a person kept from Try your own (§4); or
``contract:<cr>:v<n>`` for a signed scenario's record inherited from that contract
(ADR 0015 §4)."""


# -- the frame ----------------------------------------------------------------------


class RecordField(Out):
    name: Name
    type: FieldType
    unit: str | None = None
    values: list[str] | None = None
    """An enum's values."""
    proposed: str | None = None
    """A field no source holds: the proposed column (``<table>.<column>``) or line
    item (``<module>.<name>``) it reads (§3b). As-is runs never see it."""


class RecordSchema(Out):
    entity: str
    fields: Annotated[list[RecordField], Field(min_length=1)]


class OutputSpec(Out):
    name: Name
    type: FieldType
    unit: str | None = None
    values: list[str] | None = Field(default=None, exclude_if=lambda v: v is None)
    """An enum output's values, the exact codes the logic returns (0.6.1, CR-1060):
    required by the frame check (``output_checks.output_problems``), never by the schema, so a
    row stored without them still reads. Left out of a dump when null, so every frame
    without an enum output (a prompt, a stored row, an eval set) is byte for byte as
    before."""
    currency: Name | None = Field(default=None, exclude_if=lambda v: v is None)
    """For money in each record's own currency (0.6.5, CR-1055's per-entity local
    currencies): the output whose value in the same call is this amount's ISO 4217
    code. The unit is then ``XXX cents`` (``output_checks.currency_problems``). Left out of a
    dump when null, as ``values``."""
    rounding: Rounding | None = Field(default=None, exclude_if=lambda v: v is None)
    """A ``decimal`` output's rounding (0.7.0): required by the frame check
    (``rounding.problems``), never by the schema, and left out of a dump when null,
    as ``values`` is."""


class Scenario(Out):
    id: str
    kind: ScenarioKind
    title: str
    record_id: str
    exercises: list[str]
    """The decision labels and param names it claims to exercise (§3 check 5)."""
    sets: dict[str, Scalar] = Field(default_factory=dict[str, Scalar])
    """Proposed fields' values for this scenario (§3b)."""


def _twice(ids: list[str]) -> list[str]:
    return sorted(i for i, n in Counter(ids).items() if n > 1)


class Frame(Out):
    """The one frame per simulation: what a record is, what comes out, the params and
    where each comes from, the records or how to read them, and the scenarios."""

    record_schema: RecordSchema
    outputs: Annotated[list[OutputSpec], Field(min_length=1)]
    params: list[Param]
    records: Annotated[
        list[Record],
        Field(
            max_length=MAX_GENERATED
            + MAX_KEPT
            + MAX_READ_RECORDS
            + MAX_CASE_RECORDS
            + MAX_INHERITED,
            json_schema_extra={"maxItems": MAX_GENERATED},
        ),
    ]
    """Generated, each with an ``id``: every scenario's record, or its fallback when a
    ``record_query`` reads none (§3a). The model is told ``MAX_GENERATED``; a stored
    frame also holds up to ``MAX_KEPT`` kept records (§4), the rows read (``READ_ID``)
    and, with two runs, Run 2's accepted cases (§12.4), and up to ``MAX_INHERITED``
    signed scenarios' records (ADR 0015 §4), which code adds."""
    record_query: RecordQuery | None = None
    """When a database is connected: how its rows fill the records, per scenario."""
    proposed: Proposed | None = None
    """Structure the to-be needs that doesn't exist yet (§3b)."""
    scenarios: Annotated[list[Scenario], Field(min_length=1)]
    statement: Annotated[str, StringConstraints(min_length=1)]
    cites: list[str]
    no_change: FromDecision | FromRequest | None = Field(
        default=None, exclude_if=lambda v: v is None
    )
    """Where the request, or a decision in force, says to change nothing yet: only
    what a change would affect, a what-if (0.7.1, CR-1065). Code then drops every run's
    draft and its ``change.needed`` (``no_change.applied``): the to-be shows the
    what-if, and nothing is proposed for a system. Left out of a dump when null."""

    @model_validator(mode="after")
    def _records_hold(self) -> Self:
        if self.record_query is not None:
            unknown = sorted(
                set(self.record_query.filters) - {s.id for s in self.scenarios}
            )
            if unknown:
                msg = f"filters name scenarios it doesn't give: {', '.join(unknown)}"
                raise ValueError(msg)
        # Missing ids first: a record without one isn't a duplicate, and saying "given
        # more than once: None" sent the retry after the wrong fix (CR-1054, 18 Nov).
        missing = [
            n for n, r in enumerate(self.records, 1) if not isinstance(r.get("id"), str)
        ]
        if missing:
            which = ", ".join(f"record {n}" for n in missing[:5])
            more = f" and {len(missing) - 5} more" if len(missing) > 5 else ""
            msg = f'every record needs a text "id" field: {which}{more} has none'
            raise ValueError(msg)
        twice = _twice([s.id for s in self.scenarios])
        twice += _twice([str(r["id"]) for r in self.records])
        if twice:
            msg = f"IDs given more than once: {', '.join(twice)}"
            raise ValueError(msg)
        ids = {r["id"] for r in self.records}
        unknown = sorted({s.record_id for s in self.scenarios} - ids)
        if unknown:
            msg = f"scenarios name records it doesn't give: {', '.join(unknown)}"
            raise ValueError(msg)
        return self


# -- one system's logic -------------------------------------------------------------


class Cite(Out):
    ref: str
    lines: Lines


class Code(Out):
    """``def run(record: dict, params: dict) -> {outputs, trace}``."""

    code: Annotated[str, StringConstraints(min_length=1)]
    cites: list[Cite]


MAX_DRAFT = 4_000
"""A draft's text, at most (about 1,000 tokens): a small patch to one function or one
formula. Check 6 drops a longer one; the run keeps its figures."""


class Draft(Out):
    """The as-is → to-be change, never applied (§3b): a patch to a cited function, or
    a changed formula on a sent line item."""

    kind: Literal["code", "planning_formula"]
    target_ref: str
    text: str


class Change(Out):
    needed: bool
    why: Prose
    decisions: list[str] = Field(default_factory=list[str])


MAX_WHEN = 120
"""A line's condition, at most ("When the booking is a group booking")."""


class Line(Out):
    """A plain-language line of what the system does, today or after, tied to the
    decisions, params and cited lines it rests on. Model text: it states no figure of
    its own (check 8), its condition included."""

    text: Prose
    when: (
        Annotated[
            str,
            StringConstraints(min_length=1, max_length=MAX_WHEN),
            clipping(MAX_WHEN),
        ]
        | None
    ) = None
    """The condition the line applies under, in business words; null for a line that
    always applies (Simulate's "The rule", 21 Nov)."""
    decisions: list[str] = Field(default_factory=list[str])
    params: list[Name] = Field(default_factory=list[Name])
    """The frame's params the line rests on, by name: code checks each is one."""
    cites: list[Cite] = Field(default_factory=list[Cite])


class Logic(Out):
    system: str
    as_is: Code
    to_be: Code
    change: Change
    draft: Draft | None = None
    today: Annotated[list[Line], Field(max_length=6)] = Field(
        default_factory=list[Line]
    )
    after: Annotated[list[Line], Field(max_length=6)] = Field(
        default_factory=list[Line]
    )


class TraceStep(Out):
    """One step of a call's trace (§3): ``node`` is a cited ref, a record field, a
    proposed object or an output; ``uses`` name earlier steps, fields or params."""

    step: PositiveInt
    label: Prose
    node: str
    value: Scalar
    uses: list[int | str] = Field(default_factory=list[int | str])


# -- what a simulation row stores ---------------------------------------------------


class StoredRecord(Out):
    """A record as run, with where it came from (each scenario's provenance)."""

    id: str
    source: RecordSource
    values: Record
    example_id: str | None = None
    """A kept record's ``example`` row (§4), for Remove; null for any other."""
    label: str | None = None
    """A read record's source for "From <label>": the catalog name and the database
    (``Database · erp_demo``), never the host. Kept with the record, so it outlives
    the connection."""
    fallback: str | None = None
    """Why a generated record stands in for a read one (§3a): ``not_mapped``,
    ``map_refused``, ``budget``, ``no_rows`` or a read's refusal (``timeout``…)."""


class Execution(Out):
    """One sandbox call's answer: ``outputs`` and ``trace``, or an ``error``."""

    outputs: Outputs | None = None
    trace: JsonValue = None
    error: str | None = None


class RunCell(Out):
    scenario: str
    system: str
    as_is: Execution
    to_be: Execution
    refused: bool = False
    """Its logic failed check 4 or 8 after the retry: shown as a failure, never a
    vote, a claim's proof or the canonical run's; no trace is kept."""


class Failure(Out):
    """A check that refused (§3) or a call that failed: a finding, never hidden."""

    kind: str
    detail: str
    system: str | None = None
    scenario: str | None = None


class RunLogic(Out):
    logic: Logic
    code_hash: Sha256
    """sha256 of this system's as-is and to-be code."""


class Run(Out):
    """One of the k independent derivations (§4)."""

    model: str
    """The alias, never a provider's model ID."""
    agent_run_id: uuid.UUID | None = None
    ok: bool
    """Every check passed and every call returned the declared outputs; a failure
    whose kind is in ``accept.WAIVED`` doesn't count against it."""
    code_hash: Sha256
    """sha256 over every system's code: what a contract pins."""
    logic: list[RunLogic]
    cells: list[RunCell]
    failures: list[Failure] = Field(default_factory=list[Failure])


def agreement(votes: int) -> Agreement:
    """k of k agreed, at least 2 a majority, else the models disagree."""
    if votes >= K:
        return "agreed"
    return "majority" if votes >= 2 else "disagree"


def code_hash(code: Mapping[str, str | Mapping[str, str]]) -> str:
    """sha256 of the code alone, as canonical JSON: ``{system: {as_is, to_be}}`` for a
    run, or ``{as_is, to_be}`` for one system's logic. What a contract pins."""
    canonical = json.dumps(code, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(canonical.encode()).hexdigest()


class SystemRef(Out):
    id: str
    label: str
    kind: Literal["code", "planning", "database"]
    commit: str
    """The commit read (code) or the model's revision (planning)."""
    sources: list[SourceSlice] = Field(default_factory=list[SourceSlice])
    today: list[Line] = Field(default_factory=list[Line])
    """The canonical run's plain-language lines, with their decisions and cites."""
    after: list[Line] = Field(default_factory=list[Line])
    structure: Literal["agreed", "disagree"] | None = None
    """Whether the runs' to-be read the same proposed objects; null with none."""
    structure_reason: str | None = None
    """Which proposed objects differed between the runs, written by code."""
    links: list[tuple[str, str]] | None = None
    """The index's edges among ``sources`` when the run was stored: ``calls``
    ``(caller, callee)`` for code, ``reads`` ``(reader, read)`` for planning. None on a
    row stored before they were recorded (``core.cr.flow_links.fallback``)."""


class Traces(Out):
    as_is: JsonValue = None
    to_be: JsonValue = None


class Dissent(Out):
    """A run outside the majority (k = 3), or the run not picked (two runs), shown
    beside it."""

    run: int
    """Stored 0-based (a ``runs`` index); the API sends it 1-based
    (``pick_view.api_cells``)."""
    as_is: Outputs | None
    to_be: Outputs | None


class Cell(Out):
    """A scenario-by-system across the runs: two runs' verdict (§12.9), or k = 3's
    agreed (k of k), majority or the models disagree. The outputs and traces are the
    picked run's (k = 3: the majority's, else the canonical run's)."""

    scenario: str
    system: str
    agreement: Agreement
    votes: Annotated[int, Field(ge=0, le=K)] | None = None
    """k = 3: the runs in the largest agreeing group, 0 when none ran; null for two
    runs."""
    picked: int | None = None
    """Two runs: the run whose figures are shown; null on k = 3 rows. **Run indexes
    here are stored 0-based** (``picked``, ``dissent[].run``); the API sends both
    1-based, as ``runs[].n`` (``pick_view.api_cells``)."""
    ran: Annotated[int, Field(ge=0, le=K)] = K
    """The runs whose calls returned ("2 of 3 ran · agree")."""
    waits_for: list[str] = Field(default_factory=list[str])
    """Proposed objects the canonical to-be reads: conformance waits for them (§6)."""
    as_is: Outputs | None
    to_be: Outputs | None
    trace: Traces
    dissent: list[Dissent] = Field(default_factory=list[Dissent])
    differs: list[str] = Field(default_factory=list[str])
    """Two runs: the outputs their figures differ on, as-is or to-be, in declared order
    (``cell_differs``), so a screen shows the output that differs, never the first
    one; empty when they agree, on a single run and on k = 3 rows."""

    @model_validator(mode="after")
    def _agreement_fits_votes(self) -> Self:
        if self.agreement not in K3_AGREEMENT:
            return self
        if self.votes is None:
            msg = f"{self.agreement} needs its votes"
            raise ValueError(msg)
        if self.agreement != agreement(self.votes):
            msg = f"{self.votes} of {K} votes is {agreement(self.votes)}"
            raise ValueError(msg)
        if self.votes > self.ran:
            msg = f"{self.votes} votes from {self.ran} runs that ran"
            raise ValueError(msg)
        return self


class Matrix(Out):
    """The ``cells`` column."""

    systems: list[SystemRef]
    cells: list[Cell]
    sandbox_calls: Annotated[int, Field(ge=0)] = 0
    finding: Finding | None = None
    unswept: list[str] = Field(default_factory=list[str])
    """Params whose alternatives the sweep's cap left out."""

    @model_validator(mode="after")
    def _each_cell_once(self) -> Self:
        seen = Counter((c.scenario, c.system) for c in self.cells)
        twice = sorted(f"{sc} x {sy}" for (sc, sy), n in seen.items() if n > 1)
        if twice:
            msg = f"cells given more than once: {', '.join(twice)}"
            raise ValueError(msg)
        return self
