"""Migration 0021, on a scratch schema: a CR gains nullable ``archived_at`` and
``archived_by`` (null on the CRs before it), set both or neither, ``archived_by`` a
person; the downgrade drops both with an archived CR present."""

import pytest
from sqlalchemy import create_engine, inspect, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.pool import NullPool

from core.db.testing import alembic
from core.db.tests.test_migration_0010 import CR, SETUP
from core.db.tests.test_migrations import schema_url

__all__ = ["schema_url"]  # the scratch-schema fixture
pytestmark = pytest.mark.integration
NONE = {"system": None, "key": None, "url": None}
ARCHIVE = (
    "UPDATE cr SET archived_at = :at, archived_by = (SELECT id FROM person LIMIT 1)"
    " WHERE id = 'CR-1001'"
)


def test_0021_adds_the_archive_flag_and_round_trips(schema_url: str) -> None:
    engine = create_engine(schema_url, poolclass=NullPool)
    with engine.begin() as c:
        alembic(c, "0020")
        c.execute(text(SETUP))
        c.execute(text(CR), {"id": "CR-1001", **NONE})
        alembic(c, "0021")
        got = c.execute(text("SELECT archived_at, archived_by FROM cr")).one()
        assert tuple(got) == (None, None)
        c.execute(text(ARCHIVE), {"at": "2026-11-18T10:00:00+00:00"})
        stamped = c.execute(text("SELECT archived_at, archived_by FROM cr")).one()
        assert stamped[0] is not None
        assert stamped[0].tzinfo is not None
        assert stamped[1] is not None
        with pytest.raises(IntegrityError), c.begin_nested():  # both or neither
            c.execute(text("UPDATE cr SET archived_by = NULL"))
        with pytest.raises(IntegrityError), c.begin_nested():  # a person
            c.execute(
                text(
                    "UPDATE cr SET archived_by = gen_random_uuid(), archived_at = now()"
                )
            )
        alembic(c, "0020", down=True)
        columns = {col["name"] for col in inspect(c).get_columns("cr")}
        assert not {"archived_at", "archived_by"} & columns
        assert c.execute(text("SELECT count(*) FROM cr")).scalar_one() == 1
        alembic(c, "head")
