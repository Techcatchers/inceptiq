"""QA for migrations 0029 and 0030 together, on a scratch schema with real-shaped rows:
an ``ok`` simulation with the factory's frame, records, runs and cells and its
``agent_run`` IDs, a refused call with its problems, and an open row's provisional
view. Upgrade, downgrade past both, upgrade again: every row and its other columns
survive, the new columns come back null, and they take a write again."""

import json
import uuid

import pytest
from sqlalchemy import Connection, create_engine, inspect, text
from sqlalchemy.pool import NullPool

from core.db.testing import alembic
from core.db.tests.test_migration_0010 import CR, SETUP
from core.db.tests.test_migrations import schema_url

__all__ = ["schema_url"]  # the scratch-schema fixture
pytestmark = pytest.mark.integration
NONE = {"system": None, "key": None, "url": None}
RUN = (
    "INSERT INTO agent_run (id, org_id, cr_id, agent, version, model, outcome)"
    " SELECT :id, org_id, 'CR-1001', 'PROTOLAB', '0.7.0', :model, 'ok' FROM cr"
    " WHERE id = 'CR-1001'"
)
SIM = (
    "INSERT INTO simulation (id, org_id, cr_id, fingerprint, outcome, frame, records,"
    " runs, cells, canonical, agent_run_ids)"
    " SELECT :id, org_id, 'CR-1001', :fp, :outcome, CAST(:frame AS jsonb),"
    " CAST(:records AS jsonb), CAST(:runs AS jsonb), CAST(:cells AS jsonb),"
    " :canonical, CAST(:ids AS uuid[]) FROM cr WHERE id = 'CR-1001'"
)
PROBLEMS = ["check 3: the programs failed in the sandbox, so the reply was asked again"]


def _snapshot(c: Connection) -> list[tuple[object, ...]]:
    sims = c.execute(
        text(
            "SELECT id, outcome, frame, records, runs, cells, agent_run_ids"
            " FROM simulation ORDER BY id"
        )
    ).all()
    runs = c.execute(text("SELECT id, model, outcome FROM agent_run ORDER BY id")).all()
    return [tuple(r) for r in [*sims, *runs]]


# What the interim holds, shaped as the simulate job writes it: core.db can't import
# core.cr (the layers), so the JSON is written out here.
FRAME: dict[str, object] = {"statement": "Pay 8% on the net", "params": []}
RECORDS: list[object] = [{"id": "DL-4471", "source": "generated", "values": {}}]
RUNS: list[object] = [{"model": "workhorse", "ok": True, "logic": [], "cells": []}]
CELLS: dict[str, object] = {"systems": [], "cells": []}


def test_0029_and_0030_up_down_up_on_real_shaped_rows(schema_url: str) -> None:
    engine = create_engine(schema_url, poolclass=NullPool)
    ids = [uuid.uuid4() for _ in range(4)]
    view = {
        "frame": FRAME,
        "records": RECORDS,
        "record_source": "generated",
        "runs": RUNS,
        "cells": CELLS,
        "picks": [],
        "cases": None,
        "baselines": [],
    }
    with engine.begin() as c:
        alembic(c, "0028")
        c.execute(text(SETUP))
        c.execute(text(CR), {"id": "CR-1001", **NONE})
        for i, model in zip(
            ids, ["workhorse", "workhorse", "crosscheck", "x"], strict=True
        ):
            c.execute(text(RUN), {"id": i, "model": model})
        for sim_id, outcome in (("SIM-0001", "ok"), ("SIM-0002", None)):
            c.execute(
                text(SIM),
                {
                    "id": sim_id,
                    "fp": "9f" * 32,
                    "outcome": outcome,
                    "frame": json.dumps(FRAME) if outcome else None,
                    "records": json.dumps(RECORDS if outcome else []),
                    "runs": json.dumps(RUNS if outcome else []),
                    "cells": json.dumps(CELLS) if outcome else None,
                    "canonical": 0 if outcome else None,
                    "ids": [str(i) for i in (ids if outcome else ids[:2])],
                },
            )
        before = _snapshot(c)

        alembic(c, "head")
        c.execute(
            text("UPDATE agent_run SET refused = CAST(:p AS jsonb) WHERE id = :id"),
            {"p": json.dumps(PROBLEMS), "id": ids[1]},
        )
        c.execute(
            text("UPDATE simulation SET interim = CAST(:v AS jsonb) WHERE id = :id"),
            {"v": json.dumps(view), "id": "SIM-0002"},
        )
        assert c.execute(
            text("SELECT interim FROM simulation WHERE id = 'SIM-0002'")
        ).scalar_one() == json.loads(json.dumps(view))
        assert _snapshot(c) == before

        alembic(c, "0028", down=True)
        assert "interim" not in {
            col["name"] for col in inspect(c).get_columns("simulation")
        }
        assert "refused" not in {
            col["name"] for col in inspect(c).get_columns("agent_run")
        }
        assert _snapshot(c) == before  # every row and column but the two new ones

        alembic(c, "head")
        assert c.execute(text("SELECT count(*) FROM simulation")).scalar_one() == 2
        nulls = c.execute(
            text(
                "SELECT (SELECT count(*) FROM simulation WHERE interim IS NOT NULL),"
                " (SELECT count(*) FROM agent_run WHERE refused IS NOT NULL)"
            )
        ).one()
        assert tuple(nulls) == (0, 0)  # lossy, as the docstrings say
        c.execute(
            text("UPDATE simulation SET interim = CAST(:v AS jsonb) WHERE id = :id"),
            {"v": json.dumps(view), "id": "SIM-0002"},
        )
        assert _snapshot(c) == before
