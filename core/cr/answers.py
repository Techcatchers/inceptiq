"""Answers (ADR 0004 §5, ADR 0010 §2): answer → decision → fingerprint → re-score →
transition.

A department's question is answered by its sign-off people in the project and by its
assignee (ADR 0014 §3), each deciding for the department; the rest of the department
can't (403). The requester may answer any question of their CR. An authority's answer
(a sign-off person, the assignee, or the requester on their own question or one of a
department they sign off for) confirms the question and writes the decision; two
authorities who differ make it ``disputed``, and the requirement owner resolves it.
The requester's answer for a department they don't sign off for is ``stated``: in
force for this CR until the department approves it or chooses another. A changed
answer is a new row, and supersedes the decision. Every write happens in the caller's
transaction.
"""

import uuid
from dataclasses import dataclass

from pydantic import JsonValue

from core.cr import authors
from core.cr.bundle import ARCHIVED, as_person, current, label, load, may_answer
from core.cr.loop import reopen, settle
from core.cr.question_states import DONE, SUPERSEDED
from core.cr.question_view import question_out
from core.cr.schemas import AnswerIn
from core.cr.tab_schemas import QuestionOut
from core.db import Session
from core.db.cr_rows import CrRow, NewEvent, QuestionRow
from core.db.repos import business_users, crs, departments, questions
from core.db.rows import Member, Person
from core.knowledge import ledger
from core.logging import get_logger

ANSWERABLE = frozenset({"asked", "answered", "disputed", "confirmed", "stated"})
"""Statuses an authority may (re)answer in; ``confirmed`` changes the answer, and
``stated`` approves the requester's (the same answer) or replaces it. The requester
deciding may answer ``routed`` and ``proposed`` too."""
STATABLE = frozenset({"routed", "proposed", "asked", "stated"})
"""Statuses the requester may state an answer in: until its authority decides."""
log = get_logger("core.cr")


class Refused(Exception):  # noqa: N818 - a refusal, mapped to its status by the API
    def __init__(self, status: int, detail: str) -> None:
        super().__init__(detail)
        self.status = status
        self.detail = detail


@dataclass(frozen=True)
class Choice:
    value: str
    rules: dict[str, JsonValue] | None
    option_id: str | None


REOPENS = frozenset({"ready_to_explore", "exploring", "in_business_review"})
"""Where a disputed blocking answer sends the CR back to waiting for answers."""


def _choice(question: QuestionRow, body: AnswerIn) -> Choice:
    if body.other_text is not None and authors.is_author_question(question.key):
        raise Refused(422, f"{label(question)} needs one of its options")
    if body.other_text is not None:
        return Choice(value=body.other_text, rules=None, option_id=None)
    for raw in question.options:
        if isinstance(raw, dict) and raw.get("id") == body.option_id:
            rules = raw.get("rules")
            return Choice(
                value=str(raw.get("text", "")),
                rules=rules if isinstance(rules, dict) else None,
                option_id=body.option_id,
            )
    raise Refused(422, f"{body.option_id!r} isn't one of {label(question)}'s options")


async def locked(session: Session, qid: str) -> tuple[QuestionRow, CrRow]:
    """The question and its CR, both locked for this transaction: every write to a
    question (an answer, a resolution, a note, ask and assign) comes through here.

    Raises:
        Refused: 404 no such question; 409 while its CR is archived.
    """
    question = await questions.get_question(session, qid)
    if question is None:
        raise Refused(404, "No such question")
    cr = await crs.get_cr(session, question.cr_id, for_update=True)
    locked = await questions.get_question(session, qid, for_update=True)
    assert cr is not None  # noqa: S101 - the foreign key
    if cr.archived_at is not None:
        raise Refused(409, ARCHIVED)
    assert locked is not None  # noqa: S101 - read just above, in this transaction
    return locked, cr


async def view(session: Session, cr: CrRow, qid: str, caller: uuid.UUID) -> QuestionOut:
    bundle = await load(session, cr)
    question = next(q for q in bundle.questions if q.id == qid)
    return question_out(bundle, question, caller)


def _authority(question: QuestionRow, owner: uuid.UUID, person: Member) -> bool:
    """Whether ``person``'s answer decides: the requester's on their own question or
    one of a department they sign off for; anyone else's always (``may_answer``
    let them in)."""
    department = question.department_id
    if person.id != owner:
        return True
    return department is None or department in person.signs_off


async def _named(session: Session, cr: CrRow, question: QuestionRow) -> str:
    """The question's department by name, for a refusal."""
    found = await departments.list_departments(session, cr.org_id)
    return next(
        (d.name for d in found if d.id == question.department_id), "Its department"
    )


async def _picks(
    session: Session, cr: CrRow, question: QuestionRow
) -> set[tuple[str | None, str | None]]:
    """The current picks that count towards a dispute: the requester's only when
    their answer decides, so a stated answer never disputes (ADR 0010 §2)."""
    latest = current(await questions.list_answers(session, [question.id]))
    members = await business_users.list_members(session, cr.org_id, cr.project_id)
    people = {p.id: p for p in members}
    owner = people.get(cr.owner_id)
    owner_decides = owner is not None and _authority(question, cr.owner_id, owner)
    return {
        (a.option_id, a.other_text)
        for person, a in latest.items()
        if person != cr.owner_id or owner_decides
    }


