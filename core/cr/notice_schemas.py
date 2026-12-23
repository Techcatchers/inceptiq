"""Follow-up notices (ADR 0015 §13): the parent's requester learns a follow-up started,
and its requester and the signers only notified learn its contract was replaced. Each
is For you's card on the parent (less ``seen``) and the bell's entry. Every field is
code's (``core.cr.notices``); the web only words them."""

import uuid
from typing import Annotated, Literal

from pydantic import AwareDatetime, Field, NonNegativeInt

from core.cr.lineage_schemas import Follows, KeptSystem
from core.cr.schemas import CrId, DepartmentRef, PersonRef, Schema


class NoticeFollowUp(Schema):
    """The follow-up a ``follow_up_started`` notice is about."""

    cr: CrId
    title: str
    requester: PersonRef
    created_at: AwareDatetime
    archived: bool
    """Archived still counts as open: the card reads "Paused"."""
    archived_by: PersonRef | None
    archived_at: AwareDatetime | None


type LeftOutReason = Literal["schema_moved", "outputs_gone", "no_record", "cap"]


class LeftOut(Schema):
    """One scenario the parent signed that the follow-up's contract doesn't check."""

    signed_id: str
    """The parent's scenario: "S9"."""
    title: str | None
    """Its title in the parent's pinned frame; null when the frame doesn't hold it
    (``no_record``)."""
    reason: LeftOutReason
    """``schema_moved`` (a field it needs is gone), ``outputs_gone`` (it shares no
    output), ``no_record`` (its record isn't stored) or ``cap`` (past the inherited
    cases' cap)."""
    field: str | None
    """The field that moved, for ``schema_moved``; null otherwise."""


class FollowUpStartedCard(Schema):
    """To the parent's requester while a follow-up someone else raised is open."""

    kind: Literal["follow_up_started"] = "follow_up_started"
    id: int
    """The parent's ``followed_up`` event: the notice's ID."""
    at: AwareDatetime
    version: int
    """The parent's version it changes (``cr.follows_version``)."""
    follow_up: NoticeFollowUp
    signers: list[DepartmentRef]
    """The departments that signed that version: they sign the follow-up too if it
    changes a scenario they signed. Empty when it was approved alone."""


class ContractReplacedCard(Schema):
    """At a close that replaced systems of the parent's closed version: to the parent's
    requester and the people who signed it, less anyone the replacing contract brings
    in to sign."""

    kind: Literal["contract_replaced"] = "contract_replaced"
    id: int
    """The parent's ``contract_replaced`` event: the notice's ID."""
    at: AwareDatetime
    version: int
    """The parent's version replaced."""
    by: Follows
    """The replacing CR's closed version."""
    requester: PersonRef
    """The replacing CR's."""
    whole: bool
    """This close replaced every system the parent's version changed."""
    systems: list[KeptSystem]
    """Replaced by this close."""
    kept: list[KeptSystem]
    """Still checked against the parent's version: no close replaced them ([] when
    ``whole``)."""
    yours: Literal["requester", "signer"]
    """Why it's the caller's; a requester who also signed reads ``signer``."""
    signed_for: DepartmentRef | None
    """The department the caller signed for; null for a tagged person or the
    requester."""
    same: NonNegativeInt
    """The parent's scenarios the replacing contract re-asserts unchanged."""
    changed: list[str]
    """The parent's scenario IDs that changed; only ever non-empty for the
    requester."""
    left_out: list[LeftOut]
    added: NonNegativeInt
    """Every outcome of the replacing contract that isn't inherited: its own
    scenarios across all its systems (outcomes aren't stored per system)."""


class StartedNotice(FollowUpStartedCard):
    seen: bool


class ReplacedNotice(ContractReplacedCard):
    seen: bool


type Notice = Annotated[StartedNotice | ReplacedNotice, Field(discriminator="kind")]
type NoticeCard = FollowUpStartedCard | ContractReplacedCard


class NoticeItem(Schema):
    """The bell's entry: the parent CR (the bell's group) and the notice."""

    cr_id: CrId
    cr_title: str
    project_id: uuid.UUID
    notice: Notice


class SeenIn(Schema):
    ids: list[Annotated[int, Field(ge=1, le=2**63 - 1)]] = Field(max_length=500)
    """Event IDs (bigints): a larger one is a 422."""
