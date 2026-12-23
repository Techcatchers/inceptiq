"""Migration 0017, on a scratch schema: a simulation gains a nullable ``refusals`` (null
on the rows before it) that holds a list of lines; the downgrade drops it."""

import json

import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.pool import NullPool

from core.db.testing import alembic
from core.db.tests.test_migration_0010 import CR, SETUP
from core.db.tests.test_migration_0011 import NONE, SIMULATION
from core.db.tests.test_migration_0014 import COLUMNS
from core.db.tests.test_migrations import schema_url

__all__ = ["schema_url"]  # the scratch-schema fixture
pytestmark = pytest.mark.integration


def test_0017_adds_refusals_and_round_trips(schema_url: str) -> None:
    engine = create_engine(schema_url, poolclass=NullPool)
    with engine.begin() as c:
        alembic(c, "0013")
        c.execute(text(SETUP))
        c.execute(text(CR), {"id": "CR-1001", **NONE})
        old = c.execute(text(SIMULATION), {"outcome": "error", "source": "generated"})
        before = old.scalar_one()
        alembic(c, "0017")
        assert c.execute(text("SELECT refusals FROM simulation")).scalar_one() is None
        lines = ["cite x wasn't sent", "param rate is given twice"]
        c.execute(
            text("UPDATE simulation SET refusals = CAST(:r AS jsonb) WHERE id = :id"),
            {"r": json.dumps(lines), "id": before},
        )
        assert c.execute(text("SELECT refusals FROM simulation")).scalar_one() == lines
        alembic(c, "0016", down=True)
        assert "refusals" not in set(c.execute(text(COLUMNS)).scalars())
        alembic(c, "head")
