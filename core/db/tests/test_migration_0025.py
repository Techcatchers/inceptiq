"""Migration 0025 (ADR 0015 §7), on a scratch schema: a follow-up CR pins its parent's
contract version (both columns or neither; an unknown version is refused at commit);
the three snapshots default to ``[]``; an org delete holding a follow-up passes, while
a parent deleted alone is refused; the downgrade drops the five columns with a
follow-up present."""

import pytest
from sqlalchemy import Engine, create_engine, inspect, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.pool import NullPool

from core.db.testing import alembic
from core.db.tests.test_migration_0010 import CR, SETUP
from core.db.tests.test_migration_0011 import CONTRACT, NONE, SIMULATION
from core.db.tests.test_migrations import schema_url

__all__ = ["schema_url"]  # the scratch-schema fixture
pytestmark = pytest.mark.integration
FOLLOW = "UPDATE cr SET follows_id = :parent, follows_version = :version WHERE id = :id"
EXPLORATION = (
    "INSERT INTO exploration (org_id, cr_id) SELECT org_id, id FROM cr LIMIT 1"
)
NO_TRIGGER = "ALTER TABLE event DISABLE TRIGGER USER"  # as the test teardown does


def _refused(engine: Engine, *sql: tuple[str, dict[str, object]]) -> None:
    """Each statement in one transaction of its own, refused by the commit."""
    with engine.connect() as c:
        transaction = c.begin()
        for statement, params in sql:
            c.execute(text(statement), params)
        with pytest.raises(IntegrityError):  # the deferred keys are checked here
            transaction.commit()


def test_0025_links_a_follow_up_and_round_trips(schema_url: str) -> None:
    engine = create_engine(schema_url, poolclass=NullPool)
    with engine.begin() as c:
        alembic(c, "0024")
        c.execute(text(SETUP))
        c.execute(text(CR), {"id": "CR-1048", **NONE})
        c.execute(text(SIMULATION), {"outcome": "ok", "source": "generated"})
        c.execute(
            text(CONTRACT), {"version": 1, "fingerprint": "f1", "status": "signed"}
        )
        c.execute(text(EXPLORATION))
        alembic(c, "0025")
        c.execute(text(CR), {"id": "CR-1061", **NONE})
        c.execute(text(FOLLOW), {"parent": "CR-1048", "version": 1, "id": "CR-1061"})
        defaults = c.execute(
            text(
                "SELECT (SELECT baselines FROM exploration), (SELECT baselines FROM"
                " simulation), (SELECT inherits FROM contract)"
            )
        ).one()
        assert tuple(defaults) == ([], [], [])
        with pytest.raises(IntegrityError), c.begin_nested():  # both or neither
            c.execute(text("UPDATE cr SET follows_version = NULL WHERE id = 'CR-1061'"))
    _refused(engine, (FOLLOW, {"parent": "CR-1048", "version": 2, "id": "CR-1061"}))
    _refused(engine, (FOLLOW, {"parent": "CR-0001", "version": 1, "id": "CR-1061"}))
    _refused(  # a parent deleted alone leaves its follow-up behind
        engine, (NO_TRIGGER, {}), ("DELETE FROM cr WHERE id = 'CR-1048'", {})
    )
    with engine.begin() as c:
        alembic(c, "0024", down=True)
        columns = {col["name"] for col in inspect(c).get_columns("cr")}
        assert not {"follows_id", "follows_version"} & columns
        for table, column in (
            ("exploration", "baselines"),
            ("simulation", "baselines"),
            ("contract", "inherits"),
        ):
            assert column not in {col["name"] for col in inspect(c).get_columns(table)}
        assert c.execute(text("SELECT count(*) FROM cr")).scalar_one() == 2
        alembic(c, "head")
        c.execute(text(FOLLOW), {"parent": "CR-1048", "version": 1, "id": "CR-1061"})
    with engine.begin() as c:  # the cascade removes the parent and its follow-up
        c.execute(text(NO_TRIGGER))
        c.execute(text("DELETE FROM org"))
    with engine.connect() as c:
        assert c.execute(text("SELECT count(*) FROM cr")).scalar_one() == 0
