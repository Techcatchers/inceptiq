"""Signing a contract version (ADR 0012 §8.3, ADR 0014 §4): the version a signature
counts on, who may still sign and for what, and ``sign``. A department signs once, by
any one of its sign-off people in the project or an assignee of one of its questions on
this CR; a tagged person signs themselves, even after their department has; one press
can count for both. Which signatures count is ``signoff``'s. It never imports
``core.cr.loop``: the route asks the loop to close.
"""

import uuid
from collections.abc import Collection

from core.cr import signoff
from core.cr.bundle import ARCHIVED, Bundle, as_person, load, may_sign, person_ref
from core.cr.contract import SIGNING
from core.cr.contract_schemas import SignIn, Via
from core.cr.schemas import PersonRef
from core.db import Session
from core.db.cr_rows import ContractRow, CrRow, NewEvent
from core.db.repos import crs
from core.logging import get_logger

log = get_logger("core.cr")


def signing(bundle: Bundle) -> ContractRow | None:
    """The version a signature counts on: in sign-off at the CR's fingerprint, while
    the CR awaits approvals and isn't archived (nobody signs an
    archived CR; the signatures given stand). ``sign``, ``can_sign`` and the Sign card
    all ask it."""
    row = bundle.contract
    if (
        row is None
        or row.status != SIGNING
        or row.fingerprint != bundle.cr.fingerprint
        or bundle.cr.status != "awaiting_approvals"
        or bundle.cr.archived_at is not None
    ):
        return None
    return row


def open_to(bundle: Bundle, person: uuid.UUID) -> tuple[dict[uuid.UUID, Via], bool]:
    """What ``person`` may still sign on the bundle's current version: the signer
    departments they may sign for (``bundle.may_sign``, with how) with no signature
    yet, and whether they sign as a tagged person and haven't."""
    row = bundle.contract
    if row is None:
        return {}, False
    via, tagged = may_sign(bundle, person)
    done = signoff.signed(bundle.events, row)
    left: dict[uuid.UUID, Via] = {
        d: how for d, how in via.items() if d not in done.departments
    }
    return left, tagged and person not in done.people


def signers_for(bundle: Bundle, department: uuid.UUID) -> list[PersonRef]:
    """Everyone who may sign for ``department``: its sign-off people in the project
    and the assignees of its questions on this CR."""
    return [
        person_ref(p)
        for p in bundle.people.values()
        if department in may_sign(bundle, p.id)[0]
    ]


class NotSignerError(PermissionError):
    """A listed department isn't the caller's to sign or has signed, or nothing is
    theirs to sign (403)."""


class StaleContractError(ValueError):
    """The version or fingerprint signed isn't current (409)."""


def _names(bundle: Bundle, departments: Collection[uuid.UUID]) -> str:
    return ", ".join(
        bundle.departments[d].name for d in departments if d in bundle.departments
    )


def _refused(
    bundle: Bundle,
    row: ContractRow,
    left: Collection[uuid.UUID],
    own: bool,
    claimed: list[uuid.UUID],
) -> str | None:
    """Why the press is refused, or None: a listed department isn't the caller's to
    sign or has signed, or nothing is theirs to sign."""
    other = [d for d in claimed if d not in left]
    if other:
        named = _names(bundle, other) or "that department"
        return f"You don't sign v{row.version} for {named}, or it has signed"
    if not claimed and not own:
        return f"Nothing on v{row.version} is yours to sign"
    return None


async def sign(
    session: Session, cr: CrRow, person_id: uuid.UUID, body: SignIn
) -> ContractRow:
    """Sign the current version for ``body.departments``, and as the caller when the
    requester tagged them: one ``contract_signed`` event, ``data: {version,
    fingerprint, departments, as_person, via: {department: how}}``, ``how`` as
    ``bundle.may_sign`` answers it, in the contract's project. ``cr`` is locked by the
    caller.

    Raises:
        LookupError: no contract yet (404).
        StaleContractError: the request is archived; the version or fingerprint
            isn't current, the version isn't in sign-off, or the request isn't
            awaiting approvals.
        NotSignerError: a listed department isn't the caller's to sign or has
            signed, or nothing at all is theirs to sign.
    """
    bundle = await load(session, cr)
    row = bundle.contract
    if row is None:
        msg = "No contract yet"
        raise LookupError(msg)
    if cr.archived_at is not None:
        raise StaleContractError(ARCHIVED)
    if signing(bundle) is None or (body.version, body.fingerprint) != (
        row.version,
        row.fingerprint,
    ):
        msg = "The contract changed: review it again"
        raise StaleContractError(msg)
    claimed = list(dict.fromkeys(body.departments))
    left, own = open_to(bundle, person_id)
    refused = _refused(bundle, row, left, own, claimed)
    if refused is not None:
        raise NotSignerError(refused)
    via = {d: left[d] for d in claimed}
    named = _names(bundle, claimed)
    reason = f"Signed v{row.version}" + (f" for {named}" if named else "")
    await crs.add_event(
        session,
        cr.org_id,
        cr.id,
        NewEvent(
            type=signoff.SIGNED,
            actor=as_person(person_id),
            reason=reason + (" and as themselves" if named and own else ""),
            data={
                "version": row.version,
                "fingerprint": row.fingerprint,
                "departments": [str(d) for d in claimed],
                "as_person": own,
                "via": {str(d): how for d, how in via.items()},
            },
        ),
    )
    log.info(
        "contract.signed",
        cr_id=cr.id,
        outcome="ok",
        attrs={
            "version": row.version,
            "departments": len(claimed),
            "as_person": own,
            "assigned": sum(how == "assignment" for how in via.values()),
        },
    )
    return row
