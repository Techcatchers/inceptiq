"""The CR page's tab read models (ADR 0004 §7): Conversation, People, Risk, Timeline,
the inbox (screen 6), the questions and Simulate's behaviour. Split from
``schemas.py``, which keeps the shared pieces and the CR itself.

Money is integer cents and rates basis points; times are timezone-aware UTC. No field
holds a figure a model wrote: every number comes from code."""

import uuid
from typing import Annotated, Literal

from pydantic import AwareDatetime, Field

from core.agents.protolab.schemas import Scalar
from core.cr.contract_schemas import ExcludedScenario, Outcome
from core.cr.decision_schemas import AnswerOut, DecisionOut
from core.cr.schemas import (
    Actor,
    Approval,
    CodeRef,
    Consequence,
    CrId,
    DepartmentRef,
    EventType,
    Fingerprint,
    PersonRef,
    QuestionId,
    QuestionStatus,
    Schema,
)
from core.engine.schemas import Payout, Rules
from core.lifecycle.machine import Status
from core.risk.rubric import Factor, Label, Phase

# -- questions ----------------------------------------------------------------------


class PricedCase(Schema):
    """One case a close call's runs read differently: this run's figure on it."""

    scenario: str
    output: str
    figure: Scalar
    unit: str | None
    to_be: bool
    """The after-change figure; false when only today's figures differ there."""


class Priced(Schema):
    """What one option does, from the current simulation's runs (ADR 0012 §8.7): each
    run's to-be code rerun with the option's value. Stored on the option as ``priced``
    when a run finishes; code computes every number here."""

    figure: Scalar
    """The priced output on the hero scenario (the first normal one), first system,
    canonical run."""
    unit: str | None
    """The output's unit, as the frame declares it (``USD cents``)."""
    spread: int | float | None
    """The figure's max less its min across the k runs; null when it isn't a number."""
    changed_share: Annotated[float, Field(ge=0, le=1)]
    """The share of the simulation's records whose outcome changes between the
    question's options: the rank."""
    relative_spread: Annotated[float, Field(ge=0, le=1)]
    """The options' figures' max less min over ``max(|baseline|, 1)``, at most 1: the
    rank's tie-break."""
    simulation_id: str
    fingerprint: Fingerprint
    """The CR's fingerprint the simulation ran at: another one hides it."""
    cases: list[PricedCase] = Field(default=[], max_length=3)  # pydantic copies it
    """A close call's reading (§12.8): this run's figure on each case the two runs
    read differently, in the frame's order, at most 3; empty on every other option."""
    differ: int | None = Field(default=None, ge=0)
    """A close call's: how many cases the two runs read differently; else null."""
    of: int | None = Field(default=None, ge=0)
    """A close call's: how many cases both runs ran for the system; else null."""


class OptionOut(Schema):
    id: str
    label: str | None
    """A close call's ("Run 1's reading", ADR 0012 §12.8): its row's name, above
    ``text`` (the run's after lines). Null for every other question's options."""
    text: str
    detail: str | None = None
    """LOGIQ's one or two sentences on what picking it means (0.12.0); null on a
    question asked before, or one code wrote."""
    consequence: Consequence | None
    """The engine's, on a seeded project: null when the option sets no rule or the
    project has no examples."""
    priced: Priced | None
    """The simulation's (ADR 0012 §8.7): null before a run priced it, or when its
    figures are from an earlier version."""


