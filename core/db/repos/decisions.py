"""Decisions (PRD 05 §2, ADR 0004 §5): what an authority settled, reusable across CRs
by key. Writes flush; the caller commits."""

import uuid
from collections.abc import Sequence
from datetime import datetime

from sqlalchemy import Select, exists, func, literal, or_, select, tuple_, update
from sqlalchemy.ext.asyncio import AsyncSession

from core.db.cr_models import (
    DECISION_NUMBER,
    CrTable,
    DecisionEventTable,
    DecisionTable,
    QuestionTable,
)
from core.db.cr_rows import DecisionEventRow, DecisionRow, NewDecision
from core.db.kb_rows import Holder, ListedDecision
from core.db.models import PersonTable, ProjectTable
from core.db.people_models import DepartmentTable
from core.db.repos.kb import ESCAPE, contains

_HOLDER = (
    CrTable.id.label("cr_id"),
    CrTable.title,
    CrTable.status.label("cr_status"),
    QuestionTable.id.label("question_id"),
    QuestionTable.seq,
    func.coalesce(QuestionTable.asked_at, CrTable.created_at).label("at"),
)
"""A holding question and its CR: a reused question isn't asked, so its CR's time."""


async def _next_id(session: AsyncSession) -> str:
    while True:
        decision_id = f"D-{await session.scalar(DECISION_NUMBER.next_value()):04d}"
        if await session.get(DecisionTable, decision_id) is None:
            return decision_id


async def add_decision(
    session: AsyncSession,
    org_id: uuid.UUID,
    decision: NewDecision,
    *,
    decision_id: str | None = None,
) -> DecisionRow:
    """Insert under the next free ``D-`` number, or ``decision_id`` when seeding."""
    row = DecisionTable(
        id=decision_id or await _next_id(session),
        org_id=org_id,
        **decision.model_dump(),
    )
    session.add(row)
    await session.flush()
    await session.refresh(row)
    return DecisionRow.model_validate(row)


async def get_decisions(
    session: AsyncSession, ids: Sequence[str]
) -> dict[str, DecisionRow]:
    rows = await session.scalars(select(DecisionTable).where(DecisionTable.id.in_(ids)))
    return {row.id: DecisionRow.model_validate(row) for row in rows}


async def by_key(
    session: AsyncSession, org_id: uuid.UUID, key: str
) -> list[DecisionRow]:
    """Every decision on ``key``, newest first, whatever its status."""
    rows = await session.scalars(
        select(DecisionTable)
        .where(DecisionTable.org_id == org_id, DecisionTable.key == key)
        .order_by(DecisionTable.decided_at.desc(), DecisionTable.id.desc())
    )
    return [DecisionRow.model_validate(row) for row in rows]


async def set_status(session: AsyncSession, decision_id: str, status: str) -> None:
    """``disputed`` while two authorities differ; a resolution supersedes it."""
    await session.execute(
        update(DecisionTable)
        .where(DecisionTable.id == decision_id)
        .values(status=status)
    )


async def supersede(session: AsyncSession, old_id: str, new_id: str) -> None:
    await session.execute(
        update(DecisionTable)
        .where(DecisionTable.id == old_id)
        .values(status="superseded", superseded_by=new_id)
    )


async def keys(session: AsyncSession, org_id: uuid.UUID) -> list[str]:
    """The keys of the org's confirmed decisions: LOGIQ proposes keys against them."""
    rows = await session.scalars(
        select(DecisionTable.key)
        .where(DecisionTable.org_id == org_id, DecisionTable.status == "confirmed")
        .distinct()
        .order_by(DecisionTable.key)
    )
    return list(rows)


async def set_decided_at(session: AsyncSession, decision_id: str, at: datetime) -> None:
    """Seeding only: a decision recorded before INCEPTIQ keeps its own date."""
    await session.execute(
        update(DecisionTable)
        .where(DecisionTable.id == decision_id)
        .values(decided_at=at)
    )


