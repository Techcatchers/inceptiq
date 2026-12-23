"""Follow-up notices (ADR 0015 §13), pure over the parent's bundle and the rows its
events name (``Related``; ``notice_read`` loads them). A notice is derived from one of
the parent's ledger events, and its ID is that event's ID:

- **``followed_up`` → ``follow_up_started``:** to the parent's owner while the follow-up
  is open (before ``approved_for_dev``, and not rejected, withdrawn or superseded;
  archived counts as open), unless the owner raised it.
- **``contract_replaced`` → ``contract_replaced``:** to each person who signed the
  parent's closed version (for a department, or as a tagged person) and is still one of
  the project's business users, and to the parent's owner; less the replacing CR's
  requester and anyone in its frozen signer set, as a person or through a department
  they signed for (they sign it, so they aren't only notified). One notice per person:
  a requester who also signed reads the signer's.

Access roles never decide who gets one. Every count is code's, from the replacing
contract's ``inherits`` entry for the parent's version."""

import uuid
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from typing import Literal

from pydantic import BaseModel, ConfigDict

from core.cr import coverage, signoff
from core.cr.bundle import Bundle, department_ref, ref
from core.cr.contract_schemas import Behaviour
from core.cr.lineage_close import REPLACED
from core.cr.lineage_schemas import Follows, KeptSystem
from core.cr.notice_schemas import (
    ContractReplacedCard,
    FollowUpStartedCard,
    LeftOut,
    NoticeCard,
    NoticeFollowUp,
)
from core.cr.question_states import DONE
from core.cr.schemas import DepartmentRef, PersonRef
from core.db.cr_rows import ContractRow, CrRow, EventRow

FOLLOWED_UP = "followed_up"
TYPES = (FOLLOWED_UP, REPLACED)
"""The parent's events a notice comes from."""
type VersionKey = tuple[str, int]


class _Followed(BaseModel):
    model_config = ConfigDict(extra="ignore")
    cr: str


class _By(BaseModel):
    model_config = ConfigDict(extra="ignore")
    cr: str
    version: int


class _Replaced(BaseModel):
    """``contract_replaced``'s data, as ``lineage_close.after_signed`` writes it."""

    model_config = ConfigDict(extra="ignore")
    version: int
    by: _By


@dataclass(frozen=True)
class Related:
    crs: Mapping[str, CrRow] = field(default_factory=dict[str, CrRow])
    """The follow-ups and replacing CRs the parent's events name, by ID."""
    versions: Mapping[VersionKey, ContractRow] = field(
        default_factory=dict[VersionKey, ContractRow]
    )
    """The parent's replaced versions and the replacing versions, by (CR, version)."""
    titles: Mapping[VersionKey, Mapping[str, str]] = field(
        default_factory=dict[VersionKey, Mapping[str, str]]
    )
    """Each replaced parent version's scenario titles, by ID, from its pinned frame."""


def named(cr_id: str, events: Sequence[EventRow]) -> tuple[set[str], set[VersionKey]]:
    """The CRs and contract versions ``Related`` needs for these events."""
    crs: set[str] = set()
    versions: set[VersionKey] = set()
    for e in events:
        if e.type == FOLLOWED_UP:
            crs.add(_Followed.model_validate(e.data).cr)
        elif e.type == REPLACED:
            data = _Replaced.model_validate(e.data)
            crs.add(data.by.cr)
            versions |= {(cr_id, data.version), (data.by.cr, data.by.version)}
    return crs, versions


def _who(bundle: Bundle, person: uuid.UUID) -> PersonRef:
    """As ``lineage``'s banner: one who has left reads "Someone"."""
    return ref(bundle, person) or PersonRef(id=person, display_name="Someone")


def _signers(bundle: Bundle, version: int) -> list[DepartmentRef]:
    """The departments that signed the parent's ``version`` (its frozen signer set)."""
    row = bundle.contract
    if row is None or row.version != version or row.approved_alone:
        return []
    return [d for x in row.signer_departments if (d := department_ref(bundle, x))]


def _started(
    bundle: Bundle, related: Related, e: EventRow, caller: uuid.UUID
) -> FollowUpStartedCard | None:
    owner = bundle.cr.owner_id
    f = related.crs.get(_Followed.model_validate(e.data).cr)
    if (
        caller != owner
        or f is None
        or f.status in DONE  # approved (the replaced notice follows) or closed
        or f.owner_id == owner  # raised by the owner: the banner says so
        or f.follows_version is None
    ):
        return None
    return FollowUpStartedCard(
        id=e.id,
        at=e.at,
        version=f.follows_version,
        follow_up=NoticeFollowUp(
            cr=f.id,
            title=f.title,
            requester=_who(bundle, f.owner_id),
            created_at=f.created_at,
            archived=f.archived_at is not None,
            archived_by=_who(bundle, f.archived_by) if f.archived_by else None,
            archived_at=f.archived_at,
        ),
        signers=_signers(bundle, f.follows_version),
    )


