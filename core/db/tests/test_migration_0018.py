"""Migration 0018, on a scratch schema: a simulation gains nullable ``cases``,
``evaluation`` and ``picks`` (null on the rows before it) that hold JSON; the downgrade
drops all three."""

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
NEW = ("cases", "evaluation", "picks")
PICKS = [{"system": "erp", "run": 1, "verdict": "clear", "by": "evaluator"}]


def test_0018_adds_the_evaluation_columns_and_round_trips(schema_url: str) -> None:
    engine = create_engine(schema_url, poolclass=NullPool)
    with engine.begin() as c:
        alembic(c, "0013")
        c.execute(text(SETUP))
        c.execute(text(CR), {"id": "CR-1001", **NONE})
        old = c.execute(text(SIMULATION), {"outcome": "ok", "source": "generated"})
        before = old.scalar_one()
        alembic(c, "0018")
        got = c.execute(text("SELECT cases, evaluation, picks FROM simulation")).one()
        assert tuple(got) == (None, None, None)
        c.execute(
            text(
                "UPDATE simulation SET picks = CAST(:p AS jsonb),"
                " evaluation = CAST(:e AS jsonb), cases = CAST(:c AS jsonb)"
                " WHERE id = :id"
            ),
            {
                "p": json.dumps(PICKS),
                "e": json.dumps({"alias": "evaluator", "orders": None}),
                "c": json.dumps({"accepted": None, "duplicates": []}),
                "id": before,
            },
        )
        assert c.execute(text("SELECT picks FROM simulation")).scalar_one() == PICKS
        alembic(c, "0017", down=True)
        assert not set(NEW) & set(c.execute(text(COLUMNS)).scalars())
        alembic(c, "head")
