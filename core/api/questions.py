"""Questions and the inbox (ADR 0004 §5, §7): the bell, screen 6, and For you's
question card. The gate already makes every POST editor or above; who may answer is
the question's routing, checked in ``core.cr.answers``."""

import uuid
from collections.abc import Awaitable, Callable

from fastapi import APIRouter, HTTPException

from core.api.deps import (
    CurrentPerson,
    CurrentQuestion,
    DbSession,
    RequestTrace,
    Trace,
)
from core.api.problems import INVALID, documented
from core.cr import answers, department_cards, departments, explore, prototype, views
from core.cr.answers import Refused
from core.cr.bundle import load
from core.cr.schemas import AnswerIn, AskIn, AssignIn, MessageIn
from core.cr.tab_schemas import InboxItem, QuestionOut
from core.db import Session
from core.db.repos import crs, questions

router = APIRouter(prefix="/api", tags=["questions"], responses=INVALID)


async def _run[T](session: Session, work: Callable[[], Awaitable[T]]) -> T:
    """Run a write, commit it, and answer a refusal as its problem."""
    try:
        result = await work()
    except Refused as refused:
        await session.rollback()
        raise HTTPException(status_code=refused.status, detail=refused.detail) from None
    await session.commit()
    return result


async def _queue_next(session: Session, qid: str, trace: Trace) -> None:
    """After the commit: the answer that made the CR ready to explore queues the stage
    (ADR 0007 §2); one that settles it in business review queues PROTOLAB when no
    ``ok`` simulation holds its new fingerprint (ADR 0012 §8.5)."""
    question = await questions.get_question(session, qid)
    cr = await crs.get_cr(session, question.cr_id) if question else None
    if cr is None:
        return
    if cr.status == "ready_to_explore":
        await explore.enqueue(
            cr.id, request_id=trace.request_id, traceparent=trace.traceparent
        )
    elif cr.status in prototype.SIMULATES:
        await prototype.enqueue_if_needed(
            cr, request_id=trace.request_id, traceparent=trace.traceparent
        )


@router.get("/inbox", operation_id="get_inbox")
async def get_inbox(
    person: CurrentPerson, session: DbSession, project_id: uuid.UUID | None = None
) -> list[InboxItem]:
    """The caller's open questions across CRs, newest first; and, read-only
    (``can_answer`` false), those of a department they're in but don't sign off for
    that aren't assigned to them (ADR 0014 §3). An archived CR's questions are left
    out. ``project_id`` keeps one project's: the bell's."""
    items: list[InboxItem] = []
    by_cr = {q.cr_id for q in await questions.open_for(session, person.id)}
    by_cr |= set(await questions.open_in_departments(session, person.id))
    for cr_id in sorted(by_cr):
        cr = await crs.get_cr(session, cr_id)
        if cr is None or cr.archived_at is not None:  # archived: in nobody's inbox
            continue
        if project_id is not None and cr.project_id != project_id:
            continue
        bundle = await load(session, cr)
        items += [
            views.inbox_item(bundle, q, person.id)
            for q in views.waiting_on(bundle, person.id)
        ]
        items += [
            views.inbox_item(bundle, q, person.id, can_answer=False)
            for q in department_cards.department_questions(bundle, person.id)
        ]
    return sorted(items, key=lambda i: i.question.asked_at or i.raised_at, reverse=True)


@router.post(
    "/questions/{question_id}/answers",
    operation_id="answer_question",
    responses=documented(403, 404, 409),
)
async def answer_question(
    question_id: CurrentQuestion,
    body: AnswerIn,
    person: CurrentPerson,
    session: DbSession,
    trace: RequestTrace,
) -> QuestionOut:
    """403 unless the question is routed to the caller or is on their own CR; 409 once
    it's closed (for the requester answering for a department: once the department
    decided); 422 for free text on a question that takes only its options. A changed
    answer is a new answer and supersedes the decision. The requester's answer on a
    role they don't hold is ``stated`` until the department approves it."""
    out = await _run(
        session, lambda: answers.answer(session, person, question_id, body)
    )
    await _queue_next(session, question_id, trace)
    return out


@router.post(
    "/questions/{question_id}/resolution",
    operation_id="resolve_question",
    responses=documented(403, 404, 409),
)
async def resolve_question(
    question_id: CurrentQuestion,
    body: AnswerIn,
    person: CurrentPerson,
    session: DbSession,
    trace: RequestTrace,
) -> QuestionOut:
    """The requirement owner settles a dispute; 409 unless it's ``disputed``."""
    out = await _run(
        session, lambda: answers.resolve(session, person, question_id, body)
    )
    await _queue_next(session, question_id, trace)
    return out


@router.post(
    "/questions/{question_id}/department",
    operation_id="ask_department",
    responses=documented(403, 404, 409),
)
async def ask_department(
    question_id: CurrentQuestion,
    body: AskIn,
    person: CurrentPerson,
    session: DbSession,
) -> QuestionOut:
    """The requester asks a department or a person (ADR 0014 §5): a department's
    sign-off people are asked, any of whom decides; a person in the question's
    department is assigned it, and anyone else is brought in. 403 unless the caller
    owns the CR; 409 unless the question waits on them or on a department that hasn't
    answered; 422 for a department or person not the project's, or a department the
    caller signs off for."""
    return await _run(
        session, lambda: departments.ask(session, person, question_id, body)
    )


@router.post(
    "/questions/{question_id}/assign",
    operation_id="assign_question",
    responses=documented(403, 404, 409),
)
async def assign_question(
    question_id: CurrentQuestion,
    body: AssignIn,
    person: CurrentPerson,
    session: DbSession,
) -> QuestionOut:
    """A sign-off person of the question's department hands it to a member of that
    department in the project, who is asked now and decides for it (ADR 0014 §3);
    reassigning while it's unanswered is allowed. 403 unless the caller signs off for
    its department; 409 once it's answered or closed; 422 for a question with no
    department, or a person not in it."""
    return await _run(
        session,
        lambda: departments.assign_to(session, person, question_id, body.person_id),
    )


@router.post(
    "/questions/{question_id}/reroute-suggestions",
    operation_id="suggest_reroute",
    status_code=204,
    responses=documented(404),
)
async def suggest_reroute(
    question_id: CurrentQuestion,
    body: MessageIn,
    person: CurrentPerson,
    session: DbSession,
) -> None:
    """The question card's "Not mine? Suggest who": an event; nothing is rerouted."""
    await _run(session, lambda: answers.note(session, person, question_id, body.text))


@router.post(
    "/questions/{question_id}/reminders",
    operation_id="remind_question",
    status_code=204,
    responses=documented(404, 409),
)
async def remind_question(
    question_id: CurrentQuestion, person: CurrentPerson, session: DbSession
) -> None:
    """A manual reminder to the people asked; 409 once the question is answered."""
    await _run(session, lambda: answers.note(session, person, question_id, None))
