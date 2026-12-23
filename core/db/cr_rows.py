"""What the change-request repositories return and take (ADR 0004 §2): pydantic models,
never ORM objects. JSON columns stay JSON here; ``core.cr`` parses them into its own
models."""

import uuid
from datetime import datetime
from typing import Literal, Self

from pydantic import AwareDatetime, Field, JsonValue, field_validator, model_validator

from core.db.rows import Row

type Json = dict[str, JsonValue]


class CrRow(Row):
    id: str
    org_id: uuid.UUID
    project_id: uuid.UUID
    title: str
    text: str
    change_type: str | None
    status: str
    status_at: AwareDatetime
    card_version: int
    fingerprint: str | None
    facts: Json
    owner_id: uuid.UUID
    idempotency_key: str | None
    created_at: AwareDatetime
    from_suggestion_id: uuid.UUID | None = None
    auto_route_departments: list[uuid.UUID] = Field(default_factory=list[uuid.UUID])
    auto_route_people: list[uuid.UUID] = Field(default_factory=list[uuid.UUID])
    external_system: str | None = None
    external_key: str | None = None
    external_url: str | None = None
    archived_at: AwareDatetime | None = None
    archived_by: uuid.UUID | None = None
    follows_id: str | None = None
    follows_version: int | None = None


class NewEvent(Row):
    type: str
    actor: str
    from_status: str | None = None
    to_status: str | None = None
    reason: str | None = None
    evidence: list[str] = Field(default_factory=list[str])
    data: Json = Field(default_factory=dict[str, JsonValue])


class EventRow(NewEvent):
    id: int
    cr_id: str
    at: AwareDatetime


class SlotRow(Row):
    slot: str
    state: str
    value: str | None
    label: str
    confidence: float
    sources: list[JsonValue]


class NewQuestion(Row):
    seq: int
    key: str
    scope: Json
    text: str
    detector: str
    why: str
    blocking: bool
    options: list[JsonValue]
    department_id: uuid.UUID | None
    """Whose decision it is; ``None`` is the requester's (ADR 0014 §3)."""
    routed_to: list[uuid.UUID]
    routing_reason: str
    status: str
    asked_at: datetime | None = None
    decision_id: str | None = None
    given_against: Json = Field(default_factory=dict[str, JsonValue])
    assignee_id: uuid.UUID | None = None
    """The department member a sign-off person assigned it to (ADR 0014 §3)."""


class QuestionRow(NewQuestion):
    id: str
    cr_id: str


class AnswerRow(Row):
    id: uuid.UUID
    question_id: str
    person_id: uuid.UUID
    option_id: str | None
    other_text: str | None
    card_version: int
    at: AwareDatetime


class NewDecision(Row):
    key: str
    scope: Json
    value: str
    department_id: uuid.UUID | None
    """Whose decision it is; ``None`` is the requester's (ADR 0014 §1)."""
    decided_by: uuid.UUID | None
    rules: Json | None = None
    cr_id: str | None = None
    given_against: Json = Field(default_factory=dict[str, JsonValue])
    valid_until: datetime | None = None
    status: str = "confirmed"
    """``stated``: the requester's answer for a department, in force for its CR only
    until approved (ADR 0010 §3)."""


class DecisionRow(NewDecision):
    id: str
    decided_at: AwareDatetime
    valid_from: AwareDatetime | None
    superseded_by: str | None


class DecisionEventRow(Row):
    """An admin's retire or supersede (ADR 0017 §5): insert only."""

    id: int
    decision_id: str
    type: str
    actor: uuid.UUID
    reason: str
    data: Json
    at: AwareDatetime


class NewRisk(Row):
    fingerprint: str
    phase: str
    impact: int
    likelihood: int
    level: str
    drivers: list[JsonValue]
    floors: list[JsonValue]
    unmeasured: list[str]
    duration_estimate: str


class RiskRow(NewRisk):
    cr_id: str
    at: AwareDatetime


