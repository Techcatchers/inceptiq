"""Migration 0014 (ADR 0012 §4), on a scratch schema: a simulation gains a nullable
``basis`` (null on the rows before it); the downgrade drops it."""

import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.pool import NullPool

from core.db.testing import alembic
from core.db.tests.test_migration_0010 import CR, SETUP
from core.db.tests.test_migration_0011 import NONE, SIMULATION
from core.db.tests.test_migrations import schema_url

__all__ = ["schema_url"]  # the scratch-schema fixture
pytestmark = pytest.mark.integration
COLUMNS = (
    "SELECT column_name FROM information_schema.columns"
    " WHERE table_name = 'simulation' AND table_schema = current_schema()"
)


def test_0014_adds_basis_and_round_trips(schema_url: str) -> None:
    engine = create_engine(schema_url, poolclass=NullPool)
    with engine.begin() as c:
        alembic(c, "0013")
        c.execute(text(SETUP))
        c.execute(text(CR), {"id": "CR-1001", **NONE})
        old = c.execute(text(SIMULATION), {"outcome": "ok", "source": "generated"})
        before = old.scalar_one()
        alembic(c, "0014")
        assert c.execute(text("SELECT basis FROM simulation")).scalar_one() is None
        c.execute(
            text("UPDATE simulation SET basis = 'b1' WHERE id = :id"), {"id": before}
        )
        assert c.execute(text("SELECT basis FROM simulation")).scalar_one() == "b1"
        alembic(c, "0013", down=True)
        assert "basis" not in set(c.execute(text(COLUMNS)).scalars())
        alembic(c, "head")
