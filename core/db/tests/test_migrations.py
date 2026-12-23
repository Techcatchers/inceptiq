import os
import secrets
from collections.abc import Iterator

import pytest
from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext
from sqlalchemy import create_engine, inspect, text
from sqlalchemy.exc import DataError, IntegrityError
from sqlalchemy.pool import NullPool

from core.db.models import Base
from core.db.testing import alembic, in_schema

pytestmark = pytest.mark.integration
TABLES = (
    {"org", "project", "person", "connection"}
    | {
        "cr",
        "event",
        "card_slot",
        "question",
        "answer",
        "decision",
        "risk_assessment",
        "agent_run",
        "example",
    }
    | {"node", "edge", "code_author"}
    | {"chunk"}
    | {"exploration"}
    | {"suggestion"}
    | {"simulation", "contract"}
    | {"db_file"}
    | {"department", "business_user", "business_user_department", "area_department"}
    | {"decision_event"}
    | {"notice_state"}
)


@pytest.fixture
def schema_url() -> Iterator[str]:
    """An empty schema of its own, so the round trip can't disturb other tests."""
    base = os.environ["DATABASE_URL"]
    schema = f"iq_test_{secrets.token_hex(4)}"
    admin = create_engine(base, poolclass=NullPool)
    with admin.begin() as connection:
        connection.execute(text(f'CREATE SCHEMA "{schema}"'))
    yield in_schema(base, schema)
    with admin.begin() as connection:
        connection.execute(text(f'DROP SCHEMA "{schema}" CASCADE'))


def _tables(url: str) -> set[str]:
    with create_engine(url, poolclass=NullPool).connect() as connection:
        return set(inspect(connection).get_table_names()) - {"alembic_version"}


def test_migrations_round_trip(schema_url: str) -> None:
    engine = create_engine(schema_url, poolclass=NullPool)
    with engine.begin() as connection:
        alembic(connection, "head")
    assert _tables(schema_url) == TABLES
    with engine.begin() as connection:
        alembic(connection, "base", down=True)
    assert _tables(schema_url) == set()
    with engine.begin() as connection:
        alembic(connection, "head")
    assert _tables(schema_url) == TABLES


def test_the_models_match_the_migrations(db_url: str) -> None:
    """Autogenerate finds nothing to add: the ORM and the migrations agree."""
    with create_engine(db_url, poolclass=NullPool).connect() as connection:
        diff = compare_metadata(MigrationContext.configure(connection), Base.metadata)
    assert diff == []


def test_one_org_per_deployment(db_url: str) -> None:
    with create_engine(db_url, poolclass=NullPool).connect() as connection:
        insert = text(
            "INSERT INTO org (id, slug, name) VALUES (gen_random_uuid(), :s, :s)"
        )
        connection.execute(insert, {"s": "kestrel"})
        with pytest.raises(IntegrityError, match="uq_org_singleton"):
            connection.execute(insert, {"s": "other"})
        connection.rollback()


def test_0002_drops_projectless_connections_and_keeps_one_per_project(
    schema_url: str,
) -> None:
    """ADR 0003 §6: a 0001 connection has no project and no token, so it goes."""
    engine = create_engine(schema_url, poolclass=NullPool)
    with engine.begin() as connection:
        alembic(connection, "0001")
        connection.execute(
            text(
                "INSERT INTO org (id, slug, name) VALUES (gen_random_uuid(), 'k', 'K');"
                "INSERT INTO connection (id, org_id, plugin_id, external_id, account,"
                " created_by) SELECT gen_random_uuid(), id, 'crm', '1', 'k', 'ada'"
                " FROM org"
            )
        )
        alembic(connection, "head")
        assert connection.scalar(text("SELECT count(*) FROM connection")) == 0
        project = (
            "INSERT INTO project (id, org_id, slug, name)"
            " SELECT gen_random_uuid(), id, 'comp', 'Comp' FROM org"
        )
        row = (
            "INSERT INTO connection (id, org_id, project_id, plugin_id, plugin_version,"
            " external_id, account, created_by, health) SELECT gen_random_uuid(),"
            " org_id, id, 'crm', '0.1.0', '1', 'k', 'ada', 'needs_reconnect'"
            " FROM project"
        )
        connection.execute(text(project))
        connection.execute(text(row))
        connection.execute(text("DELETE FROM project"))  # cascades to connection
        assert connection.scalar(text("SELECT count(*) FROM connection")) == 0
        connection.execute(text(project))
        connection.execute(text(row))
        with pytest.raises(IntegrityError, match="uq_connection_project_id_plugin_id"):
            connection.execute(text(row))
        connection.rollback()


