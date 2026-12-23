"""Migration 0030, on a scratch schema: ``simulation.interim`` is a nullable JSONB
column, null on the rows before it, holding the provisional view while the evaluator
scores (ADR 0012 §12.15); the downgrade drops it with a view stored and keeps the
rows."""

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
SIMULATION = (
    "INSERT INTO simulation (id, org_id, cr_id, fingerprint)"
    " SELECT 'SIM-0001', org_id, id, :fp FROM cr WHERE id = 'CR-1001'"
)
VIEW: dict[str, object] = {
    "at": "2026-11-25T11:50:02Z",
    "cells": {"systems": [], "cells": []},
}


def test_0030_adds_interim_and_round_trips(schema_url: str) -> None:
    engine = create_engine(schema_url, poolclass=NullPool)
    with engine.begin() as c:
        alembic(c, "0029")
        c.execute(text(SETUP))
        c.execute(text(CR), {"id": "CR-1001", **NONE})
        c.execute(text(SIMULATION), {"fp": "9f" * 32})
        alembic(c, "0030")
        assert c.execute(text("SELECT interim FROM simulation")).scalar_one() is None
        c.execute(
            text("UPDATE simulation SET interim = CAST(:v AS jsonb)"),
            {"v": json.dumps(VIEW)},
        )
        assert c.execute(text("SELECT interim FROM simulation")).scalar_one() == VIEW
        alembic(c, "0029", down=True)
        columns = {col["name"] for col in inspect(c).get_columns("simulation")}
        assert "interim" not in columns
        assert c.execute(text("SELECT count(*) FROM simulation")).scalar_one() == 1
        alembic(c, "head")
