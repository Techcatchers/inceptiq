"""Act 6 end to end (ADR 0012 §6) on the scratch Postgres, the test Redis and the real
sandbox container, with the model scripted per alias: PROTOLAB simulates the test
world's repo at its first commit (today's 6% on the gross amount), PACTIQ builds and
freezes the contract (the code's cells fail), then "the fix branch" lands: the index
holds a second commit whose ``compute`` matches the to-be. Run checks' detection finds
it; the re-derive job syncs, reads the same symbol at the new commit, derives the as-is
runs in the sandbox and turns the failing cells green, once per commit. The contract is
signed from a k = 3 simulation (an old row); act 6 follows ``agent.TWO_RUNS`` (two runs,
§12.9) whatever the simulation it re-derives."""

import os
from collections.abc import AsyncIterator, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import cast

import pytest
from pydantic import JsonValue

from core import queue
from core.agents.protolab import agent
from core.agents.protolab.inputs import SystemIn
from core.agents.protolab.schemas import Logic
from core.agents.protolab.tests.world import REF, SYSTEM, TO_BE, logic_dict
from core.agents.testing import scripted_by_alias
from core.cr import contract, explore_map, prototype, rederive, rederive_read
from core.cr.bundle import Bundle
from core.cr.contract_schemas import StoredConformance
from core.cr.prototype import inputs
from core.cr.tests.rederive_world import (
    FIX,
    REPO,
    SYSTEM_ID,
    TODAY,
    connect,
    index_fix,
    synced_at,
)
from core.cr.tests.test_prototype_job import FP, replies
from core.cr.tests.test_prototype_job import _cr as new_cr  # pyright: ignore[reportPrivateUsage]
from core.db import Session, session_scope
from core.db.cr_rows import ContractRow, CrRow
from core.db.repos import connections, contracts, crs, simulations
from core.db.rows import ConnectionRow
from core.integrations import sync_queue
from core.integrations.registry import Registry
from core.tests.sandbox_box import box, compose

__all__ = ["box", "compose"]  # fixtures
pytestmark = [pytest.mark.anyio, pytest.mark.integration]
OLD = SYSTEM.ref.commit


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


@dataclass(frozen=True)
class World:
    cr: CrRow
    connection: ConnectionRow
    syncs: list[str]


async def _signed(cr: CrRow, monkeypatch: pytest.MonkeyPatch) -> ContractRow:
    """PROTOLAB's k = 3 run at the first commit, the contract built on it and closed."""
    with (
        monkeypatch.context() as k3,
        scripted_by_alias(monkeypatch, replies(TO_BE, TO_BE, TO_BE)),
    ):
        k3.setattr(agent, "TWO_RUNS", False)
        await prototype.simulate(cr_id=cr.id, fingerprint=FP)
    async with session_scope() as session:
        sim = await simulations.latest(session, cr.id, FP, ok_only=True)
        assert sim is not None
        built = await contract.build(session, cr, sim)
        locked = await crs.update_cr(session, cr.id, status="approved_for_dev")
        signed = await contract.finalize(session, locked, built)
        assert signed is not None
    return signed


