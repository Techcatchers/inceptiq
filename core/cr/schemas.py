"""The change request's read models and request bodies (ADR 0004 §7): the CR page, its
tabs and Simulate, Home's Recent and the inbox, as ``views.py`` builds them. Money is
integer cents and rates basis points; times are timezone-aware UTC. No field holds a
figure a model wrote: every number comes from code."""

import uuid
from typing import Annotated, Literal

from pydantic import (
    AfterValidator,
    AwareDatetime,
    BaseModel,
    ConfigDict,
    Field,
    NonNegativeInt,
    StringConstraints,
    field_validator,
    model_validator,
)

from core.cr.lineage_schemas import CrLineage
from core.cr.schema_base import CrId, PersonRef, TicketIn
from core.engine.schemas import Step
from core.lifecycle.machine import Status
from core.risk.rubric import ChangeType, Label, Phase

QUESTION_ID = r"^Q-\d{4,}-\d{2,}$"
QuestionId = Annotated[str, StringConstraints(pattern=QUESTION_ID)]
Fingerprint = Annotated[str, StringConstraints(pattern=r"^[0-9a-f]{64}$")]
"""sha256, hex; the screens show its first 7 characters."""
Text = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=10_000)
]

type QuestionStatus = Literal[
    "drafted",
    "reused",
    "reconfirm",
    "new",
    "routed",
    "asked",
    "proposed",
    "answered",
    "disputed",
    "stated",
    "confirmed",
    "superseded",
    "expired",
]
"""``proposed``: with the requester, a department suggested in ``department``;
``stated``: the requester answered for a department not yet approving (ADR 0010)."""
type EventType = Literal[
    "status_changed",
    "message",
    "finding",
    "run_failed",
    "reminded",
    "reroute_suggested",
    "behaviour_approved",
    "explored",
    "run_cancelled",
    "edited",
    "department_asked",
    "question_assigned",
    "contract_built",
    "contract_signed",
    "contract_superseded",
    "conformance_run",
    "record_kept",
    "record_removed",
    "archived",
    "unarchived",
    "followed_up",
    "contract_replaced",
]
type Unavailable = Literal["no_code_graph"] | None
"""Why a tab or a role can't be shown yet; null once it can."""
type ImpactUnavailable = (
    Literal["not_explored", "exploring", "no_code_connection", "read_failed"] | None
)
"""Why Impact or Responsible can't be shown yet (ADR 0007 §6); null once it can."""


