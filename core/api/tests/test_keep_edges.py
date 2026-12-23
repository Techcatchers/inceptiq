"""Try your own's and Keep's edges (ADR 0012 §4, §9) on the same world as
``test_keep_records.py``: Try's 409, 504 and 503, the abort on timeout, a failed Try
that logs no record, and a keep in sign-off superseding the contract."""

import pytest

from core import queue
from core.api.tests.test_crs import sign_in
from core.api.tests.test_keep_records import RECORD, World, post_keep, world
from core.cr import prototype
from core.cr.tests.simulation_factory import new_contract
from core.db.repos import contracts, crs
from core.tests.sandbox_box import box, compose

__all__ = ["box", "compose", "world"]  # fixtures
pytestmark = [pytest.mark.anyio, pytest.mark.integration]
MARK = 987_654_321
"""A figure no log line holds unless the record leaked into it."""


async def test_try_409s_with_no_ok_simulation(world: World) -> None:
    async with world.db() as session:
        await crs.update_cr(session, world.cr_id, fingerprint="0" * 64)
        await session.commit()
    val = await sign_in(world.http, "val")
    got = await world.http.post(
        f"{world.base}/try", json={"record": RECORD}, headers=val
    )
    assert got.status_code == 409


async def test_try_504s_when_nobody_answers_and_the_job_is_aborted(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    val = await sign_in(world.http, "val")
    monkeypatch.setattr(prototype, "TRY_WAIT_S", 1)
    slow = await world.http.post(  # no worker on the queue: nobody answers
        f"{world.base}/try", json={"record": RECORD}, headers=val
    )
    assert (slow.status_code, slow.json()["detail"]) == (504, "Try took too long")
    with pytest.raises(queue.CallTimeoutError):
        await queue.call(
            prototype.try_job,
            key="try:aborted",
            wait_s=1,
            queue="trial",
            simulation_id=world.first.id,
            record=RECORD,
        )
    assert await queue.finished("try:aborted", "trial") == "aborted"


async def test_a_failed_try_is_a_503_and_logs_no_record(
    world: World, caplog: pytest.LogCaptureFixture, capfd: pytest.CaptureFixture[str]
) -> None:
    val = await sign_in(world.http, "val")
    prototype.configure(None, runs_code=False, embeddings=False)  # no sandbox here
    record = {**RECORD, "amount_cents": MARK}
    async with queue.worker([prototype.try_job], queue="trial"):
        down = await world.http.post(
            f"{world.base}/try", json={"record": record}, headers=val
        )
    assert down.status_code == 503
    out, err = capfd.readouterr()
    assert str(MARK) not in caplog.text + out + err


async def test_a_keep_in_sign_off_supersedes_the_contract(world: World) -> None:
    async with world.db() as session:
        cr = await crs.get_cr(session, world.cr_id)
        assert cr is not None
        fp = world.first.fingerprint
        await contracts.create_version(
            session, cr.org_id, cr.id, new_contract(world.first.id, fp)
        )
        await crs.update_cr(session, cr.id, fingerprint=fp, status="awaiting_approvals")
        await session.commit()
    lena = await sign_in(world.http, "lena")
    kept = await post_keep(world, lena)
    assert kept.status_code == 202, kept.text
    async with world.db() as session:
        cr = await crs.get_cr(session, world.cr_id)
        live = await contracts.current(session, world.cr_id)
        events = await crs.list_events(session, world.cr_id)
    assert cr is not None
    assert cr.status == "in_business_review"  # signers sign again
    assert cr.fingerprint != fp
    assert live is None  # version 1 superseded
    assert "contract_superseded" in {e.type for e in events}