class QuestionOut(Schema):
    id: QuestionId
    label: str
    """``D4``: what the screens call it."""
    key: str
    text: str
    why: str
    blocking: bool
    status: QuestionStatus
    department: DepartmentRef | None
    """Whose decision it is; null is the requester's own (ADR 0014 §3)."""
    assignee: PersonRef | None
    """The department member a sign-off person assigned it to."""
    assigned_by: PersonRef | None
    """Who assigned it last: "Priya assigned this to you"; null when never assigned."""
    assigned_at: AwareDatetime | None
    """When it was assigned last; null when never assigned."""
    routing_reason: str
    routed_to: list[PersonRef]
    asked_at: AwareDatetime | None
    options: list[OptionOut]
    """Never lists "Other": the web always offers it."""
    my_answer: AnswerOut | None
    answers: list[AnswerOut]
    """Every current answer, so the owner can settle a dispute."""
    decision: DecisionOut | None
    code: CodeRef | None
    """Set when LOGIQ raised it from reading the code."""
    can_ask_department: bool
    """The caller may Ask a department or tag one now: they own the CR, and it waits on
    them or on a department that hasn't answered (ADR 0010 §2)."""
    mentionable: bool
    """The caller (the CR's owner) mentioning its department in a reply asks it: it
    waits on them, it is a department's, and they don't sign off for it."""
    can_assign: bool
    """The caller signs off for its department in the project and it still waits: they
    may assign it to a member of the department (``POST …/assign``)."""
    rank: Annotated[float, Field(ge=0, le=1)]
    """The share of the simulation's records the options change (ADR 0012 §8.7): For you
    asks the highest first. 0 before a run, so ``seq`` breaks the tie."""
    consequence_unit: str | None
    """The unit of the options' current ``priced`` figures; null with none."""
    consequences_stale: bool
    """Figures from an earlier version: an option was priced at another fingerprint and
    none is priced at this one."""


# -- Conversation, People, Risk, Timeline --------------------------------------------


class SlotOut(Schema):
    slot: str
    state: Literal["filled", "missing", "vague"]
    value: str | None
    label: Literal["observed", "stated", "inferred", "confirmed"]
    confidence: Annotated[float, Field(ge=0, le=1)]
    sources: list[str]
    """Quotes from the request text."""


class AnsweredLine(Schema):
    label: str
    text: str
    by: PersonRef
    at: AwareDatetime


class MentionOut(Schema):
    """One department or person a reply mentioned (ADR 0014 §5), and what that asked."""

    department: DepartmentRef | None
    person: PersonRef | None
    roles: list[str]
    """A mention from before ADR 0014: every role of the department; empty since."""
    asked: list[str]
    """The labels (``D1``) of the questions the mention sent or assigned; empty when it
    asked nothing, and they got a For you card instead."""


class Entry(Schema):
    id: int
    type: EventType
    at: AwareDatetime
    actor: Actor
    status: Status | None
    """The status the entry moved the CR to, for its chip."""
    text: str
    understood: str | None
    cant_tell: list[str]
    slots: list[SlotOut]
    questions: list[QuestionOut]
    answers: list[AnsweredLine]
    """A round of answers, shown as one entry."""
    mentions: list[MentionOut]
    """The departments a reply mentioned (ADR 0010 §2); empty otherwise."""
    source_system: str | None
    """The plugin the text came from (ADR 0011 §6): a ticket's request, or its owner's
    edit or comment; null for text written here. The web names the system."""
    read: bool | None
    """Whether LOGIQ reads this text, on the request and on every reply of the
    requirement owner, typed here or from a ticket: false for an owner reply stored but
    not re-read under ADR 0008's rules (past the statuses that re-read, or past the
    re-read cap), shown "stored, not re-read". Null for anyone else's reply (LOGIQ never
    reads it) and for any other entry."""


class PersonOnCr(Schema):
    """One RACI entry (ADR 0014 §6's ``Involvement``)."""

    person: PersonRef | None
    """Null for a department nobody in the project is in."""
    kind: Literal["requirement-owner", "code-owner", "department", "tagged"]
    department: DepartmentRef | None
    """The department of a ``department`` entry; null otherwise."""
    signs_off: bool
    """The person signs off for ``department`` in the project."""
    raci: Literal[
        "responsible", "accountable", "consulted", "by_policy", "not_involved"
    ]
    """``by_policy``: a department a fired risk floor brought in."""
    reason: str
    signs: bool
    """The person can sign the contract: a sign-off person of an involved department,
    or a tagged person."""
    involved: bool
    signs_contract: int | None
    """The current contract's version when this department or tagged person is one of
    its signers: "Signs contract v3"; null before a contract, or otherwise."""


