"""QA for migration 0028 on a scratch schema, with real-shaped ``agent_run`` rows (every
agent the ledger writes, open and closed rows, a project's row with no CR): upgrade,
downgrade and upgrade again; the backfill by version as numbers; no ``ended_at``,
``started_at`` or spend ever rewritten."""

import pytest
from sqlalchemy import Connection, create_engine, text
from sqlalchemy.pool import NullPool

from core.db.testing import alembic
from core.db.tests.test_migration_0010 import CR, SETUP
from core.db.tests.test_migrations import schema_url

__all__ = ["schema_url"]
pytestmark = pytest.mark.integration
NONE = {"system": None, "key": None, "url": None}
RUN = (
    "INSERT INTO agent_run (id, org_id, cr_id, project_id, agent, version, model,"
    " started_at, ended_at, outcome, tokens_in, tokens_out, cost_microusd)"
    " SELECT gen_random_uuid(), org_id, CASE WHEN :on_cr THEN id END,"
    " CASE WHEN :on_cr THEN NULL ELSE project_id END, :agent, :version, :model,"
    " CAST(:started AS timestamptz), CAST(:ended AS timestamptz), :outcome, 120, 30,"
    " 4100 FROM cr WHERE id = 'CR-1001'"
)
ROWS = [  # (agent, version, open?, on a CR?, timed after the backfill)
    ("PROTOLAB", "0.6.6", False, True, False),
    ("PROTOLAB", "0.6.10", False, True, False),  # 6.10 < 7, by number
    ("PROTOLAB", "0.7.0", False, True, True),
    ("PROTOLAB", "0.10.0", False, True, True),  # 10 > 7, by number
    ("PROTOLAB", "0.6", False, True, False),  # two parts
    ("PROTOLAB", "1.0.0", False, True, True),
    ("PROTOLAB", "0.6.6-rc1", False, True, True),  # not dotted digits: left timed
    ("PROTOLAB", "dev", False, True, True),
    ("PROTOLAB", "0.6.6", True, True, False),  # an open row: still untimed
    ("LOGIQ", "0.3.0", True, True, True),
    ("LOGIQ.titler", "0.1.0", False, True, True),
    ("LOGIQ.linker", "0.1.0", False, True, True),
    ("LOGIQ.matcher", "0.1.0", False, False, True),
    ("SUGGESTER", "0.4.0", False, False, True),
]
SNAPSHOT = (
    "SELECT id, agent, version, started_at, ended_at, outcome, tokens_in,"
    " tokens_out, cost_microusd FROM agent_run ORDER BY id"
)


def _seed(conn: Connection) -> None:
    conn.execute(text(SETUP))
    conn.execute(text(CR), {"id": "CR-1001", **NONE})
    for n, (agent, version, still_open, on_cr, _) in enumerate(ROWS):
        conn.execute(
            text(RUN),
            {
                "agent": agent,
                "version": version,
                "model": "workhorse",
                "on_cr": on_cr,
                "started": f"2026-11-24 15:{n:02d}:00.123456+05:30",
                "ended": None if still_open else f"2026-11-24 15:{n:02d}:42.654321+00",
                "outcome": None if still_open else "ok",
            },
        )


def test_0028_round_trips_on_real_shaped_rows(schema_url: str) -> None:
    engine = create_engine(schema_url, poolclass=NullPool)
    with engine.begin() as c:
        alembic(c, "0027")
        _seed(c)
        before = c.execute(text(SNAPSHOT)).all()
        alembic(c, "0028")
        assert c.execute(text(SNAPSHOT)).all() == before  # nothing rewritten
        timed = c.execute(
            text("SELECT agent, version, ended_at IS NULL, timed FROM agent_run")
        ).all()
        want = {(a, v, o, t) for a, v, o, _, t in ROWS}
        assert set(map(tuple, timed)) == want
        defaults = c.execute(
            text("SELECT DISTINCT tries, refusals, purpose, run FROM agent_run")
        ).all()
        assert [tuple(r) for r in defaults] == [(1, 0, None, None)]
        alembic(c, "0027", down=True)
        assert c.execute(text(SNAPSHOT)).all() == before
        alembic(c, "0028")
        assert c.execute(text(SNAPSHOT)).all() == before
        again = c.execute(
            text("SELECT agent, version, ended_at IS NULL, timed FROM agent_run")
        ).all()
        assert set(map(tuple, again)) == want
        # a row written after the migration gets the defaults without naming them
        c.execute(
            text(
                "INSERT INTO agent_run (id, org_id, cr_id, agent, version, model)"
                " SELECT gen_random_uuid(), org_id, id, 'PROTOLAB', '0.6.0',"
                " 'workhorse' FROM cr WHERE id = 'CR-1001'"
            )
        )
        new = c.execute(
            text("SELECT timed, tries, refusals FROM agent_run WHERE version = '0.6.0'")
        ).one()
        assert tuple(new) == (True, 1, 0)  # only the backfill marks old rows
        alembic(c, "head")


def test_0028_refuses_nothing_on_an_empty_table(schema_url: str) -> None:
    engine = create_engine(schema_url, poolclass=NullPool)
    with engine.begin() as c:
        alembic(c, "0027")
        alembic(c, "0028")
        alembic(c, "0027", down=True)
        alembic(c, "head")