@pytest.fixture
async def world(
    engine_on: None,
    box: tuple[str, str],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> AsyncIterator[World]:
    del engine_on
    prototype.configure(box[1], runs_code=True, embeddings=False)
    explore_map.configure(cast("Registry", object()))

    async def code(bundle: Bundle) -> tuple[list[SystemIn], list[str]]:
        del bundle
        return [SYSTEM], [SYSTEM.ref.label]

    monkeypatch.setattr(inputs, "_code", code)
    await queue.connect(os.environ["REDIS_URL"])
    cr = await new_cr()
    signed = await _signed(cr, monkeypatch)
    assert signed.status == "signed"
    async with session_scope() as session:
        row = await connect(session, cr.project_id, OLD)
    index_fix(tmp_path, row)
    syncs: list[str] = []

    async def fake_sync(
        session: Session, found: ConnectionRow, refs: Sequence[str], **_: object
    ) -> tuple[list[str], list[str]]:
        """``enqueue_syncs``: the sync job finds the fix branch's head at once."""
        syncs.extend(refs)
        done: dict[str, JsonValue] = {"status": "ok", "sha": FIX, "error": None}
        for ref in refs:
            await connections.set_sync(session, found.project_id, found.id, ref, done)
        await session.commit()
        return list(refs), []

    monkeypatch.setattr(sync_queue, "enqueue_syncs", fake_sync)
    yield World(cr, row, syncs)
    await queue.disconnect()


def fixed_replies() -> dict[str, list[str]]:
    """Two as-is runs at the fix commit: today's code is now the to-be's. They agree,
    so the evaluator isn't called."""
    fixed = logic_dict(
        as_is={"code": TO_BE, "cites": [{"ref": REF, "lines": [12, 13]}]}
    )
    one = Logic.model_validate(fixed).model_dump_json()
    return {"workhorse": [one], "crosscheck": [one]}


async def _current(cr: CrRow) -> tuple[ContractRow, StoredConformance]:
    async with session_scope() as session:
        row = await contracts.current(session, cr.id)
    assert row is not None
    assert row.conformance is not None
    return row, StoredConformance.model_validate(row.conformance)


async def _stale(world: World) -> dict[str, str]:
    async with session_scope() as session:
        row = await contracts.current(session, world.cr.id)
        assert row is not None
        return await rederive.stale(session, world.cr, row)


async def test_the_fix_commit_turns_the_failing_cells_green_once(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    _, before = await _current(world.cr)
    assert {c.status for c in before.cells if c.system == SYSTEM_ID} == {"fail"}
    assert await _stale(world) == {}  # the index holds the commit the contract read
    async with session_scope() as session:
        await synced_at(session, world.connection, FIX)
    assert await _stale(world) == {SYSTEM_ID: FIX}
    with scripted_by_alias(monkeypatch, fixed_replies()) as called:
        await rederive.rederive(cr_id=world.cr.id, system=SYSTEM_ID, commit=FIX)
    assert sorted(called) == ["crosscheck", "workhorse"]
    assert world.syncs == [REPO]
    row, after = await _current(world.cr)
    mine = [c for c in after.cells if c.system == SYSTEM_ID]
    assert mine
    assert {c.status for c in mine} == {"pass"}
    assert all(c.as_is == c.to_be for c in mine)  # figures from the sandbox runs
    assert [(r.system, r.commit, len(r.code_hashes)) for r in after.rederived] == [
        (SYSTEM_ID, FIX, 2)
    ]
    assert await _stale(world) == {}
    async with session_scope() as session:
        events = [
            e
            for e in await crs.list_events(session, world.cr.id)
            if e.type == "conformance_run"
        ]
    assert events[-1].data["system"] == SYSTEM_ID
    assert events[-1].data["commit"] == FIX
    # Once per commit: the same job again calls no model and writes nothing.
    await rederive.rederive(cr_id=world.cr.id, system=SYSTEM_ID, commit=FIX)
    again, kept = await _current(world.cr)
    assert (kept, again.conformance_at) == (after, row.conformance_at)
    # Run checks from stored data keeps the re-derived cells.
    async with session_scope() as session:
        locked = await crs.get_cr(session, world.cr.id, for_update=True)
        assert locked is not None
        checked = await contract.run_checks(session, locked, again)
    held = StoredConformance.model_validate(checked.conformance)
    assert {c.status for c in held.cells if c.system == SYSTEM_ID} == {"pass"}
    assert held.rederived == after.rederived


async def test_refused_logic_is_recorded_as_not_run(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    bad = logic_dict(as_is={"code": TO_BE, "cites": [{"ref": REF, "lines": [99]}]})
    one = Logic.model_validate(
        bad
    ).model_dump_json()  # cites a line the fix commit doesn't have
    with scripted_by_alias(
        monkeypatch, {"workhorse": [one] * 4, "crosscheck": [one] * 2}
    ):
        await rederive.rederive(cr_id=world.cr.id, system=SYSTEM_ID, commit=FIX)
    _, after = await _current(world.cr)
    mine = [c for c in after.cells if c.system == SYSTEM_ID]
    assert {(c.status, c.reason) for c in mine} == {("not_run", "refused")}
    assert [r.commit for r in after.rederived] == [FIX]


async def test_a_failed_sync_stores_nothing(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def failed(
        session: Session, found: ConnectionRow, refs: Sequence[str], **_: object
    ) -> tuple[list[str], list[str]]:
        for ref in refs:
            await connections.set_sync(
                session, found.project_id, found.id, ref, {"status": "failed"}
            )
        await session.commit()
        return list(refs), []

    monkeypatch.setattr(sync_queue, "enqueue_syncs", failed)
    _, before = await _current(world.cr)
    await rederive.rederive(cr_id=world.cr.id, system=SYSTEM_ID, commit=FIX)
    _, after = await _current(world.cr)
    assert after == before
    assert rederive_read.WAIT_S > 0


async def test_a_sync_back_at_the_read_commit_calls_no_model(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def same(
        session: Session, found: ConnectionRow, refs: Sequence[str], **_: object
    ) -> tuple[list[str], list[str]]:
        assert list(refs) == [REPO]
        await synced_at(session, found, OLD)
        await session.commit()
        return list(refs), []

    monkeypatch.setattr(sync_queue, "enqueue_syncs", same)
    _, before = await _current(world.cr)
    with scripted_by_alias(monkeypatch, {}) as called:
        await rederive.rederive(cr_id=world.cr.id, system=SYSTEM_ID, commit=FIX)
    assert called == []
    assert (await _current(world.cr))[1] == before


async def test_a_revert_reads_today_again_with_no_model(
    world: World, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _, before = await _current(world.cr)
    with scripted_by_alias(monkeypatch, fixed_replies()):
        await rederive.rederive(cr_id=world.cr.id, system=SYSTEM_ID, commit=FIX)
    index_fix(tmp_path, world.connection, TODAY, sha=OLD)

    async def back(
        session: Session, found: ConnectionRow, refs: Sequence[str], **_: object
    ) -> tuple[list[str], list[str]]:
        assert list(refs) == [REPO]
        await synced_at(session, found, OLD)
        await session.commit()
        return list(refs), []

    monkeypatch.setattr(sync_queue, "enqueue_syncs", back)
    async with session_scope() as session:
        await synced_at(session, world.connection, OLD)
    assert await _stale(world) == {SYSTEM_ID: OLD}  # A, B, then A: news again
    with scripted_by_alias(monkeypatch, {}) as called:
        await rederive.rederive(cr_id=world.cr.id, system=SYSTEM_ID, commit=OLD)
    assert called == []  # byte for byte what the simulation read
    _, after = await _current(world.cr)
    assert [r.commit for r in after.rederived] == [FIX, OLD]
    mine = [c for c in after.cells if c.system == SYSTEM_ID]
    assert mine == [c for c in before.cells if c.system == SYSTEM_ID]
    assert await _stale(world) == {}