class Driver(Schema):
    factor: Factor
    score: Annotated[int, Field(ge=1, le=5)]
    evidence: str


class Floor(Schema):
    floor: str
    """``financial_reporting``, ``employee_pay``, a change type, …"""
    at_least: Label
    reason: str
    area: str | None = None
    """The floor's area (ADR 0014 §4): it brings in the department LOGIQ's Matcher
    picked; null for a change-type floor, and on a risk row from before ADR 0014."""


class RiskOut(Schema):
    level: Annotated[int, Field(ge=1, le=5)]
    label: Label
    phase: Phase
    impact: Annotated[int, Field(ge=1, le=5)]
    likelihood: Annotated[int, Field(ge=1, le=5)]
    score: Annotated[int, Field(ge=1, le=25)]
    drivers: Annotated[list[Driver], Field(max_length=3)]
    floors: list[Floor]
    unmeasured: list[Factor]
    duration_estimate: str
    at: AwareDatetime


class EventOut(Schema):
    id: int
    type: EventType
    at: AwareDatetime
    actor: Actor
    reason: str | None
    evidence: list[str]
    from_status: Status | None
    to_status: Status | None
    roles: list[str] | None
    """A ``department_asked`` from before ADR 0014: every role of the department asked;
    ``contract_signed``: the role signed as; null otherwise."""
    department: DepartmentRef | None
    """``department_asked`` and ``question_assigned``: the department; null otherwise,
    and on old events (their ``reason`` says it)."""
    person: PersonRef | None
    """``department_asked`` for a person, and ``question_assigned``: the person."""
    version: int | None
    """The contract events' version (``contract_built``, ``contract_signed``,
    ``contract_superseded``, ``conformance_run``); null otherwise."""
    question_label: str | None
    """``department_asked`` and reminders: the question's label (``D1``); null
    otherwise."""


# -- the inbox: the bell and screen 6 ------------------------------------------------


class InboxItem(Schema):
    can_answer: bool
    """False for a question of the caller's department they can see but not answer
    yet: they don't sign off for it, and it isn't assigned to them (ADR 0014 §3)."""
    cr_id: CrId
    project_id: uuid.UUID
    """The CR's project: the bell lists the current project's."""
    cr_title: str
    cr_text: str
    raised_by: PersonRef
    raised_at: AwareDatetime
    question: QuestionOut


# -- Simulate's behaviour ------------------------------------------------------------


class DecisionLine(Schema):
    label: str
    key: str
    decision: DecisionOut


class BehaviourOut(Schema):
    """The behaviour the decisions add up to, run on the CR's hero example."""

    kind: Literal["engine"] = "engine"
    fingerprint: Fingerprint
    statement: str | None
    """PROTOLAB's plain-words statement; null until PROTOLAB runs."""
    rules: Rules
    """Reading A with every priced decision's rule applied."""
    example_id: str
    payout: Payout | None
    """Null while ``unpriced`` names anything: no figure on a guess."""
    unpriced: list[str]
    """Decisions answered in the person's own words ("Other"): they set no engine rule,
    so the behaviour can't be priced or approved until they're restated."""
    reading_id: str | None
    """The hero example's reading the engine pays exactly the same as the behaviour
    (B for CR-1042), so the screen can mark it "Approved"; null when none does."""
    decisions: list[DecisionLine]
    approval: Approval | None
    """The requirement owner's approval of this fingerprint. The contract's three
    signatures come later, on the Contract page."""


class SimulatedBehaviourOut(Schema):
    """The behaviour on a CR with no examples (ADR 0012 §8.7): the current ``ok``
    simulation's statement and to-be outcomes. Every figure is a sandbox output."""

    kind: Literal["simulation"] = "simulation"
    fingerprint: Fingerprint
    simulation_id: str
    statement: str
    outcomes: list[Outcome]
    """Each scenario's to-be outputs: the first system's, canonical run."""
    excluded: list[ExcludedScenario]
    """Scenarios the runs disagree on, or with no output: shown, never approved."""
    decisions: list[DecisionLine]
    approval: Approval | None
