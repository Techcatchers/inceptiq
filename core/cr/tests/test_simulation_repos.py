"""PROTOLAB's simulations and PACTIQ's contracts (ADR 0012 §4, §7) against Postgres:
``SIM-`` IDs from the sequence, the newest and the current ok run per fingerprint, and
a contract's versions: one live version per fingerprint (a superseded one's fingerprint
may come back), superseded, signed once."""

import pytest
from pydantic import JsonValue

from core.agents.protolab.schemas import Frame, Matrix
from core.cr.tests.simulation_factory import FINGERPRINT, new_contract, new_simulation
from core.db import ConflictError
from core.db.repos import contracts, simulations
from core.db.testing import Sessions
from core.db.tests.test_cr_repos import new_cr, setup

pytestmark = [pytest.mark.anyio, pytest.mark.integration]
MOVED = "1" * 64


async def test_simulations_per_fingerprint_newest_first(db: Sessions) -> None:
    org_id, project, owner = await setup(db)
    cr_id = await new_cr(db, org_id, project, owner)
    async with db() as session:
        ok = await simulations.create(session, org_id, cr_id, new_simulation())
        failed = await simulations.create(
            session,
            org_id,
            cr_id,
            new_simulation(outcome="error", error_kind="sandbox_down", frame=None),
        )
        other = await simulations.create(session, org_id, cr_id, new_simulation(MOVED))
        await session.commit()
    assert ok.id.startswith("SIM-")
    assert len(ok.id) >= len("SIM-0001")
    assert Frame.model_validate(ok.frame).statement.startswith("Pay 8%")
    assert len(Matrix.model_validate(ok.cells).cells) == 6
    assert ok.started_at.tzinfo is not None
    async with db() as session:
        newest = await simulations.latest(session, cr_id, FINGERPRINT)
        current = await simulations.latest(session, cr_id, FINGERPRINT, ok_only=True)
        moved = await simulations.latest(session, cr_id, MOVED)
        none = await simulations.latest(session, cr_id, "2" * 64, ok_only=True)
        got = await simulations.get(session, ok.id)
    assert newest is not None
    assert newest.id == failed.id  # Simulate shows the failed re-run
    assert current is not None
    assert current.id == ok.id  # Approve pins the ok one
    assert moved == other
    assert none is None
    assert got == ok


async def test_contract_versions_supersede_and_sign_once(db: Sessions) -> None:
    org_id, project, owner = await setup(db)
    cr_id = await new_cr(db, org_id, project, owner)
    async with db() as session:
        sim = await simulations.create(session, org_id, cr_id, new_simulation())
        assert await contracts.current(session, cr_id) is None
        first = await contracts.create_version(
            session, org_id, cr_id, new_contract(sim.id)
        )
        with pytest.raises(ConflictError):  # one version per fingerprint
            await contracts.create_version(session, org_id, cr_id, new_contract(sim.id))
        await session.commit()
    assert (first.version, first.status, first.signed_at) == (1, "in_sign_off", None)
    assert first.signer_departments == []  # approval freezes the signers
    async with db() as session:
        assert await contracts.supersede(session, cr_id) == 1
        assert await contracts.current(session, cr_id) is None
        assert await contracts.at_fingerprint(session, cr_id, FINGERPRINT) is None
        second = await contracts.create_version(  # the fingerprint came back
            session, org_id, cr_id, new_contract(sim.id)
        )
        assert await contracts.mark_signed(session, cr_id, first.version) is None
        signed = await contracts.mark_signed(session, cr_id, second.version)
        again = await contracts.mark_signed(session, cr_id, second.version)
        await session.commit()
    assert second.version == 2
    assert signed is not None
    assert (signed.status, signed.signed_at is not None) == ("signed", True)
    assert again is None  # a second close changes nothing
    async with db() as session:
        current = await contracts.current(session, cr_id)
        live = await contracts.at_fingerprint(session, cr_id, FINGERPRINT)
        versions = await contracts.list_versions(session, cr_id)
        with pytest.raises(ConflictError):  # one live version per fingerprint
            await contracts.create_version(session, org_id, cr_id, new_contract(sim.id))
    assert current is not None
    assert (current.version, current.status) == (2, "signed")
    assert live == current
    assert [(v.version, v.status) for v in versions] == [
        (1, "superseded"),
        (2, "signed"),
    ]
    assert {v.fingerprint for v in versions} == {FINGERPRINT}


async def test_only_a_version_conflict_is_a_conflict(db: Sessions) -> None:
    org_id, project, owner = await setup(db)
    cr_id = await new_cr(db, org_id, project, owner)
    async with db() as session:
        refused = pytest.raises(Exception, match="fk_contract_simulation_id")
        with refused as caught:
            await contracts.create_version(
                session, org_id, cr_id, new_contract("SIM-9999")
            )
    assert not isinstance(caught.value, ConflictError)


async def test_the_two_run_columns_round_trip_and_default_to_null(db: Sessions) -> None:
    org_id, project, owner = await setup(db)
    cr_id = await new_cr(db, org_id, project, owner)
    picks: list[JsonValue] = [
        {"system": "code", "run": 1, "verdict": "clear", "by": "evaluator"}
    ]
    evaluation: dict[str, JsonValue] = {
        "alias": "evaluator",
        "version": "0.4.0",
        "orders": [None, None],
    }
    cases: dict[str, JsonValue] = {
        "accepted": None,
        "duplicate_records": ["R2-03"],
        "problems": [],
    }
    async with db() as session:
        old = await simulations.create(session, org_id, cr_id, new_simulation())
        running = await simulations.create(
            session, org_id, cr_id, new_simulation(MOVED, outcome=None)
        )
        done = await simulations.finish(
            session,
            running.id,
            outcome="ok",
            ended_at=old.started_at,
            picks=picks,
            evaluation=evaluation,
            cases=cases,
        )
        await session.commit()
    assert (old.picks, old.evaluation, old.cases) == (None, None, None)
    assert (done.picks, done.evaluation, done.cases) == (picks, evaluation, cases)
    assert done.canonical is None  # two-run rows leave it null
    async with db() as session:
        assert await simulations.get(session, done.id) == done
