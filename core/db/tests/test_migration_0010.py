"""Migration 0010 (ADR 0011 §7), on a scratch schema: a ticket project's rows fit the
graph, a CR's ticket is all three columns or none and one CR per ticket per project,
and the downgrade drops the ticket rows and the columns with rows present."""

import pytest
from sqlalchemy import create_engine, inspect, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.pool import NullPool

from core.db.testing import alembic
from core.db.tests.test_migrations import schema_url

__all__ = ["schema_url"]  # the scratch-schema fixture
pytestmark = pytest.mark.integration
SETUP = (
    "INSERT INTO org (id, slug, name) VALUES (gen_random_uuid(), 'k', 'K');"
    "INSERT INTO project (id, org_id, slug, name)"
    " SELECT gen_random_uuid(), id, 'p', 'P' FROM org;"
    "INSERT INTO person (id, org_id, login, display_name, app_role)"
    " SELECT gen_random_uuid(), id, 'sofia', 'Sofia', 'editor' FROM org;"
    "INSERT INTO connection (id, org_id, project_id, plugin_id, plugin_version,"
    " external_id, account, created_by, health) SELECT gen_random_uuid(), o.id, p.id,"
    " 'tracker', '0.1.0', 'e', 'a', 'ada', 'ok' FROM org o JOIN project p"
    " ON p.org_id = o.id"
)
NODE = (
    "INSERT INTO node (org_id, project_id, connection_id, system, object, kind, ref,"
    " name, attrs, source_version, observed_at) SELECT org_id, project_id, id,"
    " 'tracker', 'site/REQ', :kind, :ref, :ref, '{}', 'v1', now() FROM connection"
)
CR = (
    "INSERT INTO cr (id, org_id, project_id, title, text, status, owner_id,"
    " external_system, external_key, external_url)"
    " SELECT :id, o.id, p.id, 'T', 'T', 'received', pe.id, :system, :key, :url"
    " FROM org o JOIN project p ON p.org_id = o.id JOIN person pe ON pe.org_id = o.id"
)


def test_0010_holds_tickets_dedupes_crs_and_round_trips(schema_url: str) -> None:
    engine = create_engine(schema_url, poolclass=NullPool)
    ref = {"system": "tracker", "key": "REQ-1", "url": "https://t.example/REQ-1"}
    none = dict.fromkeys(ref)
    with engine.begin() as c:
        alembic(c, "0009")
        c.execute(text(SETUP))
        with pytest.raises(IntegrityError, match="ck_node_kind"), c.begin_nested():
            c.execute(text(NODE), {"kind": "issue", "ref": "REQ-1"})
        alembic(c, "0010")
        c.execute(text(NODE), {"kind": "issue", "ref": "REQ-1"})
        c.execute(text(NODE), {"kind": "component", "ref": "component:REQ/Payouts"})
        c.execute(text(CR), {"id": "CR-1001", **ref})
        c.execute(text(CR), {"id": "CR-1002", **none})
        c.execute(text(CR), {"id": "CR-1003", **none})  # many CRs with no ticket
        clash = pytest.raises(IntegrityError, match="uq_cr_external")
        with clash, c.begin_nested():
            c.execute(text(CR), {"id": "CR-1004", **ref})
        with (
            pytest.raises(IntegrityError, match="ck_cr_external_all_or_none"),
            c.begin_nested(),
        ):
            c.execute(text(CR), {"id": "CR-1005", **ref, "url": None})
        c.execute(text(CR), {"id": "CR-1006", **ref, "system": "other"})
        alembic(c, "0009", down=True)
        assert c.scalar(text("SELECT count(*) FROM node")) == 0
        assert c.scalar(text("SELECT count(*) FROM cr")) == 4  # the CRs stay
        columns = {col["name"] for col in inspect(c).get_columns("cr")}
        assert not columns & {"external_system", "external_key", "external_url"}
        with pytest.raises(IntegrityError, match="ck_node_kind"), c.begin_nested():
            c.execute(text(NODE), {"kind": "issue", "ref": "REQ-1"})
        alembic(c, "head")
