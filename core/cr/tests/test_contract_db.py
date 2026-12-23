"""PACTIQ's contract against Postgres (ADR 0012 §4, §8): ``check`` and ``build`` refuse
another CR's or fingerprint's simulation, a guess still asked, a simulation with no
canonical run and one that didn't hold, writing nothing; ``build`` refuses while a
version is live at another fingerprint, and stores a version once per fingerprint with
a ``contract_built`` event and a provisional risk whose systems touched are the
contract's; ``finalize`` signs it, writes the final risk and freezes conformance,
once."""

import pytest

from core.cr import contract
from core.cr.contract_schemas import StoredConformance, TouchedSystem
from core.cr.tests.simulation_factory import (
    FINGERPRINT,
    matrix,
    new_simulation,
    runs,
)
from core.db.repos import contracts, crs, simulations
from core.db.testing import Sessions
from core.db.tests.test_cr_repos import new_cr, setup

pytestmark = [pytest.mark.anyio, pytest.mark.integration]
MOVED = "1" * 64


async def test_check_and_build_refuse_writing_nothing(db: Sessions) -> None:
    org_id, project, owner = await setup(db)
    cr_id = await new_cr(db, org_id, project, owner)
    async with db() as session:
        cr = await crs.update_cr(session, cr_id, fingerprint=FINGERPRINT)
        asked = await simulations.create(session, org_id, cr_id, new_simulation())
        running = await simulations.create(
            session,
            org_id,
            cr_id,
            new_simulation(outcome=None, canonical=None, guessed=[]),
        )
        assert await contract.check(session, cr, asked) == [
            "PROTOLAB asked D5: it needs an answer first"
        ]
        assert await contract.check(session, cr, running) == [
            f"{running.id} hasn't finished"  # ADR 0012 §12.15 f: never an open row
        ]
        with pytest.raises(contract.ContractError):
            await contract.build(session, cr, running)
        with pytest.raises(contract.ContractError, match="asked D5"):
            await contract.build(session, cr, asked)
        other = await simulations.create(
            session, org_id, cr_id, new_simulation(MOVED, guessed=[])
        )
        assert await contract.check(session, cr, other) == [
            f"{other.id} isn't {cr_id}'s simulation at its fingerprint"
        ]
        with pytest.raises(contract.ContractError, match="isn't"):
            await contract.build(session, cr, other)
        assert await contracts.current(session, cr_id) is None
        assert await crs.list_events(session, cr_id) == []


async def test_check_and_build_refuse_a_simulation_that_did_not_hold(
    db: Sessions,
) -> None:
    """CR-1061's SIM-0027: two of three runs failed, so nothing is built from it."""
    org_id, project, owner = await setup(db)
    cr_id = await new_cr(db, org_id, project, owner)
    failed = [
        r.model_copy(update={"ok": False}).model_dump(mode="json") for r in runs()[:2]
    ]
    m = matrix()  # no cell has two votes: only one run ran
    alone = [
        c.model_copy(update={"agreement": "disagree", "votes": 1}) for c in m.cells
    ]
    async with db() as session:
        cr = await crs.update_cr(session, cr_id, fingerprint=FINGERPRINT)
        sim = await simulations.create(
            session,
            org_id,
            cr_id,
            new_simulation(
                guessed=[],
                runs=[*failed, runs()[2].model_dump(mode="json")],
                cells=m.model_copy(update={"cells": alone}).model_dump(mode="json"),
            ),
        )
        refused = f"{sim.id} didn't hold: 1 of 3 runs passed"
        assert await contract.check(session, cr, sim) == [refused]
        with pytest.raises(contract.ContractError, match="didn't hold"):
            await contract.build(session, cr, sim)
        assert await contracts.current(session, cr_id) is None
        assert await crs.list_events(session, cr_id) == []


async def test_build_once_then_finalize_once(db: Sessions) -> None:
    org_id, project, owner = await setup(db)
    cr_id = await new_cr(db, org_id, project, owner)
    async with db() as session:
        cr = await crs.update_cr(session, cr_id, fingerprint=FINGERPRINT)
        ok = await simulations.create(
            session, org_id, cr_id, new_simulation(guessed=[])
        )
        assert await contract.check(session, cr, ok) == []
        built = await contract.build(session, cr, ok)
        again = await contract.build(session, cr, ok)
        await session.commit()
    assert again == built  # idempotent per fingerprint
    assert (built.version, built.status, built.simulation_id) == (
        1,
        "in_sign_off",
        ok.id,
    )
    touched = [TouchedSystem.model_validate(s) for s in built.systems]
    async with db() as session:
        events = await crs.list_events(session, cr_id)
        risk = await crs.latest_risk(session, cr_id)
    assert [e.type for e in events if e.type.startswith("contract")] == [
        "contract_built"
    ]
    assert events[0].data == {
        "version": 1,
        "fingerprint": FINGERPRINT,
        "simulation_id": ok.id,
    }
    assert risk is not None
    assert risk.phase == "provisional"
    assert len(touched) == 2
    assert "systems" not in risk.unmeasured  # measured: the contract's two systems
    async with db() as session:
        cr = await crs.get_cr(session, cr_id)
        assert cr is not None
        signed = await contract.finalize(session, cr, built)
        twice = await contract.finalize(session, cr, built)
        await session.commit()
    assert signed is not None
    assert twice is None
    assert (signed.status, signed.conformance_at is not None) == ("signed", True)
    frozen = StoredConformance.model_validate(signed.conformance)
    assert {c.status for c in frozen.cells} == {"fail", "not_run"}
    async with db() as session:
        final = await crs.latest_risk(session, cr_id)
        kinds = [e.type for e in await crs.list_events(session, cr_id)]
    assert final is not None
    assert final.phase == "final"
    assert kinds[0] == "contract_built"
    assert kinds[-1] == "conformance_run"
    async with db() as session:
        moved = await crs.update_cr(session, cr_id, fingerprint=MOVED)
        sim = await simulations.create(
            session, org_id, cr_id, new_simulation(MOVED, guessed=[])
        )
        with pytest.raises(contract.ContractError, match="live at another"):
            await contract.build(session, moved, sim)