def test_0004_round_trip_with_data_present(schema_url: str) -> None:
    """Downgrading 0004 drops node, edge, code_author even with rows in them.
    The tables must not remain after the downgrade."""
    engine = create_engine(schema_url, poolclass=NullPool)
    with engine.begin() as c:
        alembic(c, "head")
        c.execute(
            text(
                "INSERT INTO org (id, slug, name) VALUES (gen_random_uuid(), 'k', 'K');"
                "INSERT INTO project (id, org_id, slug, name)"
                " SELECT gen_random_uuid(), id, 'p', 'P' FROM org;"
                "INSERT INTO connection (id, org_id, project_id, plugin_id,"
                " plugin_version, external_id, account, created_by, health)"
                " SELECT gen_random_uuid(), o.id, p.id, 'gh', '1.0.0', 'e', 'a',"
                " 'ada', 'ok'"
                " FROM org o JOIN project p ON p.org_id = o.id;"
                "INSERT INTO node (org_id, project_id, connection_id, system, object,"
                " kind, ref, name, path, start_line, end_line, language, is_test,"
                " source_version, observed_at)"
                " SELECT o.id, p.id, cn.id, 'gh', 'acme/x', 'file', 'acme/x:f.py',"
                " 'f.py', 'f.py', 1, 10, 'python', false, 'abc123', now()"
                " FROM org o JOIN project p ON p.org_id = o.id"
                " JOIN connection cn ON cn.project_id = p.id;"
                "INSERT INTO code_author (org_id, identity_key, display_name)"
                " SELECT id, 'k1', 'Dev' FROM org;"
            )
        )
        assert c.scalar(text("SELECT count(*) FROM node")) == 1
        assert c.scalar(text("SELECT count(*) FROM code_author")) == 1
        alembic(c, "0003", down=True)
    remaining = _tables(schema_url)
    assert "node" not in remaining
    assert "edge" not in remaining
    assert "code_author" not in remaining


def test_0007_chunk_goes_with_its_node_and_round_trips(schema_url: str) -> None:
    """Migration 0007: a 3,072-wide vector is stored, the node's delete takes its
    chunk, and the downgrade drops the table with rows in it, leaving the extension."""
    engine = create_engine(schema_url, poolclass=NullPool)
    vector = "[" + ",".join(["0.5"] * 3072) + "]"
    with engine.begin() as c:
        alembic(c, "head")
        c.execute(
            text(
                "INSERT INTO org (id, slug, name) VALUES (gen_random_uuid(), 'k', 'K');"
                "INSERT INTO project (id, org_id, slug, name)"
                " SELECT gen_random_uuid(), id, 'p', 'P' FROM org;"
                "INSERT INTO connection (id, org_id, project_id, plugin_id,"
                " plugin_version, external_id, account, created_by, health)"
                " SELECT gen_random_uuid(), o.id, p.id, 'pl', '1.0.0', 'e', 'a',"
                " 'ada', 'ok' FROM org o JOIN project p ON p.org_id = o.id;"
                "INSERT INTO node (org_id, project_id, connection_id, system, object,"
                " kind, ref, name, source_version, observed_at)"
                " SELECT o.id, p.id, cn.id, 'pl', 'w/m', 'line_item', 'w/m:li/1',"
                " 'Rate', 'v1', now() FROM org o JOIN project p ON p.org_id = o.id"
                " JOIN connection cn ON cn.project_id = p.id"
            )
        )
        insert = text(
            "INSERT INTO chunk (project_id, node_id, text, text_hash, embedding)"
            " SELECT project_id, id, 'M · Rate', 'h', CAST(:v AS public.vector) FROM node"
        )
        c.execute(insert, {"v": vector})
        nearest = (
            "SELECT embedding OPERATOR(public.<=>) CAST(:v AS public.vector) FROM chunk"
        )
        assert c.scalar(text(nearest), {"v": vector}) == pytest.approx(0.0)
        with pytest.raises(DataError, match="3072"), c.begin_nested():
            c.execute(text("SELECT CAST(:v AS public.vector(3072))"), {"v": "[1,2]"})
    with engine.begin() as c:
        c.execute(text("DELETE FROM node"))
        assert c.scalar(text("SELECT count(*) FROM chunk")) == 0
        c.execute(
            text(
                "INSERT INTO node (org_id, project_id, connection_id, system,"
                " object, kind, ref, name, source_version, observed_at)"
                " SELECT org_id, id, (SELECT id FROM connection), 'pl', 'w/m',"
                " 'line_item', 'w/m:li/1', 'Rate', 'v1', now() FROM project"
            )
        )
        c.execute(insert, {"v": vector})
        alembic(c, "0006", down=True)
        assert "chunk" not in inspect(c).get_table_names()
        extension = "SELECT count(*) FROM pg_extension WHERE extname = 'vector'"
        assert c.scalar(text(extension)) == 1
        alembic(c, "head")
    assert "chunk" in _tables(schema_url)


