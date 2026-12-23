"""A project's examples (ADR 0004 §2, §8): one engine input each, with the readings it
carries. Seeded from ``synthetic/`` until the CRM and ERP plugins fill them."""

import uuid

from sqlalchemy import delete, or_, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from core.db.cr_models import ExampleTable
from core.db.cr_rows import ExampleRow


async def list_examples(
    session: AsyncSession, project_id: uuid.UUID, cr_id: str | None = None
) -> list[ExampleRow]:
    """The project-wide examples, plus ``cr_id``'s own when given. Normal, then
    boundary, then exception; by ID within each."""
    scoped = ExampleTable.cr_id.is_(None)
    if cr_id is not None:
        scoped = or_(scoped, ExampleTable.cr_id == cr_id)
    rows = await session.scalars(
        select(ExampleTable).where(ExampleTable.project_id == project_id, scoped)
    )
    order = {"normal": 0, "boundary": 1, "exception": 2}
    found = [ExampleRow.model_validate(row) for row in rows]
    return sorted(found, key=lambda e: (order.get(e.kind, 3), e.id))


async def put_example(
    session: AsyncSession, org_id: uuid.UUID, example: ExampleRow
) -> None:
    """Insert or replace one example: seeding twice changes nothing."""
    values = example.model_dump() | {"org_id": org_id}
    statement = insert(ExampleTable).values(values)
    update = {k: statement.excluded[k] for k in values if k not in {"project_id", "id"}}
    await session.execute(
        statement.on_conflict_do_update(
            index_elements=[ExampleTable.project_id, ExampleTable.id], set_=update
        )
    )


async def delete_for_cr(
    session: AsyncSession, project_id: uuid.UUID, cr_id: str, example_id: str
) -> bool:
    """Delete one of ``cr_id``'s kept records (ADR 0012 G6); a seeded, project-wide
    example is never touched. True when a row went."""
    gone = await session.scalar(
        delete(ExampleTable)
        .where(
            ExampleTable.project_id == project_id,
            ExampleTable.cr_id == cr_id,
            ExampleTable.kind == "kept",
            ExampleTable.id == example_id,
        )
        .returning(ExampleTable.id)
    )
    return gone is not None
