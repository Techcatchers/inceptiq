"""Migration 0020, on a scratch schema: a CR made before it reads no mentioned people,
one made after holds them, and the downgrade drops the column with rows present."""

import uuid

import pytest
from sqlalchemy import create_engine, inspect, text
from sqlalchemy.pool import NullPool

from core.db.testing import alembic
from core.db.tests.test_migration_0010 import CR, SETUP
from core.db.tests.test_migration_0011 import NONE
from core.db.tests.test_migrations import schema_url

__all__ = ["schema_url"]  # the scratch-schema fixture
pytestmark = pytest.mark.integration
PEOPLE = "SELECT auto_route_people FROM cr WHERE id = :id"


def test_0020_adds_the_mentioned_people_and_round_trips(schema_url: str) -> None:
    engine = create_engine(schema_url, poolclass=NullPool)
    kai = uuid.uuid4()
    with engine.begin() as c:
        alembic(c, "0018")
        c.execute(text(SETUP))
        c.execute(text(CR), {"id": "CR-1001", **NONE})
        alembic(c, "0020")
        assert c.scalar(text(PEOPLE), {"id": "CR-1001"}) == []
        c.execute(text(CR), {"id": "CR-1002", **NONE})
        c.execute(
            text("UPDATE cr SET auto_route_people = :p WHERE id = 'CR-1002'"),
            {"p": [kai]},
        )
        assert c.scalar(text(PEOPLE), {"id": "CR-1002"}) == [kai]
        alembic(c, "0018", down=True)
        columns = {col["name"] for col in inspect(c).get_columns("cr")}
        assert "auto_route_people" not in columns
        alembic(c, "head")