class AgentRunRow(Row):
    id: uuid.UUID
    cr_id: str | None
    agent: str
    version: str
    model: str
    prompt_hash: str | None
    tokens_in: int
    tokens_out: int
    cost_microusd: int
    trace_id: str | None
    started_at: AwareDatetime
    ended_at: AwareDatetime | None
    outcome: str | None
    error_kind: str | None
    project_id: uuid.UUID | None = None
    """Set on a run with no CR (the Suggester's, ADR 0009 §5)."""
    purpose: str | None = None
    run: int | None = None
    tries: int = 1
    refusals: int = 0
    refused: list[str] | None = None
    """Why its replies were refused (migration 0029): admins only, never logged."""
    timed: bool = True
    """False when ``ended_at`` isn't the call's own end: PROTOLAB before 0.7.0 wrote
    every call's at the job's end (migration 0028)."""


MAX_REFUSED = 20
"""Problems kept on one ``agent_run`` row."""
MAX_REFUSED_CHARS = 2_000


class RunResult(Row):
    """How a run ended: ``outcome`` is ``ok``, ``schema_invalid`` or ``error``."""

    outcome: str
    error_kind: str | None = None
    prompt_hash: str | None = None
    tokens_in: int = 0
    tokens_out: int = 0
    cost_microusd: int = 0
    trace_id: str | None = None
    ended_at: datetime | None = None
    """When the model call returned, for a run recorded later (PROTOLAB's, the
    Explorer's); ``None`` stamps the row when it is written."""
    purpose: str | None = None
    """What the call was for: ``read``, ``title``, ``link``, ``explore``, ``match``,
    ``suggest``; PROTOLAB's ``frame``, ``cases``, ``logic``, ``evaluate``."""
    run: int | None = None
    """PROTOLAB's run (1 or 2; 1 to 3 at k = 3), for a frame, cases or logic call."""
    tries: int = 1
    """The Router's tries for the call (``llm.Meter.tries``)."""
    refusals: int = 0
    """Replies our checks refused and asked again (``llm.Meter.refusals``)."""
    refused: list[str] | None = None
    """Why each reply was refused, the last one's too (``llm.Meter.problems``): it
    can quote the reply, so admins only, never logged. Capped once, here, for the row
    however its calls were merged: the last ``MAX_REFUSED``, each ``MAX_REFUSED_CHARS``
    at most."""

    @field_validator("refused")
    @classmethod
    def _capped(cls, value: list[str] | None) -> list[str] | None:
        if not value:
            return None
        return [p[:MAX_REFUSED_CHARS] for p in value[-MAX_REFUSED:]]


class ExampleRow(Row):
    id: str
    project_id: uuid.UUID
    kind: str
    title: str
    inputs: Json
    readings: list[JsonValue]
    exercises: list[str]
    source: str
    cr_id: str | None = None
    """Null for a project-wide (seeded) example."""


class ExplorationRow(Row):
    """One run of the explore stage (ADR 0007 §4). ``systems`` and ``impact`` stay JSON
    here; ``core.cr`` parses them."""

    id: int
    cr_id: str
    started_at: AwareDatetime
    ended_at: AwareDatetime | None
    outcome: str | None
    error_kind: str | None
    systems: list[JsonValue]
    impact: list[JsonValue] | None
    agent_run_id: uuid.UUID | None
    notes: list[JsonValue] | None
    link: dict[str, JsonValue] | None = None
    baselines: list[JsonValue] = Field(default_factory=list[JsonValue])


class NewSuggestion(Row):
    """A suggestion that passed the grounding check (ADR 0009 §4); ``cites`` are
    ``{ref, kind, label, parent}``."""

    text: str
    change_type: str
    why: str
    cites: list[Json]


class SuggestionRow(NewSuggestion):
    id: uuid.UUID
    created_at: AwareDatetime


