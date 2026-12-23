"""Change this (ADR 0015 §2): a follow-up CR changes an approved one, linked to the
closed contract version its requester saw. Intake checks the parent under its row lock
(``parent_for``), so two presses can't both pass; the CR page reads the same rule
(``refusal``) for ``can_change``.

``# Note:`` "open" is a list of statuses, so it's a code check under the parent's
lock rather than a partial unique index. Replacement (``replaced``), the overlap count
and the stale card are ``core.cr.coverage``'s, read on the bundle's closed versions;
"wholly replaced" is the parent's ``superseded`` status, which only replacement sets."""

import uuid
from collections.abc import Sequence
from dataclasses import dataclass, replace
from typing import Literal

from core.cr import coverage, prototype, signed_view, views
from core.cr.bundle import ARCHIVED, Bundle, load, ref
from core.cr.lineage_schemas import (
    Baseline,
    ChangePrefill,
    CrLineage,
    FollowedBy,
    Follows,
    KeptSystem,
    Replaced,
    ReplacedSystem,
)
from core.cr.question_states import DONE
from core.cr.schemas import CrOut, PersonRef
from core.db import Session
from core.db.cr_rows import ClosedContract, ContractRow, CrRow
from core.db.repos import contracts, crs
from core.db.rows import Person, Project
from core.lifecycle.machine import SIDE

APPROVED = DONE - SIDE
"""Approved for development and every status after it, ``learned`` included."""
CREATES = frozenset({"editor", "admin"})
"""Who may create a request: the gate's editor rank (access only, never routing)."""


class UnknownParentError(Exception):
    """``follows`` isn't one of the project's CRs: the API answers 422."""


type RefusalReason = Literal[
    "archived", "replaced", "not_approved", "follow_up_archived", "follow_up_open"
]


@dataclass(frozen=True)
class Refusal:
    """Why a parent can't take a follow-up now: the words, a code, and the CR to open
    (the follow-up holding it, the one that replaced it, or the parent itself)."""

    text: str
    reason: RefusalReason
    cr: str


class NotFollowableError(Exception):
    """The parent can't be changed now: the API answers 409, problem type
    ``not_followable``, with the reason and the CR to open."""

    def __init__(self, refused: Refusal) -> None:
        super().__init__(refused.text)
        self.refused = refused


def refusal(
    parent: CrRow,
    contract: ContractRow | None,
    follow_ups: Sequence[CrRow],
    closed: Sequence[ClosedContract] = (),
) -> Refusal | None:
    """Why ``parent`` can't take a follow-up now, or None: archived; wholly replaced;
    its current version not closed (``signed``, an approved-alone version included);
    or a follow-up still open (before ``approved_for_dev`` and not rejected,
    withdrawn or superseded; an archived one counts, as archiving isn't a status)."""
    if parent.archived_at is not None:
        return Refusal(ARCHIVED, "archived", parent.id)
    if parent.status == "superseded":
        # The newest close that replaced it: a follow-up, or a CR sharing its refs (§6).
        replacers = (
            coverage.replaced_by(closed, parent.id, contract.version).values()
            if contract
            else ()
        )
        newest = max(replacers, key=lambda r: r.at, default=None)
        fallback = next(
            (f.id for f in reversed(follow_ups) if f.status in APPROVED), None
        )
        by = newest.cr if newest else fallback
        text = f"{parent.id} was changed in {by or 'a follow-up'}: change that instead"
        return Refusal(text, "replaced", by or parent.id)
    if parent.status not in APPROVED or contract is None or contract.status != "signed":
        text = f"{parent.id} isn't approved for development yet: change it there"
        return Refusal(text, "not_approved", parent.id)
    for f in follow_ups:
        if f.status not in DONE and f.archived_at is not None:
            text = (
                f"{f.id} is changing {parent.id} (archived): unarchive it to carry on"
            )
            return Refusal(text, "follow_up_archived", f.id)
        if f.status not in DONE:
            return Refusal(
                f"{f.id} is already changing {parent.id}", "follow_up_open", f.id
            )
    return None


async def parent_for(session: Session, project: Project, cr_id: str) -> ContractRow:
    """Lock the parent and check it; returns its closed contract version, to pin.

    Raises:
        UnknownParentError: not one of ``project``'s CRs.
        NotFollowableError: ``refusal``'s message.
    """
    parent = await crs.get_cr(session, cr_id, for_update=True)
    if parent is None or parent.project_id != project.id:
        msg = f"{cr_id} isn't one of this project's requests"
        raise UnknownParentError(msg)
    contract = await contracts.current(session, parent.id)
    follow_ups = await crs.list_follow_ups(session, parent.id)
    closed = await contracts.closed(session, project.id)
    if refused := refusal(parent, contract, follow_ups, closed):
        raise NotFollowableError(refused)
    assert contract is not None  # noqa: S101 - refusal checked it's closed
    return contract


