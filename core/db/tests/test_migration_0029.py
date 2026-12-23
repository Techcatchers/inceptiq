"""Migration 0029, on a scratch schema: ``agent_run.refused`` is a nullable JSONB
column (null on the rows before it) that holds each refused reply's problems; the
downgrade drops it with problems stored and keeps the rows."""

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
RUN = (
    "INSERT INTO agent_run (id, org_id, cr_id, agent, version, model)"
    " SELECT gen_random_uuid(), org_id, id, 'LOGIQ.linker', '0.10.2', 'fast'"
    " FROM cr WHERE id = 'CR-1001'"
)
PROBLEMS = ["write the label in business words", "these refs aren't entries of a map"]


def test_0029_adds_refused_and_round_trips(schema_url: str) -> None:
    engine = create_engine(schema_url, poolclass=NullPool)
    with engine.begin() as c:
        alembic(c, "0028")
        c.execute(text(SETUP))
        c.execute(text(CR), {"id": "CR-1001", **NONE})
        c.execute(text(RUN))
        alembic(c, "0029")
        assert c.execute(text("SELECT refused FROM agent_run")).scalar_one() is None
        c.execute(
            text("UPDATE agent_run SET refused = CAST(:p AS jsonb)"),
            {"p": json.dumps(PROBLEMS)},
        )
        assert c.execute(text("SELECT refused FROM agent_run")).scalar_one() == PROBLEMS
        alembic(c, "0028", down=True)
        columns = {col["name"] for col in inspect(c).get_columns("agent_run")}
        assert "refused" not in columns
        assert c.execute(text("SELECT count(*) FROM agent_run")).scalar_one() == 1
        alembic(c, "head")
