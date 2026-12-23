"""For you (ADR 0004 §7): one card per thing on a CR that needs the caller, a union on
``kind``. ``views.py`` computes them per person from routing in ADR 0004 step 4."""

from typing import Annotated, Literal

from pydantic import AwareDatetime, Field, NonNegativeInt, PositiveInt

from core.cr.contract_schemas import ContractStatus
from core.cr.decision_schemas import DecisionOut
from core.cr.lineage_schemas import Baseline
from core.cr.notice_schemas import ContractReplacedCard, FollowUpStartedCard
from core.cr.schemas import (
    Approval,
    DepartmentRef,
    Fingerprint,
    PersonRef,
    QuestionId,
    RiskBadge,
    Schema,
)
from core.cr.tab_schemas import QuestionOut


class QuestionCard(Schema):
    kind: Literal["question"] = "question"
    question: QuestionOut


class Asked(Schema):
    question_id: QuestionId
    label: str
    text: str
    department: DepartmentRef | None
    """Whose decision it is; null is the requester's own."""
    asked: list[PersonRef]
    asked_at: AwareDatetime | None
    waiting_for: Literal["answer", "approval"]
    """``approval``: the department approves an answer the requester stated."""


class Unsigned(Schema):
    """A signer of the contract in sign-off that hasn't signed (ADR 0014 §4): a
    department, or a person the requester tagged."""

    version: PositiveInt
    department: DepartmentRef | None
    person: PersonRef | None
    people: list[PersonRef]
    """Who may sign: the department's sign-off people in the project and the
    assignees of its questions (empty when nobody may), or the tagged person."""


class WaitingCard(Schema):
    """The owner's view: what the request waits on, and who was asked when; ``open``
    includes the stated answers sent for approval (ADR 0010 §5), ``unsigned`` the
    contract's signer departments and people still to sign."""

    kind: Literal["waiting"] = "waiting"
    answered: NonNegativeInt
    total: NonNegativeInt
    open: list[Asked]
    unsigned: list[Unsigned]


class AnsweredCard(Schema):
    kind: Literal["answered"] = "answered"
    question: QuestionOut
    """Carries ``my_answer``."""


class DecidedCard(Schema):
    kind: Literal["decided"] = "decided"
    label: str
    decision: DecisionOut


class RunFailedCard(Schema):
    kind: Literal["run_failed"] = "run_failed"
    error_kind: str
    at: AwareDatetime


class UnheldCard(Schema):
    """The owner's: PROTOLAB's simulation finished but didn't hold (``simulate.unheld``),
    so there's nothing to approve yet; Run again is in the stage bar. No button."""

    kind: Literal["unheld"] = "unheld"
    simulation_id: str
    at: AwareDatetime
    """When it ended."""
    reason: Literal["too_few_runs", "no_agreement"]
    finished: NonNegativeInt
    """The runs that finished, of ``runs``."""
    runs: NonNegativeInt


class StaleCard(Schema):
    """A contract closed since this CR simulated (ADR 0015 §3): Approve and the close
    wait for Run again. The owner's focus card; a signer's says who it waits on."""

    kind: Literal["stale_snapshot"] = "stale_snapshot"
    baselines: list[Baseline]
    owner: PersonRef
    yours: bool
    """The caller is the owner: Run again is theirs (in the stage bar)."""


class NoSignOffCard(Schema):
    """The owner's: "Finance has no one who signs off" (ADR 0014 §4), so nobody was
    asked its questions, nor asked to approve a stated answer, or nobody can sign for
    it. Business profile is where an admin fixes it."""

    kind: Literal["no_sign_off"] = "no_sign_off"
    department: DepartmentRef
    question_labels: list[str]
    """Empty for a department mentioned or signing that nobody can take."""
    unsigned: bool
    """The department signs the contract in sign-off, and nobody can."""


class DepartmentCard(Schema):
    """A member of a department who doesn't sign off for it: "Finance is asked D1 and
    D3 · waiting for Priya to assign" (ADR 0014 §3). Read-only."""

    kind: Literal["department"] = "department"
    department: DepartmentRef
    question_labels: list[str]
    assignee: PersonRef | None
    """Someone else it was assigned to; null while it waits on a sign-off person."""


class MentionedCard(Schema):
    """The requester mentioned the caller's department, or tagged the caller, in a
    reply that asked nothing of them: the latest per department or person, until the
    CR is approved for dev or closed (ADR 0010 §2, ADR 0014 §5)."""

    kind: Literal["mentioned"] = "mentioned"
    by: PersonRef
    department: DepartmentRef | None
    person: PersonRef | None
    text: str
    """The reply's text."""
    at: AwareDatetime


class RiskCard(Schema):
    kind: Literal["risk"] = "risk"
    risk: RiskBadge
    reason: str
    """The floor or driver that sets the level, in a sentence from code."""


class ApproveBehaviourCard(Schema):
    """Every blocking decision is in: compare the readings, then approve one."""

    kind: Literal["approve_behaviour"] = "approve_behaviour"
    decided: NonNegativeInt
    total: NonNegativeInt
    example_id: str
    """The hero example, or the simulation's hero record on a CR with no examples."""
    simulation_id: str | None = None
    """The current ``ok`` simulation the card points at, on a CR with no examples."""
    approval: Approval | None


class SignCard(Schema):
    """The caller may still sign the contract in sign-off: "Sign v3 for Finance", "and
    as yourself". ``sign_contract`` takes the version, fingerprint and the
    departments' IDs back."""

    kind: Literal["sign"] = "sign"
    version: PositiveInt
    fingerprint: Fingerprint
    departments: list[DepartmentRef]
    """The caller's signer departments with no signature yet."""
    as_person: bool
    """The requester tagged the caller, who hasn't signed as themselves yet."""


class ContractCard(Schema):
    """The current contract, for the requirement owner and its signers once they have
    nothing left to sign: "Contract v1 is in sign-off", "You signed at 11:14"."""

    kind: Literal["contract"] = "contract"
    version: PositiveInt
    status: ContractStatus
    signed: NonNegativeInt
    """Signer departments and people that have signed this version."""
    signers: NonNegativeInt
    my_signature: AwareDatetime | None
    """When the caller signed this version; null if they didn't."""
    signed_at: AwareDatetime | None
    """When the last signer signed, closing sign-off."""


class NothingCard(Schema):
    kind: Literal["nothing"] = "nothing"


type Card = Annotated[
    QuestionCard
    | WaitingCard
    | AnsweredCard
    | DecidedCard
    | RunFailedCard
    | UnheldCard
    | StaleCard
    | NoSignOffCard
    | DepartmentCard
    | MentionedCard
    | RiskCard
    | ApproveBehaviourCard
    | SignCard
    | ContractCard
    | FollowUpStartedCard
    | ContractReplacedCard
    | NothingCard,
    Field(discriminator="kind"),
]


class ForYou(Schema):
    acting_as: str | None
    """Who the view is for: "requirement owner", or a department's name; null for an
    onlooker (ADR 0014 §6)."""
    cards: list[Card]
    """The first card is the focus."""
