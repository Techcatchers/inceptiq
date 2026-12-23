"""The Contract page's sign-off shapes (ADR 0014 §4, §6): who signs a version, who has,
what it still waits on, and what the caller may sign. Split from ``contract_schemas``,
which re-exports them."""

import uuid
from typing import Literal

from pydantic import AwareDatetime, Field, PositiveInt

from core.cr.schemas import DepartmentRef, Fingerprint, PersonRef, Schema

type Via = Literal["sign_off", "assignment"]


class ChangedCase(Schema):
    id: str
    """This contract's case (``I-03``)."""
    was: str
    """Its scenario in the baseline's contract (``S3``)."""


class Signer(Schema):
    """One of the version's frozen signers: a department (any one of its sign-off
    people, or an assignee of one of its questions, signs for it) or a person the
    requester tagged, who signs themselves."""

    department: DepartmentRef | None
    person: PersonRef | None
    lapsed: bool = False
    """A tagged person no longer a business user of the project: their signature
    isn't needed ("Priya left the project")."""
    reason: str | None = None
    """Why a baseline's signer signs (ADR 0015 §5): "Signed CR-1042's contract v2,
    which changes on I-03 and I-05"; null for the CR's own."""
    changed: list[ChangedCase] = Field(default_factory=list[ChangedCase])
    """The cases ``reason`` names, each with the scenario it was in the baseline
    ("Was S3 in CR-1042 v2"); empty for the CR's own."""


class Signature(Schema):
    """From a ``contract_signed`` event of this version at its fingerprint, ``data:
    {version, fingerprint, departments, as_person, via: {department: how}}``: only what
    it counts for (the first signature per department holds)."""

    person_id: uuid.UUID
    departments: list[uuid.UUID]
    as_person: bool
    """It counts for the signer as a tagged person too (one press can count twice)."""
    via: dict[uuid.UUID, Via]
    """How each of ``departments`` was signed for: ``sign_off`` (the signer signs off
    for it in the project) or ``assignment`` (assigned one of its questions on this
    CR). Empty for a press that counts for the person alone."""
    at: AwareDatetime


class WaitingOn(Schema):
    """While in sign-off: first ADR 0015 §3's hold (a contract closed since the CR
    simulated: its ``label`` is ``coverage.stale_text``, with neither ``department``
    nor ``person``, and ``people`` the owner, who runs PROTOLAB again), then a signer
    department with no signature (``v2``), then a signer person who hasn't signed
    (``v2``), then a rule the requester stated that its department hasn't approved
    (``D4``, ``ratify.unapproved``)."""

    label: str
    department: DepartmentRef | None
    person: PersonRef | None
    people: list[PersonRef]
    """Who may act on it: for a department, everyone who may sign for it (its sign-off
    people in the project and the assignees of its questions; empty when nobody may);
    for a person, them; for a stated rule, who was asked to approve it."""


class SignAs(Schema):
    """What the caller may still sign on this version: their signer departments with
    no signature yet, and whether they sign as a tagged person."""

    departments: list[DepartmentRef]
    as_person: bool


class SignIn(Schema):
    """What the signer saw. 409 first: the version or fingerprint isn't current, or the
    request isn't awaiting approvals; then 403 when a listed department isn't the
    caller's to sign or has signed, or when nothing at all is theirs to sign. A
    tagged caller's press counts for them as a person too."""

    version: PositiveInt
    fingerprint: Fingerprint
    departments: list[uuid.UUID] = Field(max_length=50)