async def _follows(session: Session, cr: CrRow) -> Follows | None:
    if cr.follows_id is None or cr.follows_version is None:
        return None
    parent = await crs.get_cr(session, cr.follows_id)
    versions = await contracts.list_versions(session, cr.follows_id)
    pinned = next(v for v in versions if v.version == cr.follows_version)
    assert parent is not None  # noqa: S101 - the foreign keys hold both
    assert pinned.signed_at is not None  # noqa: S101 - intake pinned a closed version
    return Follows(
        cr=parent.id,
        version=pinned.version,
        title=parent.title,
        closed_at=pinned.signed_at,
    )


def _who(bundle: Bundle, person: uuid.UUID) -> PersonRef:
    """A person by name; one who has left the project reads "Someone", as the stage's
    words do (``stage_words.name_of``)."""
    return ref(bundle, person) or PersonRef(id=person, display_name="Someone")


def prefill(bundle: Bundle) -> ChangePrefill:
    """The parent's text and mentions, filtered as ``create_cr`` checks them, with the
    closed version it will change. Called only when ``refusal`` found none, so that
    version is signed."""
    cr, people, row = bundle.cr, bundle.people, bundle.contract
    assert row is not None  # noqa: S101 - refusal checked it's closed
    assert row.signed_at is not None  # noqa: S101 - a signed version has its close
    return ChangePrefill(
        version=row.version,
        closed_at=row.signed_at,
        text=cr.text,
        auto_route_departments=[
            d for d in cr.auto_route_departments if d in bundle.departments
        ],
        auto_route_people=[
            p for p in cr.auto_route_people if p in people and people[p].departments
        ],
    )


def replaced(bundle: Bundle) -> Replaced | None:
    """The systems of the CR's closed version a follow-up's close replaced (§6), and
    whether that is every system it changed; None when none is."""
    row = bundle.contract
    if row is None or row.status != "signed":
        return None
    by = coverage.replaced_by(bundle.closed, row.cr_id, row.version)
    if not by:
        return None
    changed = coverage.changed_systems(row)
    labels = {s.id: s.label for s in changed}
    return Replaced(
        whole=coverage.wholly(row, by),
        kept=[
            KeptSystem(system=s.id, label=s.label or s.id)
            for s in changed
            if s.id not in by
        ],
        systems=[
            ReplacedSystem(
                system=s, label=labels.get(s) or s, cr=r.cr, version=r.version, at=r.at
            )
            for s, r in by.items()
        ],
        at=max(r.at for r in by.values()),
    )


def overlaps(bundle: Bundle) -> int:
    """The closed versions the newer snapshot holds: the exploration's or the current
    simulation's (§3's flag)."""
    return len({(b.cr, b.version) for b in signed_view.newer(bundle)})


async def page(session: Session, cr: CrRow, person: Person) -> CrOut:
    """The CR page's header for ``person``: ``views.cr_out`` with the lineage, which
    reads the parent and the follow-ups."""
    bundle = await load(session, cr)
    if await prototype.queued(cr):
        bundle = replace(bundle, simulation_queued=True)
    follow_ups = await crs.list_follow_ups(session, cr.id)
    may = person.app_role in CREATES and not refusal(
        cr, bundle.contract, follow_ups, bundle.closed
    )
    lineage = CrLineage(
        follows=await _follows(session, cr),
        followed_by=[
            FollowedBy(
                cr=f.id,
                status=views.status_of(f),
                archived=f.archived_at is not None,
                open=f.status not in DONE,
                requester=_who(bundle, f.owner_id),
                created_at=f.created_at,
                archived_by=_who(bundle, f.archived_by) if f.archived_by else None,
                archived_at=f.archived_at,
            )
            for f in follow_ups
        ],
        can_change=may,
        change_prefill=prefill(bundle) if may else None,
        replaced=replaced(bundle),
        overlaps=overlaps(bundle),
        stale_baselines=[
            Baseline(**c.model_dump())
            for c in coverage.cards(signed_view.stale(bundle), bundle.closed)
        ],
    )
    return views.cr_out(bundle, person.id, lineage)
