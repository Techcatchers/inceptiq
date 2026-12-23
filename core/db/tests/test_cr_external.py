"""A CR's ticket columns (ADR 0011 §5, §7), against Postgres: one CR per ticket in a
project and system, all three columns or none in every partial shape, ``create_cr``'s
savepoint (a refused row must not poison the caller's session), and the connection
read by its ID alone. ``acme`` stands in for a ticket system.

NEEDS migration ``0010_tickets`` (the tickets branch, ADR 0011): without it the ``cr``
table has no ``external_*`` columns and these fail."""

import uuid

import pytest
from sqlalchemy import func, select, text
from sqlalchemy.exc import DBAPIError

from core.db import ConflictError, Session
from core.db.cr_models import CrTable
from core.db.cr_rows import CrRow
from core.db.repos import connections, crs, profile
from core.db.rows import Person, Project
from core.db.testing import Sessions
from core.db.tests.test_cr_repos import setup
from core.db.tests.test_graph import seed

pytestmark = [pytest.mark.anyio, pytest.mark.integration]
TICKET = ("acme", "REQ-7", "https://acme.example/browse/REQ-7")


async def create(
    session: Session,
    ids: tuple[uuid.UUID, Project, Person],
    external: tuple[str, str, str] | None,
) -> CrRow:
    org_id, project, owner = ids
    return await crs.create_cr(
        session,
        org_id=org_id,
        project_id=project.id,
        owner_id=owner.id,
        title="Pay 8%",
        text="Pay 8%.",
        status="received",
        idempotency_key=None,
        external=external,
    )


async def test_one_cr_per_ticket_in_a_project_all_columns_or_none(
    db: Sessions,
) -> None:
    ids = await setup(db)
    project = ids[1]
    async with db() as session:
        made = await create(session, ids, TICKET)
        await create(session, ids, None)  # typed here: no ticket, no clash
        await session.commit()
    async with db() as session:
        with pytest.raises(ConflictError):
            await create(session, ids, TICKET)
        found = await crs.find_external(session, project.id, "acme", "REQ-7")
        assert found is not None
        assert (found.id, found.external_url) == (made.id, TICKET[2])
        assert await crs.find_external(session, project.id, "other", "REQ-7") is None
        with pytest.raises(DBAPIError, match="external_all_or_none"):
            await session.execute(
                text("UPDATE cr SET external_url = NULL WHERE id = :id"),
                {"id": made.id},
            )


async def test_a_connection_by_its_id_alone(db: Sessions) -> None:
    _, project_id, connection_id = await seed(db)
    async with db() as session:
        found = await connections.connection_by_id(session, connection_id)
        assert found is not None
        assert found.project_id == project_id
        assert await connections.connection_by_id(session, uuid.uuid4()) is None


@pytest.mark.parametrize(
    "sets",
    [
        "external_system = 'acme'",
        "external_key = 'REQ-1'",
        "external_url = 'https://acme.example/x'",
        "external_system = 'acme', external_key = 'REQ-1'",
        "external_key = 'REQ-1', external_url = 'https://acme.example/x'",
        "external_system = 'acme', external_url = 'https://acme.example/x'",
    ],
)
async def test_a_partly_set_ticket_is_refused_by_the_check(
    db: Sessions, sets: str
) -> None:
    ids = await setup(db)
    async with db() as session:
        typed = await create(session, ids, None)
        await session.commit()
    async with db() as session:
        with pytest.raises(DBAPIError, match="external_all_or_none"):
            await session.execute(
                text(f"UPDATE cr SET {sets} WHERE id = :id"),  # noqa: S608 - fixed text
                {"id": typed.id},
            )


async def test_the_unique_index_is_per_project_and_per_system(db: Sessions) -> None:
    org_id, project, owner = await setup(db)
    async with db() as session:
        other = await profile.create_project(session, name="Other")
        await session.commit()
    async with db() as session:
        await create(session, (org_id, project, owner), TICKET)
        # the same key in another project, and in another system, is a different issue
        await create(session, (org_id, other, owner), TICKET)
        await create(session, (org_id, project, owner), ("beta", TICKET[1], TICKET[2]))
        await create(session, (org_id, project, owner), ("acme", "REQ-8", TICKET[2]))
        await session.commit()
        with pytest.raises(ConflictError):
            await create(session, (org_id, project, owner), TICKET)
        # the key is case-sensitive: the plugin owns what a key looks like
        await create(session, (org_id, project, owner), ("acme", "req-7", TICKET[2]))
        await session.commit()


async def test_a_refused_row_leaves_the_session_usable(db: Sessions) -> None:
    """The savepoint fix: the conflict expunges the refused row, so the next query's
    autoflush doesn't try it again, and the caller's earlier work still commits."""
    ids = await setup(db)
    project = ids[1]
    async with db() as session:
        await create(session, ids, TICKET)
        await session.commit()
    async with db() as session:
        before = await create(
            session, ids, ("acme", "REQ-2", TICKET[2])
        )  # unflushed work
        with pytest.raises(ConflictError):
            await create(session, ids, TICKET)
        assert await crs.find_external(session, project.id, "acme", "REQ-7") is not None
        after = await create(session, ids, None)  # a new CR in the same session
        await session.commit()
    async with db() as session:
        count = await session.scalar(select(func.count()).select_from(CrTable))
        assert count == 3
        assert {before.id, after.id} <= {
            c.id for c in await crs.list_crs(session, project.id)
        }
