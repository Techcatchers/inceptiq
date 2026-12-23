"""Migration 0009 (ADR 0010 §4), on a scratch schema: existing CRs read no
departments, and the downgrade leaves only statuses the old code reads."""

import pytest
from sqlalchemy import create_engine, inspect, text
from sqlalchemy.pool import NullPool

from core.db.testing import alembic
from core.db.tests.test_migrations import schema_url

__all__ = ["schema_url"]  # the scratch-schema fixture
pytestmark = pytest.mark.integration


def test_0009_existing_crs_read_no_departments_and_round_trip(schema_url: str) -> None:
    """Migration 0009: a CR made before it reads an empty ``auto_route_roles``; the
    downgrade drops the column with rows present, and returns ``proposed`` and
    ``stated`` questions to ``asked`` and a ``stated`` decision to ``superseded``."""
    engine = create_engine(schema_url, poolclass=NullPool)
    with engine.begin() as c:
        alembic(c, "0008")
        c.execute(
            text(
                "INSERT INTO org (id, slug, name) VALUES (gen_random_uuid(), 'k', 'K');"
                "INSERT INTO project (id, org_id, slug, name)"
                " SELECT gen_random_uuid(), id, 'p', 'P' FROM org;"
                "INSERT INTO person (id, org_id, login, display_name, app_role)"
                " SELECT gen_random_uuid(), id, 'sofia', 'Sofia', 'editor' FROM org;"
                "INSERT INTO cr (id, org_id, project_id, title, text, status, owner_id)"
                " SELECT 'CR-1044', o.id, p.id, 'T', 'T', 'awaiting_answers', pe.id"
                " FROM org o JOIN project p ON p.org_id = o.id"
                " JOIN person pe ON pe.org_id = o.id"
            )
        )
        alembic(c, "0009")
        roles = c.scalar(text("SELECT auto_route_roles FROM cr WHERE id = 'CR-1044'"))
        assert roles == []
        c.execute(
            text(
                "INSERT INTO decision (id, org_id, key, value, authority_role, status)"
                " SELECT 'D-0901', id, 'comp.policy.by', 'close', 'comp-owner',"
                " 'stated' FROM org;"
                "INSERT INTO decision (id, org_id, key, value, authority_role)"
                " SELECT 'D-0902', id, 'crm.deal.x', 'y', 'sales-ops-lead' FROM org;"
                "INSERT INTO question (id, org_id, cr_id, seq, key, text, detector, why,"
                " blocking, authority_role, routing_reason, status, decision_id)"
                " SELECT 'Q-1044-0' || n, org_id, id, n, 'k' || n, 'Q?', 'vague', 'w',"
                " true, 'comp-owner', 'r', s, d"
                " FROM cr, (VALUES (1, 'proposed', NULL), (2, 'stated', 'D-0901'),"
                " (3, 'confirmed', 'D-0902')) AS v(n, s, d)"
            )
        )
        alembic(c, "0008", down=True)
        columns = {col["name"] for col in inspect(c).get_columns("cr")}
        questions = c.execute(text("SELECT id, status FROM question ORDER BY id"))
        decisions = c.execute(text("SELECT id, status FROM decision ORDER BY id"))
        assert [tuple(r) for r in questions] == [
            ("Q-1044-01", "asked"),
            ("Q-1044-02", "asked"),
            ("Q-1044-03", "confirmed"),
        ]
        assert [tuple(r) for r in decisions] == [
            ("D-0901", "superseded"),  # never promoted to confirmed
            ("D-0902", "confirmed"),
        ]
    assert "auto_route_roles" not in columns