async def answer(
    session: Session, caller: Person, qid: str, body: AnswerIn
) -> QuestionOut:
    """Record the caller's answer and settle the CR.

    Raises:
        Refused: 404 no such question, 403 neither routed to the caller nor their
            CR, 409 not open for answers (for the requester's stated answer: once its
            authority decided), 422 not one of its options.
    """
    question, cr = await locked(session, qid)
    owner = caller.id == cr.owner_id
    me = await business_users.member(session, cr.org_id, cr.project_id, caller.id)
    if not may_answer(question, cr.owner_id, me, cr.auto_route_people):
        raise Refused(403, "This question isn't yours to answer")
    decides = _authority(question, cr.owner_id, me)
    if not decides and cr.status in DONE:
        raise Refused(409, f"{cr.id} is {cr.status}: a stated answer can't join it")
    if decides:
        allowed = ANSWERABLE | {"routed", "proposed"} if owner else ANSWERABLE
    else:
        allowed = STATABLE
    if question.status not in allowed:
        if not decides and question.status in {"confirmed", "disputed"}:
            detail = f"{await _named(session, cr, question)} has already decided {label(question)}"
            raise Refused(409, detail)
        raise Refused(409, f"{label(question)} is {question.status}")
    choice = _choice(question, body)
    await questions.add_answer(
        session,
        org_id=cr.org_id,
        qid=qid,
        person_id=caller.id,
        option_id=choice.option_id,
        other_text=body.other_text,
        card_version=cr.card_version,
    )
    await crs.add_event(
        session,
        cr.org_id,
        cr.id,
        NewEvent(
            type="message",
            actor=as_person(caller.id),
            data={"answer": {"label": label(question), "text": choice.value}},
        ),
    )
    log.info("question.answered", cr_id=cr.id, outcome="ok")
    if not decides:
        await ledger.record(
            session,
            org_id=cr.org_id,
            question=question,
            value=choice.value,
            rules=choice.rules,
            by=caller.id,
            status="stated",
        )
    elif len(await _picks(session, cr, question)) > 1:
        await ledger.dispute(session, question)
        if question.blocking and cr.status in REOPENS:
            reason = f"{label(question)} is disputed"
            cr = await reopen(session, cr, actor=as_person(caller.id), reason=reason)
    else:
        decided = await ledger.record(
            session,
            org_id=cr.org_id,
            question=question,
            value=choice.value,
            rules=choice.rules,
            by=caller.id,
        )
        if authors.is_author_question(question.key):
            await authors.apply(session, cr, question, decided, choice.option_id)
    cr = await settle(session, cr, actor=as_person(caller.id))
    return await view(session, cr, qid, caller.id)


async def resolve(
    session: Session, caller: Person, qid: str, body: AnswerIn
) -> QuestionOut:
    """The requirement owner settles a dispute.

    Raises:
        Refused: 404, 403 unless the caller owns the CR, 409 unless it's disputed.
    """
    question, cr = await locked(session, qid)
    if caller.id != cr.owner_id:
        raise Refused(403, "Only the requirement owner settles a dispute")
    if question.status != "disputed":
        raise Refused(409, f"{label(question)} isn't disputed")
    choice = _choice(question, body)
    decided = await ledger.record(
        session,
        org_id=cr.org_id,
        question=question,
        value=choice.value,
        rules=choice.rules,
        by=caller.id,
    )
    if authors.is_author_question(question.key):
        await authors.apply(session, cr, question, decided, choice.option_id)
    cr = await settle(session, cr, actor=as_person(caller.id))
    return await view(session, cr, qid, caller.id)


async def note(session: Session, caller: Person, qid: str, text: str | None) -> None:
    """ "Not mine?" (with ``text``) or a reminder (without): one event, nothing
    rerouted and nobody else asked.

    Raises:
        Refused: 404; 403 for a "Not mine?" from someone it isn't routed to, or a
            reminder from anyone but the owner; 409 for a question an edit closed,
            or when a reminder finds the question no longer waiting.
    """
    question, cr = await locked(session, qid)
    if question.status == SUPERSEDED:
        raise Refused(409, f"{label(question)} was closed when the request was edited")
    if text is not None and caller.id not in question.routed_to:
        raise Refused(403, "Only the people it's routed to can say it isn't theirs")
    if text is None and caller.id != cr.owner_id:
        raise Refused(403, "Only the requirement owner sends a reminder")
    if text is None and question.status not in {"asked", "disputed", "stated"}:
        raise Refused(409, f"{label(question)} isn't waiting on anyone")
    kind = "reroute_suggested" if text is not None else "reminded"
    await crs.add_event(
        session,
        cr.org_id,
        cr.id,
        NewEvent(
            type=kind,
            actor=as_person(caller.id),
            reason=text or f"Reminded about {label(question)}",
            data={"question_id": qid},
        ),
    )
