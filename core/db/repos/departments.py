"""The org's departments (ADR 0014 §1): one list, names unique in any case. Writes
flush; the caller commits."""

import uuid

from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from core.db.people_models import DepartmentTable
from core.db.people_rows import Department


async def list_departments(
    session: AsyncSession, org_id: uuid.UUID
) -> list[Department]:
    rows = await session.scalars(
        select(DepartmentTable)
        .where(DepartmentTable.org_id == org_id)
        .order_by(func.lower(DepartmentTable.name))
    )
    return [Department.model_validate(row) for row in rows]


async def _named(
    session: AsyncSession, org_id: uuid.UUID, name: str
) -> DepartmentTable | None:
    return await session.scalar(
        select(DepartmentTable).where(
            DepartmentTable.org_id == org_id,
            func.lower(DepartmentTable.name) == name.lower(),
        )
    )


async def create_department(
    session: AsyncSession, org_id: uuid.UUID, name: str
) -> tuple[Department, bool]:
    """The department called ``name`` (any case), and whether this call made it. A
    concurrent create of the same name is the other caller's: it reads back here."""
    made = await session.scalar(
        insert(DepartmentTable)
        .values(id=uuid.uuid7(), org_id=org_id, name=name)
        .on_conflict_do_nothing()
        .returning(DepartmentTable.id)
    )
    row = await _named(session, org_id, name)
    assert row is not None, name  # noqa: S101 - inserted or already there
    return Department.model_validate(row), made is not None
