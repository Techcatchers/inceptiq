"""Migration 0015 (ADR 0013 §10), on a scratch schema: a database's tables fit the
graph, a connection holds its secrets, its file goes with it, and the downgrade drops
the table rows, the file and the secrets with rows present."""

import pytest
from sqlalchemy import create_engine, inspect, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.pool import NullPool

from core.db.testing import alembic
from core.db.tests.test_migration_0010 import NODE, SETUP
from core.db.tests.test_migrations import schema_url

__all__ = ["schema_url"]  # the scratch-schema fixture
pytestmark = pytest.mark.integration
FILE = (
    "INSERT INTO db_file (connection_id, org_id, name, size, sha256, content,"
    " uploaded_by) SELECT id, org_id, 'erp.db', 4, 'ab', '\\x53514c69', 'ada'"
    " FROM connection"
)


def test_0015_holds_tables_secrets_and_files_and_round_trips(schema_url: str) -> None:
    engine = create_engine(schema_url, poolclass=NullPool)
    with engine.begin() as c:
        alembic(c, "0014")
        c.execute(text(SETUP))
        with pytest.raises(IntegrityError, match="ck_node_kind"), c.begin_nested():
            c.execute(text(NODE), {"kind": "table", "ref": "main.invoice"})
        alembic(c, "0015")
        c.execute(text(NODE), {"kind": "table", "ref": "main.invoice"})
        c.execute(text(NODE), {"kind": "issue", "ref": "REQ-1"})
        c.execute(text("""UPDATE connection SET secrets = '{"password": "pw"}'"""))
        c.execute(text("""UPDATE connection SET details = '{"warnings": []}'"""))
        c.execute(text(FILE))
        assert c.scalar(text("SELECT size FROM db_file")) == 4
        with pytest.raises(IntegrityError, match="pk_db_file"), c.begin_nested():
            c.execute(text(FILE))  # one file per connection
        c.execute(text("DELETE FROM connection"))
        assert c.scalar(text("SELECT count(*) FROM db_file")) == 0  # goes with it
        c.execute(text(SETUP.split(";")[-1]))  # a connection again
        c.execute(text(FILE))
        c.execute(text(NODE), {"kind": "table", "ref": "main.invoice"})
        alembic(c, "0014", down=True)
        kinds = c.scalars(text("SELECT DISTINCT kind FROM node")).all()
        assert "table" not in kinds
        assert "db_file" not in inspect(c).get_table_names()
        columns = {col["name"] for col in inspect(c).get_columns("connection")}
        assert not columns & {"secrets", "details"}
        with pytest.raises(IntegrityError, match="ck_node_kind"), c.begin_nested():
            c.execute(text(NODE), {"kind": "table", "ref": "main.invoice"})
        alembic(c, "head")
