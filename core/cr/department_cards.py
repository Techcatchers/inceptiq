"""For you's department cards and the CR page's approved-alone line (ADR 0014 §3, §4,
§5): the owner's "no one signs off" and unmatched-floor cards, a member's read-only
department card, the latest mentions, and what a member sees but can't answer yet.
Pure; ``views`` places them."""

import uuid

from core.cr.bundle import (
    Bundle,
    answers_for,
    department_ref,
    label,
    person_ref,
    ref,
    waits_on_owner,
)
from core.cr.for_you import (
    DepartmentCard,
    MentionedCard,
    NoSignOffCard,
)
from core.cr.involved import mentioned
from core.cr.question_states import DONE, WAITING
from core.cr.schemas import ApprovedAlone, UnmatchedFloor
from core.db.cr_rows import ContractRow, QuestionRow
from core.risk.rubric import Label


def _composer(bundle: Bundle) -> dict[uuid.UUID, MentionedCard]:
    """The people the composer mentioned that no question went to: "mentioned you",
    by the owner when the request was made."""
    cr = bundle.cr
    given = {p for q in bundle.questions for p in [*q.routed_to, q.assignee_id] if p}
    return {
        p: MentionedCard(
            by=person_ref(bundle.owner),
            department=None,
            person=ref(bundle, p),
            text=cr.text,
            at=cr.created_at,
        )
        for p in cr.auto_route_people
        if p not in given
    }


def _mentions(bundle: Bundle) -> list[tuple[MentionedCard, uuid.UUID]]:
    """The latest mention per department or person that asked nothing (ADR 0010 §2,
    ADR 0014 §5), the composer's first, each with whom it is for, until the CR is
    approved for dev or closed."""
    if bundle.cr.status in DONE:
        return []
    found = _composer(bundle)
    for event in bundle.events:
        if event.type != "message":
            continue
        for m in mentioned(event.data.get("mentions")):
            target = m.department_id or m.person_id
            if target is None:
                continue  # a mention from before ADR 0014: its event says it
            found.pop(target, None)
            if not m.asked:
                found[target] = MentionedCard(
                    by=person_ref(bundle.owner),
                    department=department_ref(bundle, m.department_id),
                    person=ref(bundle, m.person_id),
                    text=str(event.data.get("text", "")),
                    at=event.at,
                )
    return [(card, target) for target, card in found.items()]


def mine_mentions(bundle: Bundle, caller: uuid.UUID) -> list[MentionedCard]:
    me = bundle.people.get(caller)
    if me is None or caller == bundle.cr.owner_id:
        return []
    return [c for c, t in _mentions(bundle) if t == caller or t in me.departments]


def _signers_of(bundle: Bundle, department: uuid.UUID) -> bool:
    return any(department in p.signs_off for p in bundle.people.values())


def no_sign_off(bundle: Bundle) -> list[NoSignOffCard]:
    """Each department something waits on that nobody in the project signs off for:
    its questions nobody was asked, a mention, or its contract signature."""
    labels: dict[uuid.UUID, list[str]] = {}
    for q in bundle.questions:
        if q.status in {"routed", "stated"} and not q.routed_to and q.department_id:
            labels.setdefault(q.department_id, []).append(label(q))
    for card, target in _mentions(bundle):
        if card.department is not None and not _signers_of(bundle, target):
            labels.setdefault(target, [])
    row = bundle.contract
    signing: set[uuid.UUID] = (
        set(row.signer_departments) if row and row.status == "in_sign_off" else set()
    )
    unsigned = {d for d in signing if not _signers_of(bundle, d)}
    out: list[NoSignOffCard] = []
    for department in [*labels, *(d for d in unsigned if d not in labels)]:
        named = department_ref(bundle, department)
        if named is not None:
            out.append(
                NoSignOffCard(
                    department=named,
                    question_labels=labels.get(department, []),
                    unsigned=department in unsigned,
                )
            )
    return out


def department_questions(bundle: Bundle, caller: uuid.UUID) -> list[QuestionRow]:
    """The questions of the caller's departments that they can see but not answer
    (``answers_for``, the answer route's rule): they don't sign off for it, and it
    isn't assigned to them while they're in it (ADR 0014 §3)."""
    me = bundle.people.get(caller)
    if me is None or caller == bundle.cr.owner_id:
        return []
    return [
        q
        for q in bundle.questions
        if q.department_id in me.departments
        and q.status in WAITING | {"routed"}
        and not waits_on_owner(q, bundle.cr.owner_id)  # the requester's still
        and not answers_for(bundle, q, caller)
    ]


def department_cards(bundle: Bundle, caller: uuid.UUID) -> list[DepartmentCard]:
    by_department: dict[uuid.UUID, list[QuestionRow]] = {}
    for q in department_questions(bundle, caller):
        if q.department_id is not None:
            by_department.setdefault(q.department_id, []).append(q)
    out: list[DepartmentCard] = []
    for department, asked in by_department.items():
        named = department_ref(bundle, department)
        assignee = next((q.assignee_id for q in asked if q.assignee_id), None)
        if named is not None:
            out.append(
                DepartmentCard(
                    department=named,
                    question_labels=[label(q) for q in asked],
                    assignee=ref(bundle, assignee),
                )
            )
    return out


def frozen_floors(row: ContractRow) -> list[UnmatchedFloor]:
    """The version's unmatched floors as frozen at build, never re-derived."""
    return [UnmatchedFloor.model_validate(f.model_dump()) for f in row.unmatched_floors]


def approved_alone(bundle: Bundle) -> ApprovedAlone | None:
    """The current version's frozen "approved alone": its level and floors as built."""
    row = bundle.contract
    if row is None or row.approved_alone_level is None:
        return None
    level: Label = row.approved_alone_level  # pyright: ignore[reportAssignmentType]
    return ApprovedAlone(level=level, unmatched_floors=frozen_floors(row))
