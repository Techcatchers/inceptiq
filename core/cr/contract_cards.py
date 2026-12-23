"""For you's contract cards (ADR 0012 §8.6, ADR 0014 §4), read from the bundle's current
version: the caller's Sign card, the contract card, and the signer departments and
people the owner waits on. Pure; ``views`` places them."""

import uuid

from pydantic import TypeAdapter

from core.cr import signoff
from core.cr.bundle import Bundle, department_ref, may_sign, ref
from core.cr.contract_schemas import ContractStatus
from core.cr.contract_sign import open_to, signers_for, signing
from core.cr.for_you import ContractCard, SignCard, Unsigned

_STATUS = TypeAdapter(ContractStatus)


def unsigned(bundle: Bundle) -> list[Unsigned]:
    """The signer departments with no signature, each with who may sign for it (none:
    nobody may), then the tagged people who haven't signed."""
    row = signing(bundle)
    if row is None:
        return []
    departments, people = signoff.waiting(bundle, row)
    out = [
        Unsigned(
            version=row.version,
            department=department_ref(bundle, d),
            person=None,
            people=signers_for(bundle, d),
        )
        for d in departments
    ]
    return out + [
        Unsigned(version=row.version, department=None, person=who, people=[who])
        for p in people
        if (who := ref(bundle, p))
    ]


def sign_card(bundle: Bundle, caller: uuid.UUID) -> SignCard | None:
    """What the caller may still sign: their signer departments with no signature yet,
    and themselves when tagged."""
    row = signing(bundle)
    if row is None:
        return None
    departments, own = open_to(bundle, caller)
    named = [n for d in departments if (n := department_ref(bundle, d))]
    if not named and not own:
        return None
    return SignCard(
        version=row.version,
        fingerprint=row.fingerprint,
        departments=named,
        as_person=own,
    )


def contract_card(bundle: Bundle, caller: uuid.UUID) -> ContractCard | None:
    """The current version, for the requirement owner and anyone who may sign it. A
    tagged person who left the project counts in neither number."""
    row = bundle.contract
    if row is None or caller not in bundle.people:
        return None
    departments, tagged = may_sign(bundle, caller)
    if caller != bundle.cr.owner_id and not departments and not tagged:
        return None
    found = signoff.signatures(bundle.events, row)
    done = signoff.signed(bundle.events, row)
    _, waiting = signoff.waiting(bundle, row)
    people = [p for p in row.signer_people if p in done.people or p in waiting]
    return ContractCard(
        version=row.version,
        status=_STATUS.validate_python(row.status),
        signed=len(done.departments) + len(done.people),
        signers=len(row.signer_departments) + len(people),
        my_signature=next((s.at for s in found if s.person_id == caller), None),
        signed_at=row.signed_at,
    )
