"""ADR 0015 QA on the scratch Postgres, the test Redis and the real sandbox, the model
scripted per alias: coverage is the project's only; every fingerprint is the same byte
for byte with an overlap or without; a re-run after a neighbour closed takes a full
run and a fresh snapshot, never a stale no-model reuse (QA's D1); and ``bundle.load``'s
``closed`` query
timed on a project with 50 closed contracts."""

import statistics
import time

import pytest

from core import llm
from core.agents.protolab.tests.world import GROSS_TO_BE, SYSTEM, TO_BE
from core.agents.testing import scripted_by_alias
from core.cr import contract, coverage, prototype
from core.cr.bundle import load
from core.cr.loop import current_fingerprint
from core.cr.prototype.store import basis_of
from core.cr.tests.test_contract_memory_job import FP, QUESTION, TEXT, pair, replies
from core.db import session_scope
from core.db.cr_rows import ContractRow, CrRow, NewContract
from core.db.repos import contracts, crs, profile, questions, simulations
from core.tests.sandbox_box import box, compose

__all__ = ["box", "compose", "pair"]  # fixtures
pytestmark = [
    pytest.mark.anyio,
    pytest.mark.integration,
    pytest.mark.usefixtures("k3"),  # k = 3, as written
]


async def _simulate(
    cr: CrRow, code: str, monkeypatch: pytest.MonkeyPatch, fingerprint: str = FP
) -> list[str]:
    """One PROTOLAB job; the prompts every model call got."""
    seen: list[str] = []
    with scripted_by_alias(monkeypatch, replies(code)):
        inner = llm.acompletion

        async def spy(alias: str, **kwargs: object) -> object:
            seen.append(str(kwargs.get("messages")))
            return await inner(alias, **kwargs)

        monkeypatch.setattr(llm, "acompletion", spy)
        await prototype.simulate(cr_id=cr.id, fingerprint=fingerprint)
    return seen


async def _close(cr: CrRow) -> ContractRow:
    async with session_scope() as session:
        sim = await simulations.latest(session, cr.id, FP, ok_only=True)
        assert sim is not None
        signed = await contract.finalize(
            session, cr, await contract.build(session, cr, sim)
        )
    assert signed is not None
    return signed


async def _elsewhere(like: CrRow) -> CrRow:
    """A CR on the same function in another project of the same org."""
    async with session_scope() as session:
        other = await profile.create_project(session, name="Other")
        cr = await crs.create_cr(
            session, org_id=like.org_id, project_id=other.id, owner_id=like.owner_id,
            title="Pay 9%", text=TEXT, status="in_business_review",
            idempotency_key=None,
        )  # fmt: skip
        cr = await crs.update_cr(session, cr.id, fingerprint=FP)
        await questions.add_question(session, like.org_id, cr.id, QUESTION)
    return cr


async def test_another_projects_contract_is_never_a_baseline(
    pair: tuple[CrRow, CrRow], monkeypatch: pytest.MonkeyPatch
) -> None:
    mine, _ = pair
    theirs = await _elsewhere(mine)
    await _simulate(theirs, TO_BE, monkeypatch)
    await _close(theirs)
    await _simulate(mine, TO_BE, monkeypatch)
    async with session_scope() as session:
        assert await contracts.closed(session, mine.project_id) == []
        assert [
            c.cr_id for c in await contracts.closed(session, theirs.project_id)
        ] == [theirs.id]
        row = await simulations.latest(session, mine.id, FP, ok_only=True)
    assert row is not None
    assert row.baselines == []


