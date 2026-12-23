"""Migration 0024 (ADR 0017 §7), on a scratch schema: ``decision_event`` holds an
admin's retire, its type checked and its decision and actor real; the lossy downgrade
sets ``retired`` back to ``confirmed`` (``superseded`` when an admin superseded it) and
drops the table with rows in it."""

import pytest
from sqlalchemy import create_engine, inspect, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.pool import NullPool

from core.db.testing import alembic
from core.db.tests.test_migration_0010 import SETUP
from core.db.tests.test_migrations import schema_url

__all__ = ["schema_url"]  # the scratch-schema fixture
pytestmark = pytest.mark.integration
DECISION = (
    "INSERT INTO decision (id, org_id, key, value, status)"
    " SELECT :id, id, 'comp.basis', 'net', :status FROM org"
)
EVENT = (
    "INSERT INTO decision_event (org_id, decision_id, type, actor, reason)"
    " SELECT o.id, :decision, :type, p.id, 'policy rewritten' FROM org o"
    " JOIN person p ON p.org_id = o.id"
)


def test_0024_audits_a_retire_and_the_downgrade_makes_it_reusable(
    schema_url: str,
) -> None:
    engine = create_engine(schema_url, poolclass=NullPool)
    with engine.begin() as c:
        alembic(c, "0021")
        c.execute(text(SETUP))
        c.execute(text(DECISION), {"id": "D-0142", "status": "confirmed"})
        c.execute(text(DECISION), {"id": "D-0143", "status": "confirmed"})
        c.execute(text(DECISION), {"id": "D-0184", "status": "confirmed"})
        alembic(c, "0024")
        c.execute(text("UPDATE decision SET status = 'retired' WHERE id = 'D-0142'"))
        superseded = (
            "UPDATE decision SET status = 'retired', superseded_by = 'D-0184'"
            " WHERE id = 'D-0143'"
        )
        c.execute(text(superseded))
        c.execute(text(EVENT), {"decision": "D-0142", "type": "retired"})
        got = c.execute(text("SELECT type, data, at FROM decision_event")).one()
        assert (got[0], got[1]) == ("retired", {})
        assert got[2].tzinfo is not None
        with (
            pytest.raises(IntegrityError, match="ck_decision_event_type"),
            c.begin_nested(),
        ):
            c.execute(text(EVENT), {"decision": "D-0142", "type": "renamed"})
        with (
            pytest.raises(IntegrityError, match="fk_decision_event_decision_id"),
            c.begin_nested(),
        ):
            c.execute(text(EVENT), {"decision": "D-9999", "type": "retired"})
        alembic(c, "0021", down=True)
        assert "decision_event" not in inspect(c).get_table_names()
        rows = c.execute(
            text("SELECT id, status, superseded_by FROM decision ORDER BY id")
        )
        assert [tuple(r) for r in rows] == [
            ("D-0142", "confirmed", None),  # lossy: reusable again
            ("D-0143", "superseded", "D-0184"),  # an admin's supersede stays one
            ("D-0184", "confirmed", None),
        ]
        alembic(c, "head")
