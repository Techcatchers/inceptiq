"""What a CR asks of whom, per person (ADR 0004 §5, ADR 0010 §3): the questions waiting
on the caller this round, and what the request as a whole waits on. Pure: a ``Bundle``
in. For you (``views``) and the stage (``stage``) both read it."""

import uuid

from core.cr import pricing
from core.cr.bundle import Bundle, answers_for, stale_route
from core.cr.question_states import WAITING
from core.db.cr_rows import QuestionRow
from core.risk.routing import PER_PERSON, Pending, this_round


def approvals(bundle: Bundle, caller: uuid.UUID) -> list[QuestionRow]:
    """Answers the requester stated that the caller's department is asked to approve:
    outside the cap (ADR 0010 §3)."""
    return [
        q
        for q in bundle.questions
        if q.status == "stated"
        and caller in q.routed_to
        and caller != bundle.cr.owner_id
        and answers_for(bundle, q, caller)
    ]


def mine(bundle: Bundle, caller: uuid.UUID) -> list[QuestionRow]:
    """Questions waiting on the caller this round: at most ``PER_PERSON``, by the
    simulation's rank, then most money at stake, then blocking (ADR 0004 §5, ADR 0012
    §8.7); proposals count; then the approvals asked of them. Only what the caller may
    answer (``answers_for``); a question whose assignee or mentioned people left goes
    back to its department's sign-off people (``stale_route``)."""
    me = bundle.people.get(caller)
    signs = set(me.signs_off) if me else set[uuid.UUID]()
    waiting = [
        q
        for q in bundle.questions
        if q.status in WAITING
        and (
            caller in q.routed_to
            or (stale_route(bundle, q) and q.department_id in signs)
        )
        and answers_for(bundle, q, caller)
        and (q.status == "disputed" or caller not in answered_by(bundle, q))
    ]
    pending = [
        Pending(
            id=q.id,
            routed_to=(caller,),
            money_at_stake_cents=pricing.money(q.options),
            blocking=q.blocking,
            rank=pricing.rank(q.options, bundle.cr.fingerprint),
        )
        for q in waiting
    ]
    order = this_round(pending, PER_PERSON)
    by_id = {q.id: q for q in waiting}
    return [by_id[qid] for qid in order] + approvals(bundle, caller)


def answered_by(bundle: Bundle, question: QuestionRow) -> set[uuid.UUID]:
    return {a.person_id for a in bundle.answers.get(question.id, ())}


def waiting_open(bundle: Bundle) -> list[QuestionRow]:
    """What the request waits on (the owner's waiting card's ``open``): every question
    waiting on an answer, then the stated answers sent to a department for approval."""
    owner = bundle.cr.owner_id
    approving = [q for q in bundle.questions if q.status == "stated"]
    waiting = [q for q in bundle.questions if q.status in WAITING]
    return waiting + [q for q in approving if q.routed_to not in ([], [owner])]
