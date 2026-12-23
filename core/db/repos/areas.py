"""LOGIQ's Matcher's cache (ADR 0014 §2): one pick per ``(project, area)``, and the
project's candidate departments it was picked from. Writes flush; the caller commits."""

import hashlib
import uuid
from collections.abc import Collection, Iterable

from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from core.db.people_models import (
    AreaDepartmentTable,
    BusinessUserDepartmentTable,
    BusinessUserTable,
    DepartmentTable,
)
from core.db.people_rows import AreaPick, Department


def names_hash(names: Iterable[str]) -> str:
    """sha256 of the sorted, lowercased candidate names: a pick is valid while it
    matches."""
    joined = "\n".join(sorted(n.casefold() for n in names))
    return hashlib.sha256(joined.encode()).hexdigest()


async def candidates(session: AsyncSession, project_id: uuid.UUID) -> list[Department]:
    """The project's departments: each held by at least one of its business users."""
    rows = await session.scalars(
        select(DepartmentTable)
        .where(
            DepartmentTable.id.in_(
                select(BusinessUserDepartmentTable.department_id)
                .join(BusinessUserTable)
                .where(BusinessUserTable.project_id == project_id)
            )
        )
        .order_by(func.lower(DepartmentTable.name))
    )
    return [Department.model_validate(row) for row in rows]


async def cached(
    session: AsyncSession, project_id: uuid.UUID, areas: Collection[str]
) -> dict[str, AreaPick]:
    rows = await session.scalars(
        select(AreaDepartmentTable).where(
            AreaDepartmentTable.project_id == project_id,
            AreaDepartmentTable.area.in_(list(areas)),
        )
    )
    return {row.area: AreaPick.model_validate(row) for row in rows}


async def put(
    session: AsyncSession,
    project_id: uuid.UUID,
    pick: AreaPick,
    agent_run_id: uuid.UUID | None,
) -> None:
    """Store a pick, replacing the area's last one (two jobs may race: the later wins,
    and both picked from the same names)."""
    values = pick.model_dump() | {"agent_run_id": agent_run_id}
    await session.execute(
        insert(AreaDepartmentTable)
        .values(project_id=project_id, decided_at=func.now(), **values)
        .on_conflict_do_update(
            index_elements=[AreaDepartmentTable.project_id, AreaDepartmentTable.area],
            set_=values | {"decided_at": func.now()},
        )
    )
