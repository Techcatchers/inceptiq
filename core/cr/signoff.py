"""Sign-off (ADR 0014 §4): who signs a contract version, frozen at build, and who has.

- **The signer set:** every department the CR involved (asked, assigned in, sent for
  approval, a stated answer's, mentioned) and every department a fired floor of the
  contract's risk brought in, signing as any one of its sign-off people (or an
  assignee of one of its questions); and every person the requester tagged, signing
  themselves. None of either: the requester's approval closes it alone
  (``approved_alone``), at any risk level, said openly with the floors that matched
  no department (``unmatched_floors``).
- **Signatures** are ``contract_signed`` events, ``data: {version, fingerprint,
  departments, as_person, via}``; ``signatures`` is the one reading of them, and
  ``signed`` folds over it. Nothing writes the old ``data.role`` shape, and it never
  counts.

Pure: no I/O. ``approval.approve`` freezes the set after the build; ``loop`` closes on
it and supersedes a version in sign-off whose set grew.
"""

import uuid
from collections.abc import Sequence
from dataclasses import dataclass

from pydantic import JsonValue, TypeAdapter, ValidationError

from core.cr.bundle import Bundle
from core.cr.contract_signers import Signature, Via
from core.cr.coverage import Baseline
from core.cr.involved import as_id, involved, signing_departments
from core.db.cr_rows import ClosedContract, ContractRow, EventRow, FrozenFloor
from core.risk.rubric import Assessment

SIGNED = "contract_signed"
_PERSON = "person:"
_VIA = TypeAdapter(dict[uuid.UUID, Via])


@dataclass(frozen=True)
class SignerSet:
    departments: tuple[uuid.UUID, ...]
    people: tuple[uuid.UUID, ...]
    unmatched_floors: tuple[FrozenFloor, ...]

    @property
    def approved_alone(self) -> bool:
        """No department involved and no one tagged: the requester alone approves."""
        return not self.departments and not self.people


def parents(bundle: Bundle, inherits: Sequence[Baseline]) -> list[ClosedContract]:
    """The baseline versions a scenario they signed changes on (ADR 0015 §5): their
    frozen signers join. None when every inherited scenario is the same: they're only
    notified, by ``contract_replaced`` on their CR at the close."""
    changed = {(b.cr, b.version) for b in inherits if b.changed}
    return [c for c in bundle.closed if (c.cr_id, c.version) in changed]


def signer_set(
    bundle: Bundle, risk: Assessment, inherits: Sequence[Baseline] = ()
) -> SignerSet:
    """Who signs a version built at ``risk``: the involved departments and the tagged
    people, then each changed baseline's frozen signers (``parents``; anyone who has
    left the project, or a department no longer the org's, lapses; one approved alone
    brings nobody), and the fired floors whose area matched no department."""
    rows = involved(bundle, risk)
    people = [r.person for r in rows if r.kind == "tagged" and r.person]
    theirs = parents(bundle, inherits)
    people += [
        p
        for row in theirs
        for p in row.signer_people
        if (m := bundle.people.get(p)) and m.departments
    ]
    signing = signing_departments(rows) + [
        d for row in theirs for d in row.signer_departments if d in bundle.departments
    ]
    unmatched = [
        FrozenFloor(
            floor=f.floor,
            area=f.area,
            verdict="ambiguous" if pick.verdict == "ambiguous" else "none",
        )
        for f in risk.floors
        if f.area
        and (pick := bundle.areas.get(f.area)) is not None
        and pick.department is None
    ]
    return SignerSet(
        departments=tuple(dict.fromkeys(signing)),
        people=tuple(dict.fromkeys(people)),
        unmatched_floors=tuple(unmatched),
    )


def grew(row: ContractRow, now: SignerSet) -> list[uuid.UUID]:
    """The departments and people ``now`` adds to the version's frozen set: a tag or a
    newly involved department during sign-off supersedes it (ADR 0014 §4)."""
    have = {*row.signer_departments, *row.signer_people}
    return [x for x in (*now.departments, *now.people) if x not in have]


def _ids(value: JsonValue) -> list[uuid.UUID]:
    items = value if isinstance(value, list) else []
    return [d for item in items if (d := as_id(item))]


def _via(value: JsonValue) -> dict[uuid.UUID, Via]:
    try:
        return _VIA.validate_python(value)
    except ValidationError:
        return {}


def _signer(e: EventRow, row: ContractRow) -> uuid.UUID | None:
    """The person of a ``contract_signed`` event for this version at its fingerprint;
    None for anything else."""
    data = e.data
    if (
        e.type != SIGNED
        or data.get("version") != row.version
        or data.get("fingerprint") != row.fingerprint
        or not e.actor.startswith(_PERSON)
    ):
        return None
    return as_id(e.actor.removeprefix(_PERSON))


def signatures(events: Sequence[EventRow], row: ContractRow) -> list[Signature]:
    """This version's signatures, each with only what it counts for: a signer
    department not yet signed (the first signature holds), with how it was signed for,
    and the signer as a tagged person. One at another fingerprint, or one that counts
    for nothing (a role-shaped one among them), isn't listed."""
    departments: set[uuid.UUID] = set()
    people: set[uuid.UUID] = set()
    out: list[Signature] = []
    for e in events:
        person = _signer(e, row)
        if person is None:
            continue
        mine = [
            d
            for d in dict.fromkeys(_ids(e.data.get("departments")))
            if d in row.signer_departments and d not in departments
        ]
        own = (
            e.data.get("as_person") is True
            and person in row.signer_people
            and person not in people
        )
        if not mine and not own:
            continue
        departments |= set(mine)
        people |= {person} if own else set()
        via = _via(e.data.get("via"))
        out.append(
            Signature(
                person_id=person,
                departments=mine,
                as_person=own,
                via={d: via[d] for d in mine if d in via},
                at=e.at,
            )
        )
    return out


@dataclass(frozen=True)
class Signed:
    departments: frozenset[uuid.UUID]
    people: frozenset[uuid.UUID]


def signed(events: Sequence[EventRow], row: ContractRow) -> Signed:
    """What this version's signatures cover: one counts per department, and a tagged
    person's own counts for them (one press can count twice)."""
    found = signatures(events, row)
    return Signed(
        departments=frozenset(d for s in found for d in s.departments),
        people=frozenset(s.person_id for s in found if s.as_person),
    )


def waiting(
    bundle: Bundle, row: ContractRow
) -> tuple[list[uuid.UUID], list[uuid.UUID]]:
    """The signer departments with no signature yet, and the signer people who haven't
    signed. A person no longer a business user of the project lapses."""
    done = signed(bundle.events, row)
    departments = [d for d in row.signer_departments if d not in done.departments]
    people = [
        p
        for p in row.signer_people
        if p not in done.people and (m := bundle.people.get(p)) and m.departments
    ]
    return departments, people
