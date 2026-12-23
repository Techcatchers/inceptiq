"""A CR's questions and their answers (ADR 0004 §2, §5). Writes flush; the caller
commits. An answer is never changed: a changed answer is a new row."""

import uuid
from collections.abc import Sequence
from datetime import datetime

from pydantic import JsonValue
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from core.db.cr_models import AnswerTable, CrTable, QuestionTable
from core.db.cr_rows import AnswerRow, NewQuestion, QuestionRow
from core.db.people_models import BusinessUserDepartmentTable, BusinessUserTable

OPEN = ("routed", "asked", "proposed", "answered", "disputed", "stated")
"""Statuses still waiting on a person: ``stated`` waits on its department's
approval."""


def question_id(cr_id: str, seq: int) -> str:
    """``Q-1044-01`` for CR-1044's first question."""
    return f"Q-{cr_id.removeprefix('CR-')}-{seq:02d}"


async def add_question(
    session: AsyncSession, org_id: uuid.UUID, cr_id: str, question: NewQuestion
) -> QuestionRow:
    row = QuestionTable(
        id=question_id(cr_id, question.seq),
        org_id=org_id,
        cr_id=cr_id,
        **question.model_dump(),
    )
    session.add(row)
    await session.flush()
    return QuestionRow.model_validate(row)


async def list_questions(
    session: AsyncSession, cr_id: str, *, superseded: bool = False
) -> list[QuestionRow]:
    """The CR's questions by ``seq``. Without ``superseded``, the ones an edit closed
    unanswered are left out: every reader sees the request as it now reads, a
    simulation's one guess round included (``asking`` reads them all for ``seq``)."""
    query = select(QuestionTable).where(QuestionTable.cr_id == cr_id)
    if not superseded:
        query = query.where(QuestionTable.status != "superseded")
    rows = await session.scalars(query.order_by(QuestionTable.seq))
    return [QuestionRow.model_validate(row) for row in rows]


async def get_question(
    session: AsyncSession, qid: str, *, for_update: bool = False
) -> QuestionRow | None:
    query = select(QuestionTable).where(QuestionTable.id == qid)
    row = await session.scalar(query.with_for_update() if for_update else query)
    return QuestionRow.model_validate(row) if row else None


async def update_question(
    session: AsyncSession,
    qid: str,
    **changes: str | datetime | list[JsonValue] | list[uuid.UUID] | uuid.UUID | None,
) -> QuestionRow:
    """Set ``status``, ``decision_id``, ``asked_at``, ``options``, the routing
    (``department_id``, ``routed_to``, ``routing_reason``) or ``assignee_id``."""
    await session.execute(
        update(QuestionTable).where(QuestionTable.id == qid).values(changes)
    )
    found = await get_question(session, qid)
    assert found is not None, qid  # noqa: S101 - the caller loaded it in this transaction
    return found


async def open_for(session: AsyncSession, person_id: uuid.UUID) -> list[QuestionRow]:
    """Every open question routed to ``person_id``, across CRs, newest first."""
    rows = await session.scalars(
        select(QuestionTable)
        .where(
            QuestionTable.routed_to.contains([person_id]),
            QuestionTable.status.in_(OPEN),
        )
        .order_by(QuestionTable.asked_at.desc().nulls_last(), QuestionTable.id)
    )
    return [QuestionRow.model_validate(row) for row in rows]


async def open_in_departments(session: AsyncSession, person_id: uuid.UUID) -> list[str]:
    """The CRs with an open question of a department ``person_id`` is in but doesn't
    sign off for, in the CR's project (ADR 0014 §3: they see it, read-only)."""
    rows = await session.scalars(
        select(QuestionTable.cr_id)
        .join(CrTable, CrTable.id == QuestionTable.cr_id)
        .join(
            BusinessUserTable,
            (BusinessUserTable.project_id == CrTable.project_id)
            & (BusinessUserTable.person_id == person_id),
        )
        .join(
            BusinessUserDepartmentTable,
            (BusinessUserDepartmentTable.business_user_id == BusinessUserTable.id)
            & (BusinessUserDepartmentTable.department_id == QuestionTable.department_id)
            & ~BusinessUserDepartmentTable.signs_off,
        )
        .where(QuestionTable.status.in_(OPEN), QuestionTable.status != "proposed")
        .distinct()
    )
    return list(rows)


async def add_answer(  # noqa: PLR0913 - one column each
    session: AsyncSession,
    *,
    org_id: uuid.UUID,
    qid: str,
    person_id: uuid.UUID,
    option_id: str | None,
    other_text: str | None,
    card_version: int,
) -> AnswerRow:
    row = AnswerTable(
        org_id=org_id,
        question_id=qid,
        person_id=person_id,
        option_id=option_id,
        other_text=other_text,
        card_version=card_version,
    )
    session.add(row)
    await session.flush()
    await session.refresh(row)
    return AnswerRow.model_validate(row)


async def list_answers(
    session: AsyncSession, question_ids: Sequence[str]
) -> list[AnswerRow]:
    """Oldest first; a person's latest row is their current answer."""
    rows = await session.scalars(
        select(AnswerTable)
        .where(AnswerTable.question_id.in_(question_ids))
        .order_by(AnswerTable.at, AnswerTable.id)
    )
    return [AnswerRow.model_validate(row) for row in rows]
