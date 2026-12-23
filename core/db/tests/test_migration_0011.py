"""Migration 0011 (ADR 0012 §7), on a scratch schema: a simulation's outcome and record
source are checked; a CR has one live contract per fingerprint (a superseded one's may
come back); a contract's status is checked; its simulation can't be deleted from under
it, while the CR's delete takes both; an example may belong to one CR; and the
downgrade drops both tables, the sequence and ``example.cr_id`` with rows present."""

import pytest
from sqlalchemy import create_engine, inspect, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.pool import NullPool

from core.db.testing import alembic
from core.db.tests.test_migration_0010 import CR, SETUP
from core.db.tests.test_migrations import schema_url

__all__ = ["schema_url"]  # the scratch-schema fixture
pytestmark = pytest.mark.integration
SIMULATION = (
    "INSERT INTO simulation (id, org_id, cr_id, fingerprint, outcome, record_source)"
    " SELECT 'SIM-' || nextval('simulation_number_seq'), org_id, id, 'f1', :outcome,"
    " :source FROM cr RETURNING id"
)
CONTRACT = (
    "INSERT INTO contract (cr_id, version, org_id, fingerprint, simulation_id,"
    " code_hash, behaviour, status) SELECT cr_id, :version, org_id, :fingerprint, id,"
    " 'h', '{}', :status FROM simulation LIMIT 1"
)
EXAMPLE = (
    "INSERT INTO example (project_id, id, org_id, kind, title, source, cr_id)"
    " SELECT id, :id, org_id, 'normal', 'A deal', 'judge', :cr FROM project"
)
NONE = dict.fromkeys(("system", "key", "url"))


def test_0011_checks_simulations_and_contracts_and_round_trips(
    schema_url: str,
) -> None:
    engine = create_engine(schema_url, poolclass=NullPool)
    with engine.begin() as c:
        alembic(c, "0010")
        c.execute(text(SETUP))
        c.execute(text(CR), {"id": "CR-1001", **NONE})
        alembic(c, "0011")
        made = c.execute(text(SIMULATION), {"outcome": None, "source": "generated"})
        assert made.scalar() == "SIM-1"  # the repo formats it SIM-0001
        source = "connection:00000000-0000-0000-0000-000000000001"
        c.execute(text(SIMULATION), {"outcome": "ok", "source": source})
        for outcome, source, check in (
            ("done", "generated", "ck_simulation_outcome"),
            ("ok", "seeded", "ck_simulation_record_source"),
        ):
            with pytest.raises(IntegrityError, match=check), c.begin_nested():
                c.execute(text(SIMULATION), {"outcome": outcome, "source": source})
        version = {"fingerprint": "f1", "status": "in_sign_off"}
        c.execute(text(CONTRACT), {"version": 1, **version})
        with (
            pytest.raises(IntegrityError, match="uq_contract_cr_id_fingerprint"),
            c.begin_nested(),
        ):
            c.execute(text(CONTRACT), {"version": 2, **version})
        c.execute(text("UPDATE contract SET status = 'superseded'"))
        c.execute(text(CONTRACT), {"version": 2, **version})  # the fingerprint is back
        with (
            pytest.raises(IntegrityError, match="ck_contract_status"),
            c.begin_nested(),
        ):
            c.execute(
                text(CONTRACT),
                {"version": 3, "fingerprint": "f2", "status": "approved"},
            )
        with (
            pytest.raises(IntegrityError, match="fk_contract_simulation_id_simulation"),
            c.begin_nested(),
        ):
            c.execute(text("DELETE FROM simulation"))  # a contract pins it
        c.execute(text(EXAMPLE), {"id": "EX-CR", "cr": "CR-1001"})
        c.execute(text(EXAMPLE), {"id": "EX-ALL", "cr": None})
        with (
            pytest.raises(IntegrityError, match="fk_example_cr_id_cr"),
            c.begin_nested(),
        ):
            c.execute(text(EXAMPLE), {"id": "EX-X", "cr": "CR-9999"})
        with c.begin_nested() as gone:
            c.execute(text("DELETE FROM cr"))  # takes its contracts, runs, examples
            assert c.scalar(text("SELECT count(*) FROM simulation")) == 0
            assert c.scalar(text("SELECT id FROM example")) == "EX-ALL"
            gone.rollback()
        alembic(c, "0010", down=True)
        assert "cr_id" not in {col["name"] for col in inspect(c).get_columns("example")}
        assert c.scalar(text("SELECT count(*) FROM example")) == 2  # kept, project-wide
        assert not {"simulation", "contract"} & set(inspect(c).get_table_names())
        sequence = "SELECT to_regclass('simulation_number_seq') IS NULL"
        assert c.scalar(text(sequence))  # in this schema
        assert c.scalar(text("SELECT count(*) FROM cr")) == 1  # the CR stays
        alembic(c, "head")
