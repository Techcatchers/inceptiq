"""A question and a decision as the API shows them (ADR 0004 §7, ADR 0014 §3): its
department, assignee and who assigned it, its answers and priced options, and what
the caller may do with it."""

import uuid
from datetime import datetime

from pydantic import JsonValue

from core.cr import pricing
from core.cr.bundle import (
    Bundle,
    current,
    department_ref,
    label,
    mentionable,
    ref,
    waits_on_owner,
)
from core.cr.decision_schemas import AnswerOut, DecisionOut, RetiredNote
from core.cr.question_states import ASKABLE
from core.cr.schemas import (
    CodeRef,
    Consequence,
    PersonRef,
    QuestionStatus,
)
from core.cr.snapshot import path_of
from core.cr.tab_schemas import OptionOut, QuestionOut
from core.db.cr_rows import AnswerRow, DecisionRow, QuestionRow


def code_ref(question: QuestionRow) -> CodeRef | None:
    """Where the code raised it: ``given_against.code`` is ``{ref, lines, commit}``,
    plus the stored ``url`` on an author question, whose ``lines`` are empty.

    Note: the Explorer's questions store no ``url`` yet, so theirs is null."""
    raw = question.given_against.get("code")
    if not isinstance(raw, dict):
        return None
    lines = raw.get("lines")
    found = [n for n in lines if isinstance(n, int)] if isinstance(lines, list) else []
    url = raw.get("url")
    return CodeRef(
        path=path_of(str(raw.get("ref", ""))),
        lines=found[:5],
        url=url if isinstance(url, str) else None,
    )


def _answer(bundle: Bundle, answer: AnswerRow) -> AnswerOut | None:
    person = ref(bundle, answer.person_id)
    if person is None:
        return None
    return AnswerOut(
        person=person,
        option_id=answer.option_id,
        other_text=answer.other_text,
        at=answer.at,
        card_version=answer.card_version,
    )


def _retired(bundle: Bundle, decision: DecisionRow) -> RetiredNote | None:
    found = bundle.retired.get(decision.id) if decision.status == "retired" else None
    if found is None:
        return None
    by = found.data.get("superseded_by")
    return RetiredNote(at=found.at, superseded_by=by if isinstance(by, str) else None)


def decision_out(bundle: Bundle, decision: DecisionRow) -> DecisionOut:
    reused = decision.cr_id if decision.cr_id != bundle.cr.id else None
    return DecisionOut(
        id=decision.id,
        value=decision.value,
        by=ref(bundle, decision.decided_by),
        at=decision.decided_at,
        reused_from=reused,
        awaiting=department_ref(bundle, decision.department_id)
        if decision.status == "stated"
        else None,
        retired=_retired(bundle, decision),
    )


def _signs_off(bundle: Bundle, person: uuid.UUID) -> list[uuid.UUID]:
    member = bundle.people.get(person)
    return member.signs_off if member else []


def _assigned(
    bundle: Bundle, question: QuestionRow
) -> tuple[PersonRef | None, datetime | None]:
    """Who assigned it last, and when: its latest ``question_assigned`` event."""
    found = [
        e
        for e in bundle.events
        if e.type == "question_assigned" and e.data.get("question_id") == question.id
    ]
    if not found:
        return None, None
    who = found[-1].actor.removeprefix("person:")
    return ref(bundle, uuid.UUID(who)) if who != found[-1].actor else None, found[-1].at


def option_out(raw: JsonValue, fingerprint: str | None) -> OptionOut:
    option = raw if isinstance(raw, dict) else {}
    consequence, label = option.get("consequence"), option.get("label")
    detail = option.get("detail")
    return OptionOut(
        id=str(option.get("id", "")),
        label=label if isinstance(label, str) else None,
        text=str(option.get("text", "")),
        detail=detail if isinstance(detail, str) else None,
        consequence=Consequence.model_validate(consequence) if consequence else None,
        priced=pricing.visible(raw, fingerprint),
    )


def question_out(
    bundle: Bundle, question: QuestionRow, caller: uuid.UUID | None
) -> QuestionOut:
    latest = current(bundle.answers.get(question.id, ()))
    mine = latest.get(caller) if caller else None
    decision = bundle.decisions.get(question.decision_id or "")
    status: QuestionStatus = question.status  # pyright: ignore[reportAssignmentType]
    fp = bundle.cr.fingerprint
    options = [option_out(raw, fp) for raw in question.options]
    priced = [o.priced for o in options if o.priced]
    assigned = _assigned(bundle, question)  # validated once, current only
    return QuestionOut(
        id=question.id,
        label=label(question),
        key=question.key,
        text=question.text,
        why=question.why,
        blocking=question.blocking,
        status=status,
        department=department_ref(bundle, question.department_id),
        assignee=ref(bundle, question.assignee_id),
        assigned_by=assigned[0],
        assigned_at=assigned[1],
        routing_reason=question.routing_reason,
        routed_to=[r for p in question.routed_to if (r := ref(bundle, p))],
        asked_at=question.asked_at,
        options=options,
        my_answer=_answer(bundle, mine) if mine else None,
        answers=[a for row in latest.values() if (a := _answer(bundle, row))],
        decision=decision_out(bundle, decision) if decision else None,
        code=code_ref(question),
        can_ask_department=caller == bundle.cr.owner_id and question.status in ASKABLE,
        mentionable=caller == bundle.cr.owner_id
        and mentionable(question, bundle.cr.owner_id, bundle.owner.signs_off),
        can_assign=caller is not None
        and question.department_id is not None
        and question.status in ASKABLE
        and not waits_on_owner(question, bundle.cr.owner_id)
        and question.department_id in _signs_off(bundle, caller),
        rank=priced[0].changed_share if priced else 0.0,
        consequence_unit=priced[0].unit if priced else None,
        consequences_stale=not priced
        and any(isinstance(o, dict) and o.get("priced") for o in question.options),
    )