class Schema(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


# -- request bodies -----------------------------------------------------------------


MAX_MENTIONS = 3
"""A reply's, or the composer's, departments and people (ADR 0010 §2)."""


class CrIn(Schema):
    text: Text
    """The request, in the requester's words."""
    ticket: TicketIn | None = None
    """Attach (ADR 0004 §10 row 13, amended 26 Nov 2026): the ticket it came from. The
    text stays the requester's own, and the CR links back by ``(project, system, key)``
    as a synced ticket's does, so that ticket's next sync finds this CR instead of
    opening a second one. A ticket the project hasn't synced is a 422."""
    from_suggestion: uuid.UUID | None = None
    """The starter suggestion it began from, even if rewritten (ADR 0009 §6)."""
    follows: CrId | None = None
    """Change this (ADR 0015 §2): the approved CR of this project it changes."""
    auto_route_departments: list[uuid.UUID] = []
    """The composer's "Send questions straight to": these departments' rule questions
    are asked of their sign-off people without the requester's say-so (ADR 0010 §4, ADR
    0014 §3). Empty, the default, proposes them instead. Duplicates are dropped; a
    department that isn't the org's is a 422."""
    auto_route_people: list[uuid.UUID] = []
    """The people the composer @mentions: each is tagged on the CR, and a rule question
    of a department they're in goes straight to them. Duplicates are dropped, the
    requester's own ID is ignored, and someone who isn't one of the project's business
    users is a 422, as is more than ``MAX_MENTIONS`` departments and people in all
(counted without the requester: the route checks both)."""

    @field_validator("auto_route_departments", "auto_route_people")
    @classmethod
    def _once(cls, ids: list[uuid.UUID]) -> list[uuid.UUID]:
        return list(dict.fromkeys(ids))


class MessageIn(Schema):
    text: Text


class AskIn(Schema):
    """A department or a person (ADR 0014 §5): exactly one, picked from the project's
    departments and business users, never parsed from text."""

    department_id: uuid.UUID | None = None
    person_id: uuid.UUID | None = None

    @model_validator(mode="after")
    def _one(self) -> AskIn:
        if (self.department_id is None) == (self.person_id is None):
            msg = "give exactly one of department_id and person_id"
            raise ValueError(msg)
        return self


class MentionIn(AskIn):
    """One @mention in a reply: a department or a person."""


def _apart(mentions: list[MentionIn]) -> list[MentionIn]:
    picked = [m.department_id or m.person_id for m in mentions]
    if len(set(picked)) != len(picked):
        msg = "mention each department or person once"
        raise ValueError(msg)
    return mentions


class AssignIn(Schema):
    """A sign-off person hands their department's question to a member (ADR 0014 §3)."""

    person_id: uuid.UUID


class ReplyIn(Schema):
    """A Conversation reply; ``mentions`` are the departments and people the requester
    @mentioned (at most 3), picked from a list and never parsed from the text (ADR 0010
    §2, ADR 0014 §5)."""

    text: Text
    mentions: Annotated[
        list[MentionIn], Field(max_length=MAX_MENTIONS), AfterValidator(_apart)
    ] = []


class CrEditIn(Schema):
    """The request's new wording; the same text runs it again as written."""

    text: Text


class AnswerIn(Schema):
    """Exactly one of an option or the answerer's own words."""

    option_id: str | None = None
    other_text: Text | None = None

    @model_validator(mode="after")
    def _one(self) -> AnswerIn:
        if (self.option_id is None) == (self.other_text is None):
            msg = "give exactly one of option_id and other_text"
            raise ValueError(msg)
        return self


class ApprovalIn(Schema):
    fingerprint: Fingerprint
    """The version the approver saw. A different current one answers 409."""
    simulation_id: str | None = None
    """The simulation the approver saw, on a CR with no examples (ADR 0012 §8.2): a
    different current one answers 409. Unused on a seeded project's engine path."""


# -- shared pieces ------------------------------------------------------------------


class DepartmentRef(Schema):
    id: uuid.UUID
    name: str


class Actor(Schema):
    kind: Literal["person", "agent"]
    id: str
    """A person's ID, or an agent such as ``agent:LOGIQ@0.2.0``."""
    name: str
    role: str | None
    """The person's role on this CR (``requirement owner``), or the agent's version."""


class RiskBadge(Schema):
    level: Annotated[int, Field(ge=1, le=5)]
    label: Label
    phase: Phase


class Accepted(Schema):
    """202: the work is queued; poll ``get_cr`` while ``run.state`` is ``running``."""

    id: CrId
    status: Status


# -- questions ----------------------------------------------------------------------


class Consequence(Schema):
    """What an option pays on one of the project's examples, from the engine."""

    example_id: str
    basis_cents: NonNegativeInt
    rate_bp: NonNegativeInt
    payout_cents: NonNegativeInt
    steps: list[Step]
    """The engine's working, so the option's figure reconciles on screen."""


class CodeRef(Schema):
    """Where in the code a question came from: ``path`` L42-L44, or the file alone
    (``lines`` empty) for an author question, since no blame is kept."""

    path: str
    lines: Annotated[list[int], Field(max_length=5)]
    url: str | None
    """The lines in the code system at the commit read; null when the plugin can't
    link them."""


# -- the CR's stage (``core.cr.stage``) ----------------------------

type StageStep = Literal["understand", "simulate", "approve", "contract"]
type StageState = Literal["running", "action", "waiting", "done", "failed", "stopped"]
type StageAgent = Literal["LOGIQ", "PROTOLAB", "PACTIQ"]
type ActionKind = Literal[
    "open", "retry", "run_again", "rerun_simulation", "edit", "stop", "unarchive"
]
type ActionTab = Literal["foryou", "simulate", "contract"]
"""``contract`` is the Contract page, not the tab."""
type StageMark = Literal[
    "turn",
    "running",
    "waiting",
    "failed",
    "stopped_run",
    "closed",
    "rejected",
    "done",
    "unheld",
]
"""The now row's icon: ``stopped_run`` a LOGIQ run someone stopped (circle-stop),
``closed`` archived, withdrawn or replaced (circle-minus), ``rejected`` (circle-x),
``unheld`` a simulation that finished but didn't hold, yours to run again (triangle-alert
in warning, "didn't hold")."""


class StageAction(Schema):
    label: str
    """The button's words, in full: "Approve the behaviour", "Answer 2 questions", "Sign
    contract v2", "Open contract v2", "Try again". Never an ellipsis."""
    kind: ActionKind
    tab: ActionTab | None
    """Where the step is committed: with kind ``open``, and with ``rerun_simulation``
    when Simulate shows its own Run again (a simulation that didn't hold). The web makes
    a primary secondary when this is the tab on screen, and leaves out a non-primary
    ``open`` one there."""
    at: str | None
    """The anchor there: ``approve``, ``sign``, ``question:<QuestionId>``, ``nologic``;
    null for the top of the tab."""
    contract_version: int | None
    """With tab ``contract``."""
    primary: bool
    """It's the caller's own step. False is a quiet look (ghost), or secondary when the
    stage is done."""


class StageStepOut(Schema):
    key: StageStep
    state: Literal["done", "current", "ahead"]


class WaitsOn(Schema):
    """Whom the stage waits on, so a filter never reads ``label``."""

    kind: Literal["you", "agent", "department", "person"]
    id: uuid.UUID | None
    """A department's or person's ID; null for ``you`` and an agent."""
    name: str
    """The agent's, department's or person's name; "you" for the caller."""


class CrStage(Schema):
    step: StageStep
    """The current step. On a stopped stage: the step it stopped at."""
    state: StageState
    label: str
    """The now row's line, in the caller's terms ("you" for the caller)."""
    mark: StageMark
    """The icon, so the web never reads ``label`` to pick one."""
    detail: str | None
    """One meta line, never a time, and never ending with ``since_lead``."""
    since: AwareDatetime | None
    """Running: the start (the web's elapsed timer). Otherwise: when this state began."""
    since_lead: str | None
    """The words before the time, when the time ends the meta line: "asked", "sent",
    "finished", "Aisha was asked" → "<detail> · asked 3 hours ago". Null: the time
    leads the line ("2 days ago · <detail>"), or, running, it's the timer; null too
    when there is no ``since``."""
    agent: StageAgent | None
    action: StageAction | None
    secondary: StageAction | None
    """Only Edit request beside Try again, Run again as written beside Edit request
    (or the other way round), or PROTOLAB's Re-run (``rerun_simulation``) beside
    Approve the behaviour."""
    steps: list[StageStepOut]
    """Always four, in order: done before ``step``, current at it, ahead after."""
    waiting_on: list[WaitsOn] = []
    """``you`` on the caller's turn, the agent while one runs, else the departments
    and people a waiting row names; empty when nothing waits on anyone."""


# -- the CR (Home's Recent and Requests' rows are ``list_schemas``) ------------------


class Counts(Schema):
    questions: NonNegativeInt
    answered: NonNegativeInt
    needs_you: NonNegativeInt
    """The For you tab's badge."""


class Stamp(Schema):
    """Who did it, and when: "Cancelled by Sofia at 10:31", "Archived by Sofia"."""

    by: PersonRef
    at: AwareDatetime


class Run(Schema):
    stage: Literal["understand", "explore"]
    """The last stage that ran, or ``understand`` before any."""
    state: Literal["idle", "running", "failed", "cancelled"]
    """``cancelled``: the owner or an admin stopped it (``error_kind`` is
    ``cancelled_by_user``)."""
    error_kind: str | None
    started_at: AwareDatetime | None
    """When the stage started: the elapsed timer while running, and "after 0:58" on a
    cancelled run; null otherwise."""
    cancelled: Stamp | None
    """Set while ``state`` is ``cancelled``."""
    edited: Stamp | None
    """The request's latest edit, if it was ever edited."""
    edit_locked_at: AwareDatetime | None
    """When approvals began (the first behaviour approval, or the first move to
    ``awaiting_approvals``); from then on only the same text is accepted. Never lifts."""
    can_cancel: bool
    """The caller may stop it: it is running, and they own the CR or are an admin."""
    can_edit: bool
    """The caller may change the request's text: after a cancel or a failed run, owner
    or admin, and not ``edit_locked_at``."""
    can_run_again: bool
    """The caller may run a cancelled CR again as written (from ``understanding``),
    owner or admin, locked or not. A failed run offers Retry instead. All three are
    false while the CR is archived."""
    rereading: bool
    """LOGIQ is reading the request again after its owner replied (ADR 0008 §1): the
    run reads the reply, not the request from the start. Was the web's
    ``isRereading``."""


class Availability(Schema):
    impact: ImpactUnavailable
    change: Unavailable
    responsible: ImpactUnavailable


class Approval(Schema):
    by: PersonRef
    at: AwareDatetime
    fingerprint: Fingerprint
    simulation_id: str | None
    """The simulation approved, on a CR with no examples (ADR 0012 §8.2)."""


class Unapproved(Schema):
    """A rule the requester stated that its department hasn't approved: the contract
    can't be final while one is outstanding (ADR 0010 §3)."""

    question_id: QuestionId
    label: str
    department: DepartmentRef | None
    asked: list[PersonRef]
    """Empty until the request is clear, or while nobody signs off for the
    department."""
    asked_at: AwareDatetime | None


class UnmatchedFloor(Schema):
    floor: str
    area: str
    verdict: Literal["none", "ambiguous"]


class ApprovedAlone(Schema):
    """The current contract closed, or closes, on the requester's approval alone: "no
    department was involved" (ADR 0014 §4), as frozen at build."""

    level: Label
    unmatched_floors: list[UnmatchedFloor]
    """Each fired floor whose area matched no department of the project."""


class ExternalOut(Schema):
    """The ticket a CR came from (ADR 0011 §5)."""

    system: str
    """The plugin's ID; the web names the system."""
    key: str
    url: str


class CrOut(CrLineage):
    id: CrId
    project_id: uuid.UUID
    title: str
    text: str
    """The full request, as last edited."""
    owner: PersonRef
    created_at: AwareDatetime
    status: Status
    status_at: AwareDatetime
    change_type: ChangeType | None
    """LOGIQ's reading of the change type: payout changes show Simulate, code-only
    changes show Change. Null until LOGIQ has run."""
    card_version: NonNegativeInt
    fingerprint: Fingerprint | None
    risk: RiskBadge | None
    counts: Counts
    run: Run
    unavailable: Availability
    behaviour_approval: Approval | None
    """Set once the requirement owner approves the behaviour on Simulate."""
    auto_route_departments: list[DepartmentRef]
    """The departments whose rule questions go straight to their sign-off people; fixed
    at creation."""
    auto_route_people: list[PersonRef]
    """The people the composer mentioned, tagged on the CR; their departments' rule
    questions go straight to them. Fixed at creation."""
    unapproved: list[Unapproved]
    """What the contract still waits on: the Contract tab's outstanding list."""
    external: ExternalOut | None
    """The ticket the CR came from, for "From <key> ↗"; null for one typed here."""
    contract_version: int | None
    """The current contract's version (not superseded), once the owner's approval built
    one (ADR 0012 §8.2); null before, and on a seeded project's engine path."""
    approved_alone: ApprovedAlone | None = None
    """Set when the current contract is approved by the requester alone (ADR 0014
    §4); null otherwise."""
    sees_expense: bool = False
    """The caller sees Finance's commission-expense card (``expense.visible_to``)."""
    archived: Stamp | None
    """Who archived it and when, while it is archived; null otherwise. An archived CR
    is on the Archived list alone, runs nothing and takes no answers, replies or
    signatures."""
    can_archive: bool
    """The caller may archive it: the requester, not archived, not finalized (approved
    for dev or later, or closed)."""
    can_unarchive: bool
    """The caller may unarchive it: the requester, while archived."""
    stage: CrStage
    """Where it is and what's next, for the caller: the stage bar (``core.cr.stage``)."""