class NewSimulation(Row):
    """A PROTOLAB run to store (ADR 0012 §7). The JSON columns stay JSON here:
    ``core.agents.protolab.schemas`` types them, and ``core.cr`` parses them."""

    fingerprint: str
    basis: str | None = None
    """The fingerprint without kept records (ADR 0012 §4): a simulation whose basis
    is the CR's is re-run on the new record set with no model call."""
    outcome: str | None = None
    """Null while it runs; then ``ok``, ``schema_invalid`` or ``error``."""
    error_kind: str | None = None
    ended_at: AwareDatetime | None = None
    frame: Json | None = None
    records: list[JsonValue] = Field(default_factory=list[JsonValue])
    record_source: str = "generated"
    runs: list[JsonValue] = Field(default_factory=list[JsonValue])
    cells: Json | None = None
    canonical: int | None = None
    guessed: list[JsonValue] = Field(default_factory=list[JsonValue])
    agent_run_ids: list[uuid.UUID] = Field(default_factory=list[uuid.UUID])
    refusals: list[str] | None = None
    """The frame's last problems when it was refused twice; null otherwise."""
    cases: Json | None = None
    evaluation: Json | None = None
    picks: list[JsonValue] | None = None
    """``[Pick]`` (ADR 0012 §12.7); null on rows before 0018, whose ``canonical``
    stands for every system."""
    baselines: list[JsonValue] = Field(default_factory=list[JsonValue])
    """ADR 0015 §3's snapshot, written at each full simulation."""
    interim: Json | None = None
    """The provisional view while the evaluator scores (ADR 0012 §12.15): read only
    through ``core.cr.sim_phase``."""

    @model_validator(mode="after")
    def _canonical_is_a_run(self) -> Self:
        if self.canonical is not None and not 0 <= self.canonical < len(self.runs):
            msg = f"canonical run {self.canonical} isn't one of the {len(self.runs)}"
            raise ValueError(msg)
        return self


class SimulationRow(NewSimulation):
    id: str
    """``SIM-0001``."""
    org_id: uuid.UUID
    cr_id: str
    started_at: AwareDatetime


class SimulationStep(Row):
    """A simulation as the Timeline reads it: no frame, records or cells."""

    id: str
    started_at: AwareDatetime
    ended_at: AwareDatetime | None
    outcome: str | None
    error_kind: str | None
    agent_run_ids: list[uuid.UUID]


class FrozenFloor(Row):
    """A fired floor whose area matched no department, as frozen at build."""

    floor: str
    area: str
    verdict: Literal["none", "ambiguous"]


class NewContract(Row):
    """A contract version to build (ADR 0012 §4): pinned to its simulation and the
    canonical run's code hash."""

    fingerprint: str
    simulation_id: str
    code_hash: str
    behaviour: Json
    params: list[JsonValue] = Field(default_factory=list[JsonValue])
    decisions: list[JsonValue] = Field(default_factory=list[JsonValue])
    drafts: list[JsonValue] = Field(default_factory=list[JsonValue])
    proposed: list[JsonValue] = Field(default_factory=list[JsonValue])
    systems: list[JsonValue] = Field(default_factory=list[JsonValue])
    untouched: list[JsonValue] = Field(default_factory=list[JsonValue])
    inherits: list[JsonValue] = Field(default_factory=list[JsonValue])
    """ADR 0015 §5; written at build."""
    signer_departments: list[uuid.UUID] = Field(default_factory=list[uuid.UUID])
    signer_people: list[uuid.UUID] = Field(default_factory=list[uuid.UUID])
    approved_alone: bool = False
    approved_alone_level: str | None = None
    unmatched_floors: list[FrozenFloor] = Field(default_factory=list[FrozenFloor])
    """ADR 0014 §4: frozen at build with the version, as the build's risk and the
    Matcher's picks saw them, so an old version's text never changes."""


class ContractRow(NewContract):
    cr_id: str
    version: int
    org_id: uuid.UUID
    status: str
    """``in_sign_off``, ``signed`` or ``superseded``."""
    conformance: Json | None
    conformance_at: AwareDatetime | None
    created_at: AwareDatetime
    signed_at: AwareDatetime | None


class MapNode(Row):
    """A non-test code file or one of its classes, functions and methods, as LOGIQ's
    Linker's repo map reads it (ADR 0016 §1): names, signatures and docstrings, never
    a body. ``ref`` is ``<path>#<qualified_name>`` for a symbol, None for a file."""

    path: str
    ref: str | None
    symbol_kind: str | None
    signature: str | None
    docstring: str | None


class ClosedContract(Row):
    """A closed contract version of the project (ADR 0015 §3), only the columns
    ``core.cr.coverage``, sign-off and the views read, with its CR's title and the CR
    that CR follows."""

    cr_id: str
    version: int
    simulation_id: str
    signed_at: AwareDatetime
    systems: list[JsonValue]
    inherits: list[JsonValue]
    approved_alone: bool
    signer_departments: list[uuid.UUID]
    signer_people: list[uuid.UUID]
    title: str
    follows_id: str | None


class NoticeStateRow(Row):
    """One person's state for one follow-up notice (ADR 0015 §13)."""

    event_id: int
    seen_at: AwareDatetime | None
    dismissed_at: AwareDatetime | None
