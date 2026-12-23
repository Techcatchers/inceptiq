"""Bringing a department or a person in (ADR 0010 §2, ADR 0014 §3 and §5): the
requester's **Ask** on a proposal, a tag from the question card and an @mention in a
reply, and a sign-off person's **Assign**. Departments and people come from lists the
web shows (the project's departments and business users), never from a reply's text,
and no model reads them.

- A department means its **sign-off people** in the project: asking it sends the
  question to them, any of whom decides.
- A person tag, or a sign-off person's Assign, **assigns** a department's question to
  one member of it: ``assignee_id``, ``routed_to = [them]``, ``asked``, outside the
  per-person cap (a deliberate act, like approvals). A person with nothing to assign is
  still recorded, for their For you card and their signature (ADR 0014 §4).
"""

import uuid
from collections import Counter
from collections.abc import Mapping, Sequence
from datetime import UTC, datetime

from pydantic import JsonValue

from core.cr.answers import Refused, locked, view
from core.cr.bundle import as_person, label, mentionable, waits_on_owner
from core.cr.loop import move, settle
from core.cr.members import holders
from core.cr.question_states import ASKABLE, WAITING
from core.cr.schemas import AskIn, MentionIn
from core.cr.tab_schemas import QuestionOut
from core.db import Session
from core.db.cr_rows import CrRow, NewEvent, QuestionRow
from core.db.repos import business_users, crs, questions
from core.db.repos import departments as listing
from core.db.rows import Member, Person
from core.logging import get_logger
from core.risk.routing import PER_PERSON, Dept, signers

log = get_logger("core.cr")
type People = Mapping[uuid.UUID, Member]


async def _people(session: Session, cr: CrRow) -> dict[uuid.UUID, Member]:
    found = await business_users.list_members(session, cr.org_id, cr.project_id)
    return {p.id: p for p in found}


async def _department(
    session: Session, cr: CrRow, people: People, department_id: uuid.UUID
) -> Dept:
    """One of the project's departments: held by at least one of its business users.

    Raises:
        Refused: 422, it isn't.
    """
    held = {d for p in people.values() for d in p.departments}
    found = {d.id: d for d in await listing.list_departments(session, cr.org_id)}
    if department_id not in held or department_id not in found:
        raise Refused(422, "That department isn't one of this project's")
    return Dept(id=department_id, name=found[department_id].name)


def _member(cr: CrRow, people: People, person_id: uuid.UUID) -> Member:
    """A business user of the project other than the requester.

    Raises:
        Refused: 422, they aren't.
    """
    person = people.get(person_id)
    if person is None or not person.departments or person.id == cr.owner_id:
        raise Refused(422, "Tag one of this project's people, other than yourself")
    return person


async def _in_sign_off(session: Session, cr: CrRow) -> CrRow:
    """A tag or an Ask during sign-off ends in ``settle``: a signer it adds supersedes
    the version (ADR 0014 §4)."""
    if cr.status != "awaiting_approvals":
        return cr
    return await settle(session, cr, actor=as_person(cr.owner_id))


async def send(
    session: Session, cr: CrRow, question: QuestionRow, department: Dept
) -> bool:
    """Route ``question`` to the department's sign-off people but the requester, any
    of whom may decide; ``asked`` when one of them has room under the cap, otherwise
    ``routed`` (nobody signing off: the owner's card says so). Returns whether it was
    asked now."""
    people = await _people(session, cr)
    to = list(signers(department.id, holders(list(people.values())), cr.owner_id))
    existing = await questions.list_questions(session, cr.id)
    load = Counter(
        p
        for q in existing
        if q.status in WAITING and q.id != question.id
        for p in q.routed_to
    )
    asked = any(load[p] < PER_PERSON for p in to)
    await questions.update_question(
        session,
        question.id,
        department_id=department.id,
        assignee_id=None,
        routed_to=to,
        routing_reason=f"the requester asked {department.name}",
        status="asked" if asked else "routed",
        asked_at=datetime.now(UTC) if asked else None,
    )
    await crs.add_event(
        session,
        cr.org_id,
        cr.id,
        NewEvent(
            type="department_asked",
            actor=as_person(cr.owner_id),
            reason=f"Asked {department.name} about {label(question)}",
            data={"question_id": question.id, "department_id": str(department.id)},
        ),
    )
    log.info("question.routed", cr_id=cr.id, outcome="ok")
    if asked:
        log.info("question.asked", cr_id=cr.id, outcome="ok")
    return asked