def test_deleting_an_org_cascades_code_author(db_url: str) -> None:
    """ON DELETE CASCADE: an org's code_author rows are removed with it."""
    engine = create_engine(db_url, poolclass=NullPool)
    with engine.begin() as c:
        c.execute(
            text(
                "INSERT INTO org (id, slug, name)"
                " VALUES (gen_random_uuid(), 'cascade-test', 'Cascade')"
                " RETURNING id"
            )
        )
        org_id = c.scalar(text("SELECT id FROM org WHERE slug = 'cascade-test'"))
        c.execute(
            text(
                "INSERT INTO code_author (org_id, identity_key, display_name)"
                " VALUES (:org, 'k-cascade', 'Cascader')"
            ),
            {"org": org_id},
        )
        assert (
            c.scalar(
                text("SELECT count(*) FROM code_author WHERE org_id = :org"),
                {"org": org_id},
            )
            == 1
        )
        c.execute(text("DELETE FROM org WHERE id = :org"), {"org": org_id})
        assert (
            c.scalar(
                text("SELECT count(*) FROM code_author WHERE org_id = :org"),
                {"org": org_id},
            )
            == 0
        )
        c.rollback()


def test_deleting_a_project_cascades_node(db_url: str) -> None:
    """ON DELETE CASCADE: a project's node rows (and their edges) are removed with it."""
    engine = create_engine(db_url, poolclass=NullPool)
    with engine.begin() as c:
        c.execute(
            text(
                "INSERT INTO org (id, slug, name)"
                " VALUES (gen_random_uuid(), 'cascade-proj', 'CascadeProj')"
                " RETURNING id"
            )
        )
        org_id = c.scalar(text("SELECT id FROM org WHERE slug = 'cascade-proj'"))
        c.execute(
            text(
                "INSERT INTO project (id, org_id, slug, name)"
                " VALUES (gen_random_uuid(), :org, 'cp', 'CP')"
            ),
            {"org": org_id},
        )
        proj_id = c.scalar(
            text("SELECT id FROM project WHERE org_id = :org"), {"org": org_id}
        )
        c.execute(
            text(
                "INSERT INTO connection (id, org_id, project_id, plugin_id,"
                " plugin_version, external_id, account, created_by, health)"
                " VALUES (gen_random_uuid(), :org, :proj, 'gh', '1.0', 'e', 'a', 'ada', 'ok')"
            ),
            {"org": org_id, "proj": proj_id},
        )
        conn_id = c.scalar(
            text("SELECT id FROM connection WHERE project_id = :proj"),
            {"proj": proj_id},
        )
        c.execute(
            text(
                "INSERT INTO node (org_id, project_id, connection_id, system, object,"
                " kind, ref, name, path, start_line, end_line, language, is_test,"
                " source_version, observed_at)"
                " VALUES (:org, :proj, :conn, 'gh', 'a/b', 'file', 'a/b:f.py',"
                " 'f.py', 'f.py', 1, 5, 'python', false, 'sha1', now())"
            ),
            {"org": org_id, "proj": proj_id, "conn": conn_id},
        )
        assert (
            c.scalar(
                text("SELECT count(*) FROM node WHERE project_id = :proj"),
                {"proj": proj_id},
            )
            == 1
        )
        c.execute(text("DELETE FROM project WHERE id = :proj"), {"proj": proj_id})
        assert (
            c.scalar(
                text("SELECT count(*) FROM node WHERE project_id = :proj"),
                {"proj": proj_id},
            )
            == 0
        )
        c.rollback()


