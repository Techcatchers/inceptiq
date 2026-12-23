"""Integration-test fixtures (PRD 13 §6). Migrations run once per test session, in a
scratch schema so a local database's data is never touched; each test runs in a
transaction that is rolled back. ``make db-clean`` drops schemas a crash left behind.

``core/conftest.py`` re-exports the fixtures, so tests above ``core.db`` use them
without importing SQLAlchemy.
"""

import os
import secrets
import uuid
from collections.abc import AsyncIterator, Iterator, Mapping, Sequence
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import Connection, create_engine, make_url, select, text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.pool import NullPool

from core.db import cr_models, sim_models  # noqa: F401  # pyright: ignore[reportUnusedImport] - registers the CR and simulation tables
from core.db.cr_models import AgentRunTable
from core.db.cr_rows import AgentRunRow, NewContract
from core.db.engine import dispose_engine, init_engine
from core.db.models import Base
from core.db.people_rows import AreaPick
from core.db.repos import areas, business_users, connections, departments
from core.db.rows import ConnectionRow, NewConnection
from core.db.tools import SCRATCH_PREFIX

ALEMBIC_INI = Path(__file__).resolve().parents[2] / "alembic.ini"

_VISIBLE = text("""
SELECT n.nspname || '.' || c.relname FROM pg_class c
JOIN pg_namespace n ON n.oid = c.relnamespace
WHERE c.relkind IN ('r', 'p') AND c.relname = ANY(:names)
  AND n.nspname <> :schema AND pg_table_is_visible(c.oid)
ORDER BY 1
""")

type Sessions = async_sessionmaker[AsyncSession]
"""Opens sessions that share the test's transaction: a commit releases a savepoint, and
anything uncommitted is gone when the session closes, as in a real request."""


def alembic(connection: Connection, revision: str, *, down: bool = False) -> None:
    """Upgrade (or downgrade) the schema the connection's search path names."""
    config = Config(ALEMBIC_INI)
    config.attributes["connection"] = connection
    (command.downgrade if down else command.upgrade)(config, revision)


def in_schema(url: str, schema: str) -> str:
    """``url`` with its search path set to ``schema`` alone: nothing outside it is
    visible, so a test can't read or migrate a developer's ``public``. Migration
    0007's ``vector`` is reached schema-qualified, as ``public.vector``."""
    options = {"options": f"-csearch_path={schema}"}
    return (
        make_url(url).update_query_dict(options).render_as_string(hide_password=False)
    )


def require_isolated(connection: Connection, schema: str) -> None:
    """Refuse to migrate ``schema`` when its connection can see ``alembic_version``
    or any of our tables in another schema: Alembic would read that one's version
    and migrate, or write, a developer's database.

    Raises:
        RuntimeError: Such a table is visible, named with its schema.
    """
    names = [*Base.metadata.tables, "alembic_version"]
    leaked = connection.scalars(_VISIBLE, {"names": names, "schema": schema}).all()
    if leaked:
        msg = (
            f"the test schema {schema} can see {', '.join(leaked)}: its search path"
            " must name it alone"
        )
        raise RuntimeError(msg)


@pytest.fixture(scope="session")
def db_url() -> Iterator[str]:
    """A migrated scratch schema, for the whole session."""
    base = os.environ["DATABASE_URL"]
    schema = f"{SCRATCH_PREFIX}{secrets.token_hex(4)}"
    admin = create_engine(base, poolclass=NullPool)
    with admin.begin() as connection:
        connection.execute(text(f'CREATE SCHEMA "{schema}"'))
    url = in_schema(base, schema)
    with create_engine(url, poolclass=NullPool).begin() as connection:
        require_isolated(connection, schema)
        alembic(connection, "head")
    yield url
    with admin.begin() as connection:
        connection.execute(text(f'DROP SCHEMA "{schema}" CASCADE'))


@pytest.fixture
async def db(db_url: str) -> AsyncIterator[Sessions]:
    """Sessions bound to one connection whose transaction is rolled back at the end."""
    engine = create_async_engine(db_url, poolclass=NullPool)
    async with engine.connect() as connection:
        transaction = await connection.begin()
        yield async_sessionmaker(
            bind=connection,
            expire_on_commit=False,
            join_transaction_mode="create_savepoint",
        )
        await transaction.rollback()
    await engine.dispose()


@pytest.fixture
async def committed(db_url: str) -> AsyncIterator[Sessions]:
    """Sessions on a pooled engine of their own, whose commits are real: for a test that
    needs two connections at once, such as two processes waiting on one row lock.
    Afterwards every org is deleted, and its rows with it: the insert-only trigger on
    ``event`` is off for that one transaction (the test role owns the table)."""
    engine = create_async_engine(db_url)
    yield async_sessionmaker(engine, expire_on_commit=False)
    async with engine.begin() as connection:
        await connection.execute(text("ALTER TABLE event DISABLE TRIGGER USER"))
        await connection.execute(text("DELETE FROM org"))
        await connection.execute(text("ALTER TABLE event ENABLE TRIGGER USER"))
    await engine.dispose()


