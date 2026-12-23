"""Migration 0031, on a scratch schema: ``project.created_by`` is backfilled from the
first connection's login matched to a person (any case), else the first CR's
requester, else null; the downgrade drops it and keeps the projects."""

import pytest
from sqlalchemy import create_engine, inspect, text
from sqlalchemy.pool import NullPool

from core.db.testing import alembic
from core.db.tests.test_migration_0010 import CR, SETUP
from core.db.tests.test_migrations import schema_url

__all__ = ["schema_url"]  # the scratch-schema fixture
pytestmark = pytest.mark.integration
MORE = (
    "INSERT INTO project (id, org_id, slug, name)"
    " SELECT gen_random_uuid(), id, 'q', 'Q' FROM org;"
    "INSERT INTO project (id, org_id, slug, name)"
    " SELECT gen_random_uuid(), id, 'r', 'R' FROM org;"
    "INSERT INTO connection (id, org_id, project_id, plugin_id, plugin_version,"
    " external_id, account, created_by, health) SELECT gen_random_uuid(), o.id, p.id,"
    " 'tracker', '0.1.0', 'e', 'a', 'SOFIA', 'ok' FROM org o JOIN project p"
    " ON p.org_id = o.id WHERE p.slug = 'q'"
)
OWNERS = (
    "SELECT p.slug, pe.login FROM project p LEFT JOIN person pe ON pe.id = p.created_by"
    " ORDER BY p.slug"
)


def test_0031_backfills_each_owner_and_round_trips(schema_url: str) -> None:
    engine = create_engine(schema_url, poolclass=NullPool)
    with engine.begin() as c:
        alembic(c, "0030")
        c.execute(text(SETUP))  # project p: a connection by 'ada', who isn't a person
        c.execute(text(MORE))
        c.execute(
            text(CR + " WHERE p.slug = 'p'"),
            {"id": "CR-1001", "system": None, "key": None, "url": None},
        )
        alembic(c, "0031")
        assert c.execute(text(OWNERS)).all() == [
            ("p", "sofia"),  # the connection's login matched no one: the CR's requester
            ("q", "sofia"),  # the connection's login, matched in any case
            ("r", None),  # nothing to go on: not recorded
        ]
        alembic(c, "0030", down=True)
        columns = {col["name"] for col in inspect(c).get_columns("project")}
        assert "created_by" not in columns
        assert c.execute(text("SELECT count(*) FROM project")).scalar_one() == 3
        alembic(c, "head")