async def lock(
    session: AsyncSession, org_id: uuid.UUID, decision_id: str
) -> DecisionRow | None:
    """The org's decision, locked ``FOR UPDATE`` until the caller's transaction ends."""
    row = await session.scalar(
        select(DecisionTable)
        .where(DecisionTable.org_id == org_id, DecisionTable.id == decision_id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    return DecisionRow.model_validate(row) if row else None


async def retire(
    session: AsyncSession,
    *,
    org_id: uuid.UUID,
    decision_id: str,
    actor: uuid.UUID,
    reason: str,
    superseded_by: str | None,
) -> DecisionEventRow:
    """Mark it ``retired`` (with ``superseded_by`` when given) and insert its
    ``decision_event``. The caller locked it and checked it may be retired."""
    values: dict[str, str] = {"status": "retired"}
    if superseded_by is not None:
        values["superseded_by"] = superseded_by
    await session.execute(
        update(DecisionTable).where(DecisionTable.id == decision_id).values(values)
    )
    row = DecisionEventTable(
        org_id=org_id,
        decision_id=decision_id,
        type="retired",
        actor=actor,
        reason=reason,
        data={"superseded_by": superseded_by},
    )
    session.add(row)
    await session.flush()
    await session.refresh(row)
    return DecisionEventRow.model_validate(row)


async def events(
    session: AsyncSession, decision_ids: Sequence[str]
) -> list[DecisionEventRow]:
    """The decisions' events, oldest first."""
    if not decision_ids:
        return []
    rows = await session.scalars(
        select(DecisionEventTable)
        .where(DecisionEventTable.decision_id.in_(decision_ids))
        .order_by(DecisionEventTable.at, DecisionEventTable.id)
    )
    return [DecisionEventRow.model_validate(row) for row in rows]


async def holders(session: AsyncSession, decision_id: str) -> list[Holder]:
    """Every question that holds the decision, with its CR: the one that decided it
    (until a new answer supersedes it there) and those that reuse it."""
    rows = await session.execute(
        select(*_HOLDER)
        .join(CrTable, CrTable.id == QuestionTable.cr_id)
        .where(QuestionTable.decision_id == decision_id)
        .order_by(CrTable.id, QuestionTable.seq)
    )
    return [Holder.model_validate(r) for r in rows]


async def deciding_question(
    session: AsyncSession, decision: DecisionRow
) -> Holder | None:
    """The question of the decision's own CR on its key, when that CR is stored (a
    seeded decision names a CR from before INCEPTIQ)."""
    if decision.cr_id is None:
        return None
    found = await session.execute(
        select(*_HOLDER)
        .join(CrTable, CrTable.id == QuestionTable.cr_id)
        .where(QuestionTable.cr_id == decision.cr_id, QuestionTable.key == decision.key)
        .order_by(QuestionTable.seq)
        .limit(1)
    )
    row = found.first()
    return Holder.model_validate(row) if row else None


type _Listed = Select[  # the outer joins make all but the decision nullable
    DecisionTable, str, str, uuid.UUID, str, int
]


def _listed() -> _Listed:
    """A decision with who decided it, its department, its CR's project and how many
    other CRs reuse it."""
    reuses = (
        select(func.count())
        .where(
            QuestionTable.decision_id == DecisionTable.id,
            QuestionTable.cr_id.is_distinct_from(DecisionTable.cr_id),
        )
        .correlate(DecisionTable)
        .scalar_subquery()
    )
    return (
        select(
            DecisionTable,
            PersonTable.display_name,
            DepartmentTable.name,
            ProjectTable.id,
            ProjectTable.name,
            reuses,
        )
        .outerjoin(PersonTable, PersonTable.id == DecisionTable.decided_by)
        .outerjoin(DepartmentTable, DepartmentTable.id == DecisionTable.department_id)
        .outerjoin(CrTable, CrTable.id == DecisionTable.cr_id)
        .outerjoin(ProjectTable, ProjectTable.id == CrTable.project_id)
    )


def _on_project(project_id: uuid.UUID):
    """Decided or reused on one of the project's CRs."""
    crs = select(CrTable.id).where(CrTable.project_id == project_id)
    held = exists().where(
        QuestionTable.decision_id == DecisionTable.id, QuestionTable.cr_id.in_(crs)
    )
    return or_(DecisionTable.cr_id.in_(crs), held)


async def _run(session: AsyncSession, query: _Listed) -> list[ListedDecision]:
    return [
        ListedDecision(
            decision=DecisionRow.model_validate(d),
            by_name=by,
            department_name=department,
            project_id=pid,
            project_name=pname,
            reuses=reuses,
        )
        for d, by, department, pid, pname, reuses in await session.execute(query)
    ]


async def page(  # noqa: PLR0913 - the page's filters, by name
    session: AsyncSession,
    org_id: uuid.UUID,
    *,
    q: str | None = None,
    statuses: Sequence[str] = (),
    project_id: uuid.UUID | None = None,
    after: tuple[datetime, str] | None = None,
    limit: int = 50,
) -> tuple[list[ListedDecision], int, bool]:
    """The org's decisions by ``(decided_at, id)`` descending, the filtered total, and
    whether more follow. ``q`` matches the key or the value."""
    query = _listed().where(DecisionTable.org_id == org_id)
    if statuses:
        query = query.where(DecisionTable.status.in_(statuses))
    if q is not None:
        pattern = contains(q)
        query = query.where(
            or_(
                DecisionTable.key.ilike(pattern, escape=ESCAPE),
                DecisionTable.value.ilike(pattern, escape=ESCAPE),
            )
        )
    if project_id is not None:
        query = query.where(_on_project(project_id))
    total = await session.scalar(select(func.count()).select_from(query.subquery()))
    if after is not None:
        key = tuple_(DecisionTable.decided_at, DecisionTable.id)
        query = query.where(key < tuple_(literal(after[0]), literal(after[1])))
    order = (DecisionTable.decided_at.desc(), DecisionTable.id.desc())
    rows = await _run(session, query.order_by(*order).limit(limit + 1))
    return rows[:limit], total or 0, len(rows) > limit


async def listed(
    session: AsyncSession,
    org_id: uuid.UUID,
    ids: Sequence[str] = (),
    *,
    key: str | None = None,
) -> list[ListedDecision]:
    """The org's decisions with ``ids``, or on ``key``, newest first, as the list
    shows them."""
    query = _listed().where(DecisionTable.org_id == org_id)
    query = (
        query.where(DecisionTable.key == key)
        if key is not None
        else query.where(DecisionTable.id.in_(ids))
    )
    order = (DecisionTable.decided_at.desc(), DecisionTable.id.desc())
    return await _run(session, query.order_by(*order))


async def count_on_project(
    session: AsyncSession, org_id: uuid.UUID, project_id: uuid.UUID
) -> int:
    """The decisions decided or reused on the project's CRs."""
    found = await session.scalar(
        select(func.count()).where(
            DecisionTable.org_id == org_id, _on_project(project_id)
        )
    )
    return found or 0