async def assign(
    session: Session,
    cr: CrRow,
    question: QuestionRow,
    assignee: Member,
    by: uuid.UUID,
    *,
    tag: bool = False,
) -> None:
    """Hand ``question`` to one member of its department: they're asked now, and
    decide for the department (ADR 0014 §3). One ``question_assigned`` event; ``tag``
    marks the requester's tag of them (a mention or the card's Ask), which makes them
    a signer, never a sign-off person's Assign."""
    department = question.department_id
    await questions.update_question(
        session,
        question.id,
        assignee_id=assignee.id,
        routed_to=[assignee.id],
        routing_reason=f"assigned to {assignee.display_name}",
        status="asked",
        asked_at=datetime.now(UTC),
    )
    await crs.add_event(
        session,
        cr.org_id,
        cr.id,
        NewEvent(
            type="question_assigned",
            actor=as_person(by),
            reason=f"Assigned {label(question)} to {assignee.display_name}",
            data={
                "question_id": question.id,
                "department_id": str(department) if department else None,
                "assignee": str(assignee.id),
                "tagged": tag,
            },
        ),
    )
    log.info("question.assigned", cr_id=cr.id, question_id=question.id, outcome="ok")


async def _tagged(
    session: Session, cr: CrRow, question: QuestionRow, person: Member
) -> None:
    """A person tag from the card on a question outside their departments: recorded,
    so they're brought in (a For you card, their signature), nothing assigned."""
    await crs.add_event(
        session,
        cr.org_id,
        cr.id,
        NewEvent(
            type="department_asked",
            actor=as_person(cr.owner_id),
            reason=f"Asked {person.display_name} about {label(question)}",
            data={"question_id": question.id, "person_id": str(person.id)},
        ),
    )
    log.info("cr.person_mentioned", cr_id=cr.id, outcome="ok", attrs={"asked": 0})


async def ask(session: Session, caller: Person, qid: str, body: AskIn) -> QuestionOut:
    """The question card's **Ask**: a department (its sign-off people) or a person
    (assigned, as a reply's mention, when it's ``mentionable`` and a department's they're
    in; tagged otherwise).

    Raises:
        Refused: 404; 403 unless the caller owns the CR; 409 unless it waits on them
            or on a department that hasn't answered; 422 for a department or person
            not the project's, or a department the caller signs off for.
    """
    question, cr = await locked(session, qid)
    if caller.id != cr.owner_id:
        raise Refused(403, "Only the requirement owner asks a department or a person")
    if question.status not in ASKABLE:
        raise Refused(409, f"{label(question)} is {question.status}")
    people = await _people(session, cr)
    if body.department_id is not None:
        department = await _department(session, cr, people, body.department_id)
        if department.id in people[caller.id].signs_off:
            raise Refused(
                422, f"You sign off for {department.name}: answer it yourself"
            )
        asked = await send(session, cr, question, department)
    else:
        assert body.person_id is not None  # noqa: S101 - AskIn holds exactly one
        person = _member(cr, people, body.person_id)
        own = people[caller.id].signs_off
        asked = question.department_id in person.departments and mentionable(
            question, cr.owner_id, own
        )  # as a reply's mention: else a personal tag
        if asked:
            await assign(session, cr, question, person, caller.id, tag=True)
        else:
            await _tagged(session, cr, question, person)
    if asked and cr.status == "needs_clarification":
        cr = await move(session, cr, "awaiting_answers", actor=as_person(caller.id))
    cr = await _in_sign_off(session, cr)
    return await view(session, cr, qid, caller.id)


