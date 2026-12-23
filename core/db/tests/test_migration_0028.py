"""Migration 0028, on a scratch schema: ``agent_run`` gains ``purpose``, ``run``,
``tries``, ``refusals`` and ``timed``; PROTOLAB's rows before 0.7.0 are backfilled
``timed = false`` with their ``ended_at`` untouched; the downgrade drops the columns."""

import pytest
from sqlalchemy import create_engine, inspect, text
from sqlalchemy.pool import NullPool

from core.db.testing import alembic
from core.db.tests.test_migration_0010 import CR, SETUP
from core.db.tests.test_migrations import schema_url

__all__ = ["schema_url"]  # the scratch-schema fixture
pytestmark = pytest.mark.integration
NONE = {"system": None, "key": None, "url": None}
ENDED = "2026-11-24 15:08:15+00"
RUN = (
    "INSERT INTO agent_run (id, org_id, cr_id, agent, version, model, ended_at)"
    " SELECT gen_random_uuid(), org_id, id, :agent, :version, 'workhorse',"
    " CAST(:ended AS timestamptz) FROM cr WHERE id = 'CR-1001'"
)
COLUMNS = {"purpose", "run", "tries", "refusals", "timed"}
EXPLORER = (
    "INSERT INTO agent_run (id, org_id, cr_id, agent, version, model, started_at,"
    " ended_at) SELECT CAST(:id AS uuid), org_id, id, 'LOGIQ', '0.10.2', 'workhorse',"
    " CAST(:start AS timestamptz), CAST(:end AS timestamptz) FROM cr WHERE id = 'CR-1001'"
)
EXPLORATION = (
    "INSERT INTO exploration (org_id, cr_id, started_at, ended_at, agent_run_id)"
    " SELECT org_id, id, CAST(:start AS timestamptz), CAST(:end AS timestamptz),"
    " CAST(:run AS uuid) FROM cr WHERE id = 'CR-1001'"
)
EXPLORED = (
    "INSERT INTO event (org_id, cr_id, type, actor, at) SELECT org_id, id, 'explored',"
    " 'agent:LOGIQ@0.10.2', CAST(:at AS timestamptz) FROM cr WHERE id = 'CR-1001'"
)


def test_0028_marks_old_protolab_rows_untimed_and_round_trips(schema_url: str) -> None:
    engine = create_engine(schema_url, poolclass=NullPool)
    rows = [
        ("PROTOLAB", "0.6.6"),
        ("PROTOLAB", "0.7.0"),
        ("PROTOLAB", "0.10.0"),  # by number, not by text
        ("LOGIQ", "0.2.1"),
    ]
    with engine.begin() as c:
        alembic(c, "0027")
        c.execute(text(SETUP))
        c.execute(text(CR), {"id": "CR-1001", **NONE})
        for agent, version in rows:
            c.execute(text(RUN), {"agent": agent, "version": version, "ended": ENDED})
        alembic(c, "0028")
        got = c.execute(
            text(
                "SELECT agent, version, timed, tries, refusals, purpose, run,"
                " ended_at = CAST(:ended AS timestamptz) FROM agent_run"
                " ORDER BY agent, version"
            ),
            {"ended": ENDED},
        ).all()
        assert [tuple(r) for r in got] == [
            ("LOGIQ", "0.2.1", True, 1, 0, None, None, True),
            ("PROTOLAB", "0.10.0", True, 1, 0, None, None, True),
            ("PROTOLAB", "0.6.6", False, 1, 0, None, None, True),
            ("PROTOLAB", "0.7.0", True, 1, 0, None, None, True),
        ]
        alembic(c, "0027", down=True)
        columns = {col["name"] for col in inspect(c).get_columns("agent_run")}
        assert not columns & COLUMNS
        assert c.execute(text("SELECT count(*) FROM agent_run")).scalar_one() == 4
        alembic(c, "head")


def test_0028_marks_explorer_rows_stamped_in_the_finish_untimed(
    schema_url: str,
) -> None:
    """Exploration 17 on 24 Nov (stamped inside its finish, after the ``explored``
    event's transaction began) against exploration 20 (stamped when the call
    returned, before it)."""
    engine = create_engine(schema_url, poolclass=NullPool)
    old, new = (
        "00000000-0000-0000-0000-000000000017",
        "00000000-0000-0000-0000-000000000020",
    )
    cases = [
        (old, "2026-11-24 07:28:18", "2026-11-24 07:28:36.181711+00",
         "2026-11-24 07:28:36.180001+00", "2026-11-24 07:28:36.199293+00"),
        (new, "2026-11-24 21:51:39", "2026-11-24 21:52:38.369507+00",
         "2026-11-24 21:52:38.380997+00", "2026-11-24 21:52:38.41328+00"),
    ]  # fmt: skip
    with engine.begin() as c:
        alembic(c, "0027")
        c.execute(text(SETUP))
        c.execute(text(CR), {"id": "CR-1001", **NONE})
        for run_id, start, end, explored, finished in cases:
            c.execute(text(EXPLORER), {"id": run_id, "start": start, "end": end})
            c.execute(
                text(EXPLORATION), {"start": start, "end": finished, "run": run_id}
            )
            c.execute(text(EXPLORED), {"at": explored})
        alembic(c, "0028")
        got = dict(c.execute(text("SELECT id::text, timed FROM agent_run")).all())
        assert got == {old: False, new: True}
        alembic(c, "head")
