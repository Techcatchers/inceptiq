"""Migration 0026, on a scratch schema: ``exploration.link`` is a nullable JSONB column
(null on the rows before it, ADR 0016 §4) that holds the Linker's checked link; the
downgrade drops it with a link stored."""

import json

import pytest
from sqlalchemy import create_engine, inspect, text
from sqlalchemy.pool import NullPool

from core.db.testing import alembic
from core.db.tests.test_migration_0010 import CR, SETUP
from core.db.tests.test_migrations import schema_url

__all__ = ["schema_url"]  # the scratch-schema fixture
pytestmark = pytest.mark.integration
NONE = {"system": None, "key": None, "url": None}
EXPLORATION = "INSERT INTO exploration (org_id, cr_id) SELECT org_id, id FROM cr WHERE id = 'CR-1001'"
LINK = {"input_hash": "h", "commits": {"acme/lyrics": "b" * 40}, "state": "linked"}


def test_0026_adds_the_link_and_round_trips(schema_url: str) -> None:
    engine = create_engine(schema_url, poolclass=NullPool)
    with engine.begin() as c:
        alembic(c, "0025")
        c.execute(text(SETUP))
        c.execute(text(CR), {"id": "CR-1001", **NONE})
        c.execute(text(EXPLORATION))
        alembic(c, "0026")
        assert c.execute(text("SELECT link FROM exploration")).scalar_one() is None
        c.execute(
            text("UPDATE exploration SET link = CAST(:link AS jsonb)"),
            {"link": json.dumps(LINK)},
        )
        assert c.execute(text("SELECT link FROM exploration")).scalar_one() == LINK
        alembic(c, "0025", down=True)
        columns = {col["name"] for col in inspect(c).get_columns("exploration")}
        assert "link" not in columns
        assert c.execute(text("SELECT count(*) FROM exploration")).scalar_one() == 1
        alembic(c, "head")