async def assign_to(
    session: Session, caller: Person, qid: str, person_id: uuid.UUID
) -> QuestionOut:
    """A sign-off person's **Assign** (``POST /api/questions/{id}/assign``); reassigning
    while it's unanswered is allowed.

    Raises:
        Refused: 404; 422 when it has no department, the person isn't a business
            user in it, or the person is the CR's requester; 403 unless the caller signs off for its department in the
            project; 409 once it's answered or closed.
    """
    question, cr = await locked(session, qid)
    department = question.department_id
    if department is None:
        raise Refused(422, f"{label(question)} is the requester's, not a department's")
    people = await _people(session, cr)
    me = people.get(caller.id)
    if me is None or department not in me.signs_off:
        raise Refused(403, "Only its department's sign-off people assign it")
    if question.status not in ASKABLE:
        raise Refused(409, f"{label(question)} is {question.status}")
    if waits_on_owner(question, cr.owner_id):  # requester-first (ADR 0010 §2)
        raise Refused(409, f"{label(question)} waits on the requester first")
    if person_id == cr.owner_id:  # her answer would be stated, not decided
        raise Refused(422, "The requester can't be assigned her own request's question")
    assignee = people.get(person_id)
    if assignee is None or department not in assignee.departments:
        raise Refused(422, "Assign it to a member of its department in this project")
    await assign(session, cr, question, assignee, caller.id)
    if cr.status == "needs_clarification":
        cr = await move(session, cr, "awaiting_answers", actor=as_person(caller.id))
    return await view(session, cr, qid, caller.id)


async def _mention_department(
    session: Session, cr: CrRow, people: People, department_id: uuid.UUID
) -> tuple[list[str], bool]:
    department = await _department(session, cr, people, department_id)
    own = people[cr.owner_id].signs_off if cr.owner_id in people else []
    waiting = [
        q
        for q in await questions.list_questions(session, cr.id)
        if q.department_id == department.id and mentionable(q, cr.owner_id, own)
    ]
    any_asked = False
    for question in waiting:
        any_asked = await send(session, cr, question, department) or any_asked
    log.info(
        "cr.department_mentioned",
        cr_id=cr.id,
        outcome="ok",
        attrs={"kind": "department", "asked": len(waiting)},
    )
    return [q.id for q in waiting], any_asked


async def _mention_person(
    session: Session, cr: CrRow, people: People, person_id: uuid.UUID
) -> list[str]:
    person = _member(cr, people, person_id)
    own = people[cr.owner_id].signs_off if cr.owner_id in people else []
    waiting = [
        q
        for q in await questions.list_questions(session, cr.id)
        if q.department_id in person.departments and mentionable(q, cr.owner_id, own)
    ]
    for question in waiting:
        await assign(session, cr, question, person, cr.owner_id, tag=True)
    log.info(
        "cr.person_mentioned",
        cr_id=cr.id,
        outcome="ok",
        attrs={"asked": len(waiting)},
    )
    return [q.id for q in waiting]


async def mention(
    session: Session, cr: CrRow, mentions: Sequence[MentionIn]
) -> tuple[CrRow, list[JsonValue]]:
    """A reply's @mentions, from the requirement owner (the caller checks): a
    department asks every ``mentionable`` question of it, as the card's Ask does; a
    person is assigned every ``mentionable`` question of a department they're in. A
    ``needs_clarification`` CR with a question asked moves to ``awaiting_answers``
    once. Returns the CR and ``[{department_id | person_id, asked: [question_id]}]``
    for the reply's event; one that asked nothing is still recorded (their For you
    card).

    Raises:
        Refused: 422 for a department or person not the project's.
    """
    out: list[JsonValue] = []
    people = await _people(session, cr)
    any_asked = False
    for m in mentions:
        if m.department_id is not None:
            ids, asked = await _mention_department(session, cr, people, m.department_id)
            any_asked = any_asked or asked
            out.append({"department_id": str(m.department_id), "asked": list(ids)})
        else:
            assert m.person_id is not None  # noqa: S101 - MentionIn holds exactly one
            ids = await _mention_person(session, cr, people, m.person_id)
            any_asked = any_asked or bool(ids)
            out.append({"person_id": str(m.person_id), "asked": list(ids)})
    if any_asked and cr.status == "needs_clarification":
        cr = await move(session, cr, "awaiting_answers", actor=as_person(cr.owner_id))
    return cr, out
