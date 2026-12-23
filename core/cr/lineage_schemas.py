"""ADR 0015 §8's lineage on the CR page: the approved CR a follow-up changes, the
follow-ups changing this one, and whether the caller may start one; ``replaced``,
``overlaps`` and ``stale_baselines`` are ``core.cr.coverage``'s."""

import uuid
from typing import Literal

from pydantic import AwareDatetime, BaseModel, ConfigDict, NonNegativeInt

from core.cr.schema_base import CrId, PersonRef
from core.lifecycle.machine import Status


class Schema(BaseModel):
    """``schemas.Schema``'s config; ``schemas.py`` imports this module, not back."""

    model_config = ConfigDict(frozen=True, extra="forbid")


class Follows(Schema):
    """The closed contract version this follow-up changes, as its requester saw it."""

    cr: CrId
    version: int
    title: str
    closed_at: AwareDatetime
    """When that version closed (``contract.finalize``)."""


class Baseline(Follows):
    """A closed contract version this CR's simulation should have run against
    (``coverage.Baseline``)."""


class ChangePrefill(Schema):
    """Change this's composer, as ``CrIn`` takes it: the parent's text and mentions,
    less any department no longer the org's or person no longer one of the project's
    business users, so it never makes ``create_cr`` answer 422."""

    text: str
    auto_route_departments: list[uuid.UUID]
    auto_route_people: list[uuid.UUID]
    version: int
    """The closed contract version the follow-up will change."""
    closed_at: AwareDatetime
    """When it closed: the composer's "approved 2 days ago"."""


class FollowedBy(Schema):
    cr: CrId
    status: Status
    archived: bool
    """An archived follow-up still holds the parent: unarchive it to carry on."""
    open: bool
    """Still changing the parent: not yet approved for development, rejected,
    withdrawn or superseded (``lineage.refusal``'s rule); the banner reads this."""
    requester: PersonRef
    """Who raised it (its owner): the parent's banner names them."""
    created_at: AwareDatetime
    archived_by: PersonRef | None
    """Who archived it, with ``archived_at``; both null unless ``archived``."""
    archived_at: AwareDatetime | None


class ReplacedSystem(Schema):
    system: str
    label: str
    cr: CrId
    version: int
    at: AwareDatetime
    """When that version closed and replaced this system."""


class KeptSystem(Schema):
    system: str
    label: str


class Replaced(Schema):
    whole: bool
    systems: list[ReplacedSystem]
    kept: list[KeptSystem]
    """The systems this version changed that no later close replaced: still checked
    against it (empty when ``whole``)."""
    at: AwareDatetime
    """The newest replacement's: the banner's time."""


class SignedCite(Schema):
    """One function or line item both this CR and the signed contract cite."""

    ref: str
    name: str
    """The function's qualified name, or the line item's name."""
    where: str
    """Its file's path, or its module."""


class SignedSystem(Schema):
    system: str
    label: str
    kind: Literal["code", "planning", "database"] | None
    roles: list[str]
    """Its roles in the signed contract, as stored (``contract_schemas.SystemRole``:
    ``change_target``, ``consumer``, ``data_source``, ``new_structure``): the row's
    chip."""
    cites: list[SignedCite]
    """The exact refs both cite: what made it overlap (empty for a follow-up's parent
    system that shares none)."""
    cases: NonNegativeInt | None
    """The signed scenarios the newest simulation runs here; 0 when it only reads this
    system (no case is inherited); null before any simulation, and for a version
    closed since it ran (the stale card's: Run again includes it)."""


class SignedOut(Schema):
    """One closed contract version this CR overlaps (Impact's "Changes what CR-1042
    signed", ADR 0015 §3), from the newer snapshot; newest first."""

    cr: CrId
    version: int
    title: str
    closed_at: AwareDatetime
    systems: list[SignedSystem]
    cases: NonNegativeInt | None
    """Its systems' known ``cases`` added up; null when none is known yet."""


class CrLineage(Schema):
    """``CrOut``'s ADR 0015 fields, kept here so ``schemas.py`` stays under its cap."""

    follows: Follows | None
    """Set on a follow-up: "Changes CR-1048 (contract v2, approved 18 Nov)"."""
    followed_by: list[FollowedBy]
    """The follow-ups of this CR, oldest first, whatever their status."""
    can_change: bool
    """The caller may press Change this: they may create a request (editor or admin),
    and ``create_cr`` would take ``follows`` (its current version closed, not archived,
    not wholly replaced, no open follow-up)."""
    change_prefill: ChangePrefill | None
    """Set exactly when ``can_change`` is."""
    replaced: Replaced | None
    """The systems of this CR's closed contract a later close replaced, and whether
    that is all it changed; null when none is."""
    overlaps: NonNegativeInt
    """How many closed contract versions this CR overlaps, by the newer snapshot (the
    exploration's or the current simulation's)."""
    stale_baselines: list[Baseline]
    """Contracts that closed after this CR's simulation took its baselines; Approve and
    the close wait while it isn't empty (``coverage.stale``)."""