@pytest.fixture
async def engine_on(db_url: str) -> AsyncIterator[None]:
    """The process's own engine (``init_engine``) on the scratch schema, for code that
    opens its own sessions (a worker's job); commits are real. Afterwards every org is
    deleted, as in ``committed``."""
    init_engine(db_url)
    yield
    await dispose_engine()
    engine = create_async_engine(db_url, poolclass=NullPool)
    async with engine.begin() as connection:
        await connection.execute(text("ALTER TABLE event DISABLE TRIGGER USER"))
        await connection.execute(text("DELETE FROM org"))
        await connection.execute(text("ALTER TABLE event ENABLE TRIGGER USER"))
    await engine.dispose()


GRAPH_TABLES = frozenset({"node", "edge", "chunk"})


async def graph_rows(session: AsyncSession, table: str, project_id: uuid.UUID) -> int:
    """How many rows of one graph table the project holds, counted on the table
    itself: no join can hide a row a cascade missed."""
    if table not in GRAPH_TABLES:
        msg = f"not a graph table: {table}"
        raise ValueError(msg)
    query = text(f"SELECT count(*) FROM {table} WHERE project_id = :p")  # noqa: S608 - checked above
    return (await session.execute(query, {"p": project_id})).scalar_one()


async def department_named(
    session: AsyncSession, org_id: uuid.UUID, name: str | None
) -> uuid.UUID | None:
    """The org's department called ``name``, made when missing; ``None`` (the
    requester's) for none."""
    if name is None:
        return None
    return (await departments.create_department(session, org_id, name))[0].id


async def departments_named(
    session: AsyncSession, org_id: uuid.UUID, names: Sequence[str]
) -> list[uuid.UUID]:
    return [
        d
        for n in dict.fromkeys(names)
        if (d := await department_named(session, org_id, n))
    ]


async def grant(
    session: AsyncSession,
    org_id: uuid.UUID,
    project_id: uuid.UUID,
    login: str,
    names: Sequence[str],
) -> None:
    """Make ``login`` a business user of the project who signs off for each named
    department (ADR 0014); with none, nothing."""
    if found := await departments_named(session, org_id, names):
        picks = [(department, True) for department in found]
        await business_users.add_business_user(
            session, org_id, project_id, login, picks, added_by="test"
        )


async def connect(
    session: AsyncSession, project_id: uuid.UUID, plugin_id: str = "toy"
) -> ConnectionRow:
    """A connection on the project, as a connect leaves it: ``POST /crs`` is a 409
    without one. Not ``enabled`` (no scope picked), so nothing syncs or reads it."""
    new = NewConnection(
        plugin_version="0.1.0",
        external_id="u-test",
        account="test@toy.example",
        config={},
        scopes=[],
        manage_url=None,
        tenant=None,
    )
    return await connections.upsert_connection(
        session, project_id=project_id, plugin_id=plugin_id, new=new, created_by="test"
    )


DEFAULT_PICKS: Mapping[str, str] = {
    "comp.policy": "Finance",
    "comp.quota": "Finance",
    "finance.credits": "Finance",
    "crm.deal": "Sales Ops",
    "code.author_membership": "Engineering",
}
"""The Matcher's picks a test assumes, area to department name: the areas of the
synthetic CR-1042's question keys (each key's first two segments; no business domain
is built into routing). Any other area, such as ``comp.scope``, has no department, so
its questions are the requester's."""


async def match(
    session: AsyncSession,
    org_id: uuid.UUID,
    project_id: uuid.UUID,
    picks: Mapping[str, str | None] = DEFAULT_PICKS,
) -> None:
    """Cache the Matcher's ``picks`` (area to department name, or ``None``) at the
    project's current departments, so asking routes without a model call. Run it after
    the business users are granted: a later change to them invalidates the picks."""
    valid = areas.names_hash(
        c.name for c in await areas.candidates(session, project_id)
    )
    for area, name in picks.items():
        found = (
            (await departments.create_department(session, org_id, name))[0]
            if name
            else None
        )
        pick = AreaPick(
            area=area,
            names_hash=valid,
            verdict="department" if found else "none",
            department_id=found.id if found else None,
        )
        await areas.put(session, project_id, pick, None)


async def with_signers(
    session: AsyncSession,
    org_id: uuid.UUID,
    new: NewContract,
    names: Sequence[str] = ("Finance",),
    people: Sequence[uuid.UUID] = (),
) -> NewContract:
    """``new`` with the named departments and ``people`` frozen as its signers, as
    ``approval`` freezes them (ADR 0014 §4)."""
    found = await departments_named(session, org_id, names)
    return new.model_copy(
        update={"signer_departments": found, "signer_people": list(people)}
    )


async def agent_runs(session: AsyncSession, agent: str) -> list[AgentRunRow]:
    """Every ``agent_run`` row of ``agent``, a CR's or a project's: for tests, which
    can't import SQLAlchemy outside ``core.db``."""
    rows = await session.scalars(
        select(AgentRunTable).where(AgentRunTable.agent == agent)
    )
    return [AgentRunRow.model_validate(r) for r in rows]
