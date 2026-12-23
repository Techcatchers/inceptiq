"""Simulate's newer shapes (ADR 0012 §3c, §4, §9): the change flow (G9), and Try your
own's and Keep's bodies and answers. The flow is derived on read by ``core.cr.flow``;
every value in it is a sandbox trace value or output, formatted by code."""

from typing import Annotated, Literal

from pydantic import ConfigDict, Field, StringConstraints

from core.agents.protolab.schemas import Cell, Line, Record, ScenarioKind
from core.cr.schemas import Schema

type NodeKind = Literal["request", "data", "logic", "output"]
Title = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=80)
]


class FlowNode(Schema):
    """One box of the flow: what it is, where it lives, its grid place and what the
    change does to it."""

    id: str
    label: str
    """Plain words: the canonical run's trace label for it, or its name."""
    kind: NodeKind
    system_id: str | None
    """The simulation's system it belongs to; null for the request, the record's
    fields, the params and the outputs."""
    system: str
    """Where it lives, in words: ``acme/comp · commission.py``."""
    object: str | None
    """Its name in the app: a function, a field, a line item, a param."""
    shape: str | None
    """``Money (USD)`` for a cents unit, else the type and unit (``Decimal, %``,
    ``boolean, by Customer``); null when unknown."""
    column: int = Field(ge=1, le=4)
    """1 the request and its data, 2 the system logic, 3 the planning objects, 4 what
    changes (the outputs)."""
    row: int = Field(ge=1)
    change: Literal["new", "changed"] | None
    """``new``: proposed structure, or a node today never computes in any scenario;
    ``changed``: its value differs today and after in some scenario, or its system's
    logic changes."""


class FlowEdge(Schema):
    model_config = ConfigDict(frozen=True, extra="forbid", populate_by_name=True)

    source: str = Field(alias="from")
    target: str = Field(alias="to")
    new: bool
    """A path only the change adds: in no as-is trace."""


class FlowStep(Schema):
    node: str
    today: str
    """The as-is run's value at the node, formatted by code; ``Not computed`` when
    today's logic doesn't reach it."""
    after: str


class FlowScenario(Schema):
    scenario: str
    steps: list[FlowStep]
    """In dry-run order, ending at the outputs."""


class RuleSteps(Schema):
    today: list[int]
    """1-based: the system's ``today`` lines whose cites name this row's ref."""
    after: list[int]


class PathRow(Schema):
    """One function (code) or line item (planning) of a system's path, in call (or
    ``reads``) order. Its fields are code's (``core.cr.flow_path``); the formulas are
    text as stored: the system's line item and the picked run's draft."""

    ref: str | None
    """The sent slice's ref; null for a new step."""
    name: str
    file: str | None
    """The function's file path, or the line item's module; null for a new step."""
    lines: Annotated[list[int], Field(min_length=2, max_length=2)] | None
    """``[start, end]`` of the sent slice (code, today's file); null otherwise."""
    depth: int = Field(ge=0)
    called_at: list[int]
    """Where its caller calls it: today's file for a cited function, the draft's
    after-file lines for a new step; empty for an entry or a line item."""
    today: Literal["entry", "called", "absent"]
    after: Literal["same", "changed", "new"]
    changed_at: list[int]
    """The draft's changed lines in it, after-file numbers: an added line's own, and
    for a removed line the after-file line now in its place (a pure deletion)."""
    takes: list[str]
    """Parameters the draft's def line adds (``user_country``)."""
    defined: bool
    """False for a new step: the draft calls it, no sent slice defines it."""
    reads: list[str]
    """A new step's proposed objects: those the system's to-be traces read."""
    rule_steps: RuleSteps
    formula_today: str | None = None
    """Planning only: the line item's formula as sent; null when it has none."""
    formula_after: str | None = None
    """Planning only: the draft's formula, when the draft changes this line item."""


class DraftLands(Schema):
    ref: str
    name: str
    file: str | None
    at: list[int]
    """The draft's changed lines, after-file numbers (code); empty for a formula."""


class SystemPath(Schema):
    """The code path of one system's picked run (ADR 0012 §3c)."""

    system_id: str
    label: str
    kind: Literal["code", "planning"]
    commit: str
    """The commit (code) or the model's revision (planning) the slices were read at."""
    today: list[Line]
    """The rule: the picked run's plain-language lines, as ``rule_steps`` count them."""
    after: list[Line]
    rows: list[PathRow]
    lands: DraftLands | None
    """Where the picked run's draft lands; null when it wrote none."""
    reads: list[str]
    """Proposed objects the system's to-be traces read, in trace order."""


class TraceStepOut(Schema):
    step: int
    label: str
    node: str
    """A proposed field's name reads as its proposed object."""
    value: str
    """Formatted by code (``flow.shown``); no value or an empty text reads ``Not set``.
    A trace's last step takes the unit of the output it returned, so money reads as
    money."""
    uses: list[int | str]


class TraceOutputOut(Schema):
    name: str
    today: str
    after: str
    """``Not computed`` when that half returned no such output."""
    rounded: str | None = Field(default=None, exclude_if=lambda v: v is None)
    """How code rounded ``after`` by the frame's rule, in code's words ("Rounded toward
    zero to 1 decimal place", PROTOLAB 0.7.0); left out with no rule. ``today`` is
    never rounded: it is what today's code returns."""


class FlowTrace(Schema):
    """One scenario's cell for one system, its as-is and to-be traces step by step:
    a node a trace visits twice keeps both steps."""

    scenario: str
    system_id: str
    today: list[TraceStepOut]
    after: list[TraceStepOut]
    outputs: list[TraceOutputOut]


class Flow(Schema):
    """The change flow (§3c, G9): code's view of the picked runs. ``paths`` and
    ``trace`` are The code path and Trace one scenario."""

    # Note: nodes and edges (the canvas) go with the design's API need 6,
    # once Simulate and the Contract page read paths and trace; flow_valid moves then.
    nodes: list[FlowNode]
    edges: list[FlowEdge]
    steps: list[FlowScenario]
    """The old dry run, keyed by node; ``trace`` replaces it once the web switches."""
    paths: list[SystemPath] = Field(default_factory=list[SystemPath])
    trace: list[FlowTrace] = Field(default_factory=list[FlowTrace])


class TryIn(Schema):
    record: Record
    """Untrusted: checked against the simulation's ``record_schema`` (422). An ``id``
    is ignored."""


class TryOut(Schema):
    simulation_id: str
    """The simulation whose code ran: name it when keeping the record."""
    cells: list[Cell]
    """One per system, as the matrix shows a scenario (scenario ``try``): the
    majority's outputs and traces, the votes, the dissent (runs 1-based)."""


class KeepIn(Schema):
    record: Record
    kind: ScenarioKind
    title: Title
    """The person's words, shown as the scenario's title."""
    simulation_id: str
    """The simulation the person tried it on: 409 unless it is still the current."""


class KeptOut(Schema):
    id: str
    """The example's ID, ``kept:<cr id>:<sha256 of the record>``."""