type Yours = tuple[Literal["requester", "signer"], uuid.UUID | None]


def _yours(
    bundle: Bundle,
    parent: ContractRow,
    by: ContractRow,
    by_cr: CrRow,
    caller: uuid.UUID,
) -> Yours | None:
    """Why the replaced notice is the caller's, with the department they signed for;
    None when it isn't, or when the replacing contract brings them in to sign."""
    if caller == by_cr.owner_id or caller in by.signer_people:
        return None
    member = bundle.people.get(caller)
    mine = [
        s for s in signoff.signatures(bundle.events, parent) if s.person_id == caller
    ]
    if mine and member is not None and member.departments:  # still a business user
        signed = [d for s in mine for d in s.departments]
        if any(d in by.signer_departments for d in signed):
            return None
        return "signer", next(iter(signed), None)
    if caller == bundle.cr.owner_id:
        return "requester", None
    return None


def _left_out(x: coverage.LeftOut, titles: Mapping[str, str]) -> LeftOut:
    """``coverage``'s ``schema_moved: <field>`` split into the reason and its field."""
    reason, _, moved = x.reason.partition(":")
    return LeftOut.model_validate(
        {
            "signed_id": x.signed_id,
            "title": titles.get(x.signed_id),
            "reason": reason.strip(),
            "field": moved.strip() or None,
        }
    )


def _added(by: ContractRow) -> int:
    """The replacing contract's own outcomes: those that aren't an inherited case."""
    inherited = {c.id for b in coverage.stored(by.inherits) for c in b.scenarios}
    outcomes = Behaviour.model_validate(by.behaviour).outcomes
    return sum(o.scenario not in inherited for o in outcomes)


def _kept(bundle: Bundle, parent: ContractRow) -> list[KeptSystem]:
    """The parent's changed systems no close replaced: still checked against it."""
    gone = coverage.replaced_by(bundle.closed, parent.cr_id, parent.version)
    return [
        KeptSystem(system=s.id, label=s.label or s.id)
        for s in coverage.changed_systems(parent)
        if s.id not in gone
    ]


def _replaced(
    bundle: Bundle, related: Related, e: EventRow, caller: uuid.UUID
) -> ContractReplacedCard | None:
    data = _Replaced.model_validate(e.data)
    parent = related.versions.get((bundle.cr.id, data.version))
    by = related.versions.get((data.by.cr, data.by.version))
    by_cr = related.crs.get(data.by.cr)
    if parent is None or by is None or by_cr is None or by.signed_at is None:
        return None
    if by.status != "signed":  # reopened since: it no longer replaces anything
        return None
    yours = _yours(bundle, parent, by, by_cr, caller)
    if yours is None:
        return None
    role, department = yours
    entries = [
        b
        for b in coverage.stored(by.inherits)
        if (b.cr, b.version) == (parent.cr_id, parent.version)
    ]
    systems = [KeptSystem(system=b.system, label=b.label or b.system) for b in entries]
    whole = coverage.wholly(parent, [s.system for s in systems])
    # Every system's entry holds the same cases: count each signed scenario once.
    cases = {c.signed_id: c for b in entries for c in b.scenarios}
    left = {x.signed_id: x for b in entries for x in b.left_out}
    titles = related.titles.get((parent.cr_id, parent.version), {})
    changed = sorted(i for i, c in cases.items() if c.result == "changed")
    return ContractReplacedCard(
        id=e.id,
        at=e.at,
        version=parent.version,
        by=Follows(
            cr=by_cr.id, version=by.version, title=by_cr.title, closed_at=by.signed_at
        ),
        requester=_who(bundle, by_cr.owner_id),
        whole=whole,
        systems=systems,
        kept=[] if whole else _kept(bundle, parent),
        yours=role,
        signed_for=department_ref(bundle, department),
        same=sum(c.result == "same" for c in cases.values()),
        changed=changed if role == "requester" else [],
        left_out=[_left_out(x, titles) for _, x in sorted(left.items())],
        added=_added(by),
    )


def cards(bundle: Bundle, related: Related, caller: uuid.UUID) -> list[NoticeCard]:
    """The caller's notices on this parent, newest first, whatever their seen or
    dismissed state (``notice_read`` applies it)."""
    out: list[NoticeCard] = []
    for e in bundle.events:
        found = (
            _started(bundle, related, e, caller)
            if e.type == FOLLOWED_UP
            else _replaced(bundle, related, e, caller)
            if e.type == REPLACED
            else None
        )
        if found is not None:
            out.append(found)
    return sorted(out, key=lambda c: (c.at, c.id), reverse=True)
