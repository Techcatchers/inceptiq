"""``chunk`` table (ADR 0006 §6): pgvector shape checks on the migrated schema."""

import os
import secrets
from collections.abc import Iterator

import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.exc import DataError
from sqlalchemy.pool import NullPool

from core.db.testing import alembic, in_schema

pytestmark = pytest.mark.integration


@pytest.fixture(scope="module")
def chunk_db_url() -> Iterator[str]:
    """A migrated scratch schema that the NaN test runs against."""
    base = os.environ["DATABASE_URL"]
    schema = f"iq_test_chunk_{secrets.token_hex(4)}"
    admin = create_engine(base, poolclass=NullPool)
    with admin.begin() as c:
        c.execute(text(f'CREATE SCHEMA "{schema}"'))
    url = in_schema(base, schema)
    with create_engine(url, poolclass=NullPool).begin() as c:
        alembic(c, "head")
        c.execute(
            text(
                "INSERT INTO org (id, slug, name)"
                " VALUES (gen_random_uuid(), 'ctest', 'C');"
                "INSERT INTO project (id, org_id, slug, name)"
                " SELECT gen_random_uuid(), id, 'cp', 'CP' FROM org;"
                "INSERT INTO connection (id, org_id, project_id, plugin_id,"
                " plugin_version, external_id, account, created_by, health)"
                " SELECT gen_random_uuid(), o.id, p.id, 'pl', '1.0.0', 'e', 'a',"
                " 'ada', 'ok' FROM org o JOIN project p ON p.org_id = o.id;"
                "INSERT INTO node (org_id, project_id, connection_id, system, object,"
                " kind, ref, name, source_version, observed_at)"
                " SELECT o.id, p.id, cn.id, 'pl', 'w/m', 'line_item', 'w/m:li/1',"
                " 'Rate', 'v1', now() FROM org o JOIN project p ON p.org_id = o.id"
                " JOIN connection cn ON cn.project_id = p.id;"
            )
        )
    yield url
    with admin.begin() as c:
        c.execute(text(f'DROP SCHEMA "{schema}" CASCADE'))


def test_nan_vector_is_refused_by_the_database(chunk_db_url: str) -> None:
    """ADR 0006 §6 QA: pgvector rejects NaN in a vector column; a valid vector of
    the same width stores fine, confirming the rejection is specific to NaN."""
    engine = create_engine(chunk_db_url, poolclass=NullPool)
    nan_vec = "[" + ",".join(["NaN"] * 3072) + "]"
    valid_vec = "[" + ",".join(["0.5"] * 3072) + "]"
    insert = text(
        "INSERT INTO chunk (project_id, node_id, text, text_hash, embedding)"
        " SELECT p.id, n.id, 'M · Rate', 'vh', CAST(:v AS public.vector)"
        " FROM project p JOIN node n ON n.project_id = p.id"
    )
    with engine.begin() as c:
        c.execute(insert, {"v": valid_vec})
        c.execute(text("DELETE FROM chunk"))
        with pytest.raises(DataError), c.begin_nested():
            c.execute(text("SELECT CAST(:v AS public.vector(3072))"), {"v": nan_vec})
