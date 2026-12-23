"""Migration 0012 (ADR 0012, Consequences), on a scratch schema: a simulation may end
``no_logic``; the downgrade turns those rows into ``error`` with ``error_kind =
'no_logic'`` and restores the narrower check."""

import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.pool import NullPool

from core.db.testing import alembic
from core.db.tests.test_migration_0010 import CR, SETUP
from core.db.tests.test_migration_0011 import NONE, SIMULATION
from core.db.tests.test_migrations import schema_url

__all__ = ["schema_url"]  # the scratch-schema fixture
pytestmark = pytest.mark.integration


def test_0012_allows_no_logic_and_round_trips(schema_url: str) -> None:
    engine = create_engine(schema_url, poolclass=NullPool)
    with engine.begin() as c:
        alembic(c, "0011")
        c.execute(text(SETUP))
        c.execute(text(CR), {"id": "CR-1001", **NONE})
        with (
            pytest.raises(IntegrityError, match="ck_simulation_outcome"),
            c.begin_nested(),
        ):
            c.execute(text(SIMULATION), {"outcome": "no_logic", "source": "generated"})
        alembic(c, "0012")
        c.execute(text(SIMULATION), {"outcome": "no_logic", "source": "generated"})
        with (
            pytest.raises(IntegrityError, match="ck_simulation_outcome"),
            c.begin_nested(),
        ):
            c.execute(text(SIMULATION), {"outcome": "done", "source": "generated"})
        alembic(c, "0011", down=True)
        row = c.execute(text("SELECT outcome, error_kind FROM simulation")).one()
        assert tuple(row) == ("error", "no_logic")
        with (
            pytest.raises(IntegrityError, match="ck_simulation_outcome"),
            c.begin_nested(),
        ):
            c.execute(text(SIMULATION), {"outcome": "no_logic", "source": "generated"})
        alembic(c, "head")