def test_0005_widens_the_kinds_and_its_downgrade_drops_planning_rows(
    schema_url: str,
) -> None:
    """ADR 0006 §3: a planning node has no path or lines and may read another; the
    downgrade deletes those rows, keeps the code rows and narrows the kinds again."""
    engine = create_engine(schema_url, poolclass=NullPool)
    node = (
        "INSERT INTO node (org_id, project_id, connection_id, system, object, kind,"
        " ref, name, source_version, observed_at) SELECT o.id, p.id, cn.id, 'toy',"
        " 'w/m', :kind, :ref, 'n', 'v1', now() FROM org o"
        " JOIN project p ON p.org_id = o.id JOIN connection cn ON cn.project_id = p.id"
    )
    with engine.begin() as c:
        alembic(c, "head")
        c.execute(
            text(
                "INSERT INTO org (id, slug, name) VALUES (gen_random_uuid(), 'k', 'K');"
                "INSERT INTO project (id, org_id, slug, name)"
                " SELECT gen_random_uuid(), id, 'p', 'P' FROM org;"
                "INSERT INTO connection (id, org_id, project_id, plugin_id,"
                " plugin_version, external_id, account, created_by, health)"
                " SELECT gen_random_uuid(), o.id, p.id, 'toy', '1.0.0', 'e', 'a',"
                " 'ada', 'ok' FROM org o JOIN project p ON p.org_id = o.id;"
            )
        )
        for kind, ref in (
            ("model", "w/m"),
            ("line_item", "w/m:li/1"),
            ("line_item", "w/m:li/2"),
        ):
            c.execute(text(node), {"kind": kind, "ref": ref})
        c.execute(
            text(
                "INSERT INTO node (org_id, project_id, connection_id, system, object,"
                " kind, ref, name, path, start_line, end_line, language, is_test,"
                " source_version, observed_at) SELECT org_id, project_id,"
                " connection_id, 'gh', 'a/b', 'file', 'a/b:f.py', 'f.py', 'f.py', 1, 2,"
                " 'python', false, 'abc', now() FROM node LIMIT 1;"
                "INSERT INTO edge (project_id, src, dst, kind, source_version)"
                " SELECT a.project_id, a.id, b.id, 'reads', 'v1' FROM node a, node b"
                " WHERE a.ref = 'w/m:li/2' AND b.ref = 'w/m:li/1'"
            )
        )
        with pytest.raises(IntegrityError, match="ck_node_kind"), c.begin_nested():
            c.execute(text(node), {"kind": "deal", "ref": "w/m:deal/1"})
        alembic(c, "0004", down=True)
        assert c.scalar(text("SELECT count(*) FROM node")) == 1  # the file
        assert c.scalar(text("SELECT count(*) FROM edge")) == 0
        with pytest.raises(IntegrityError, match="not-null"), c.begin_nested():
            c.execute(text(node), {"kind": "file", "ref": "w/m:f"})
        with pytest.raises(IntegrityError, match="ck_node_kind"), c.begin_nested():
            c.execute(text("UPDATE node SET kind = 'model' WHERE kind = 'file'"))
        alembic(c, "head")


def test_0005_code_node_with_null_path_is_still_rejected_after_upgrade(
    schema_url: str,
) -> None:
    """ADR 0006 §3: the code-only columns are null *for planning rows* only; after
    0005, ``ck_node_code_columns`` still refuses a file or a symbol without a path."""
    engine = create_engine(schema_url, poolclass=NullPool)
    setup = (
        "INSERT INTO org (id, slug, name) VALUES (gen_random_uuid(), 'kz', 'KZ');"
        "INSERT INTO project (id, org_id, slug, name)"
        " SELECT gen_random_uuid(), id, 'pz', 'PZ' FROM org WHERE slug='kz';"
        "INSERT INTO connection (id, org_id, project_id, plugin_id,"
        " plugin_version, external_id, account, created_by, health)"
        " SELECT gen_random_uuid(), o.id, p.id, 'gh', '1.0.0', 'e', 'a',"
        " 'ada', 'ok' FROM org o JOIN project p ON p.org_id = o.id"
        " WHERE o.slug='kz';"
    )
    null_path_symbol = (
        "INSERT INTO node (org_id, project_id, connection_id, system, object,"
        " kind, ref, name, source_version, observed_at)"
        " SELECT o.id, p.id, cn.id, 'gh', 'a/b', 'symbol', 'a/b:sym/F', 'F',"
        " 'abc', now()"
        " FROM org o JOIN project p ON p.org_id = o.id"
        " JOIN connection cn ON cn.project_id = p.id"
        " WHERE o.slug='kz'"
    )
    with engine.begin() as c:
        alembic(c, "head")
        c.execute(text(setup))
        refused = pytest.raises(IntegrityError, match="ck_node_code_columns")
        with refused, c.begin_nested():
            c.execute(text(null_path_symbol))
        count = c.scalar(
            text("SELECT count(*) FROM node WHERE kind='symbol' AND path IS NULL")
        )
        assert count == 0