async def test_every_fingerprint_is_the_same_byte_for_byte_with_an_overlap(
    pair: tuple[CrRow, CrRow], monkeypatch: pytest.MonkeyPatch
) -> None:
    parent, child = pair
    async with session_scope() as session:
        before = await load(session, child)
    alone_fp, alone_basis = current_fingerprint(before), basis_of(before)
    await _simulate(parent, TO_BE, monkeypatch)
    signed = await _close(parent)
    async with session_scope() as session:
        child = await crs.update_cr(
            session, child.id, follows_id=parent.id, follows_version=signed.version
        )
    await _simulate(child, GROSS_TO_BE, monkeypatch)
    async with session_scope() as session:
        fresh = await crs.get_cr(session, child.id)
        assert fresh is not None
        after = await load(session, fresh)
        row = await simulations.latest(session, child.id, FP, ok_only=True)
    assert row is not None
    assert coverage.stored(row.baselines)  # the overlap is there
    assert after.closed  # and on the bundle
    assert (fresh.fingerprint, row.fingerprint) == (FP, FP)
    assert current_fingerprint(after) == alone_fp
    assert basis_of(after) == alone_basis
    assert row.basis == alone_basis
    built = await _close(fresh)
    assert built.fingerprint == FP


async def test_a_rerun_after_a_neighbour_closed_takes_a_fresh_snapshot(
    pair: tuple[CrRow, CrRow], monkeypatch: pytest.MonkeyPatch
) -> None:
    """QA's D1 (ADR 0015 §3, question 10): a no-model re-run would copy a snapshot
    taken before a neighbour closed onto a row that started after it, and so never
    read stale. Reuse is refused while the snapshot is stale: the full run that
    replaces it takes the neighbour's baseline, and nothing reads stale."""
    first, second = pair
    await _simulate(first, TO_BE, monkeypatch)
    await _simulate(second, TO_BE, monkeypatch)  # snapshot: nothing closed yet
    await _close(first)
    moved = "e" * 64  # a new answer: same basis, so it would reuse with no model
    async with session_scope() as session:
        second = await crs.update_cr(session, second.id, fingerprint=moved)
    seen = await _simulate(second, TO_BE, monkeypatch, fingerprint=moved)
    async with session_scope() as session:
        bundle = await load(session, second)
        row = await simulations.latest(session, second.id, moved, ok_only=True)
    assert seen  # a full run: the models were called
    assert row is not None
    held = {(b.cr, b.system) for b in coverage.stored(row.baselines)}
    assert held == {(first.id, SYSTEM.ref.id)}  # the fresh snapshot
    assert coverage.stale(bundle, row) == []


async def _fifty(like: CrRow, signed: ContractRow, n: int) -> None:
    new = NewContract.model_validate(
        signed.model_dump(include=set(NewContract.model_fields))
    )
    async with session_scope() as session:
        for i in range(n):
            cr = await crs.create_cr(
                session, org_id=like.org_id, project_id=like.project_id,
                owner_id=like.owner_id, title=f"Pay {i}", text=TEXT,
                status="approved_for_dev", idempotency_key=None,
            )  # fmt: skip
            await contracts.create_version(session, like.org_id, cr.id, new)
            await contracts.mark_signed(session, cr.id, 1)


async def _timed(cr: CrRow, n: int = 20) -> tuple[float, float]:
    """The median of ``n`` ``bundle.load`` and ``contracts.closed`` calls, in ms."""
    loads: list[float] = []
    scans: list[float] = []
    async with session_scope() as session:
        for _ in range(n):
            t = time.perf_counter()
            await load(session, cr)
            loads.append((time.perf_counter() - t) * 1000)
            t = time.perf_counter()
            await contracts.closed(session, cr.project_id)
            scans.append((time.perf_counter() - t) * 1000)
    return statistics.median(loads), statistics.median(scans)


async def test_bundle_loads_closed_on_a_project_with_fifty_contracts(
    pair: tuple[CrRow, CrRow], monkeypatch: pytest.MonkeyPatch
) -> None:
    first, second = pair
    await _simulate(first, TO_BE, monkeypatch)
    signed = await _close(first)
    one = await _timed(second)
    await _fifty(first, signed, 50)
    fifty = await _timed(second)
    print(f"\nQA timing: 1 closed load={one[0]:.2f}ms closed={one[1]:.2f}ms")  # noqa: T201
    print(f"QA timing: 51 closed load={fifty[0]:.2f}ms closed={fifty[1]:.2f}ms")  # noqa: T201
    async with session_scope() as session:
        assert len(await contracts.closed(session, second.project_id)) == 51
    assert fifty[0] < 1000  # a loose ceiling: the numbers are the report
