"""Migration 0027 (ADR 0015 §13), on a scratch schema: ``notice_state`` holds one row
per person per notice (its primary key), goes with its person and its event (the
cascades), and the downgrade drops it with rows present."""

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
LENA = (
    "INSERT INTO person (id, org_id, login, display_name, app_role)"
    " SELECT gen_random_uuid(), id, 'lena', 'Lena', 'viewer' FROM org"
)
EVENT = (
    "INSERT INTO event (org_id, cr_id, type, actor) SELECT org_id, id, 'followed_up',"
    " 'person:x' FROM cr WHERE id = 'CR-1001' RETURNING id"
)
STATE = (
    "INSERT INTO notice_state (person_id, event_id, org_id, seen_at)"
    " SELECT id, :event, org_id, now() FROM person WHERE login = :login"
)
COUNT = "SELECT count(*) FROM notice_state"


def test_0027_holds_notice_state_cascades_and_round_trips(schema_url: str) -> None:
    engine = create_engine(schema_url, poolclass=NullPool)
    with engine.begin() as c:
        alembic(c, "0026")
        c.execute(text(SETUP))
        c.execute(text(CR), {"id": "CR-1001", **NONE})
        c.execute(text(LENA))  # after the CR: its insert takes every person as owner
        first = c.execute(text(EVENT)).scalar_one()
        second = c.execute(text(EVENT)).scalar_one()
        alembic(c, "0027")
        for event in (first, second):
            for login in ("sofia", "lena"):
                c.execute(text(STATE), {"event": event, "login": login})
        assert c.execute(text(COUNT)).scalar_one() == 4
        with pytest.raises(IntegrityError, match="pk_notice_state"), c.begin_nested():
            c.execute(text(STATE), {"event": first, "login": "sofia"})
        c.execute(text("DELETE FROM person WHERE login = 'lena'"))
        assert c.execute(text(COUNT)).scalar_one() == 2  # Lena's went with her
        c.execute(text("ALTER TABLE event DISABLE TRIGGER event_insert_only"))
        c.execute(text("DELETE FROM event WHERE id = :id"), {"id": first})
        c.execute(text("ALTER TABLE event ENABLE TRIGGER event_insert_only"))
        rows = c.execute(text("SELECT event_id FROM notice_state")).scalars().all()
        assert rows == [second]  # the notice's state went with its event
        alembic(c, "0026", down=True)
        assert "notice_state" not in inspect(c).get_table_names()
        alembic(c, "head")
