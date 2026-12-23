"""Cancel stops LOGIQ cleanly (ADR 0008 §6), with a scripted model on a real Redis and
Postgres: cancelled while it reads, the job is aborted and writes nothing; Run again
reads the request afresh, and an edit drops the replies from before it."""

import asyncio
import time
from typing import Any

import pytest

from core import llm, queue
from core.agents.logiq.tests.cr1042 import JSON
from core.agents.testing import scripted
from core.cr import cancel, intake, understand
from core.cr.run_state import CANCELLED
from core.cr.tests.test_reread import reply, state, waited
from core.cr.tests.test_understand import submit, world
from core.db import session_scope
from core.db.repos import crs, profile
from core.db.rows import Person, Project
from core.tests.jobs import wait

pytestmark = [
    pytest.mark.anyio,
    pytest.mark.integration,
    pytest.mark.usefixtures("asks_at_understand"),  # these read the questions it asks
]
__all__ = ["waited", "world"]  # fixtures


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


async def _sofia() -> Person:
    async with session_scope() as session:
        org = await profile.get_org(session)
        assert org is not None
        people = await profile.list_people(session, org.id)
        return next(p for p in people if p.login == "sofia")


async def _steer(cr_id: str, person: Person, text: str | None = None) -> None:
    """What ``cancel_cr`` (no ``text``) and ``edit_cr`` do."""
    async with session_scope() as session:
        cr = await crs.get_cr(session, cr_id, for_update=True)
        assert cr is not None
        if text is None:
            await cancel.cancel(session, cr, person)
        else:
            await cancel.edit(session, cr, person, text)
    if text is None:
        await cancel.abort_jobs(cr_id)
    else:
        assert await intake.enqueue(cr_id) is True


async def test_cancelled_while_reading_nothing_is_stored_and_run_again_works(
    world: Project, monkeypatch: pytest.MonkeyPatch
) -> None:
    cr = await submit(world)
    sofia = await _sofia()
    real = understand._read  # pyright: ignore[reportPrivateUsage]

    async def cancelled_while_reading(context: Any) -> Any:
        found = await real(context)
        await _steer(cr.id, sofia)  # the owner presses Stop
        return found

    monkeypatch.setattr(understand, "_read", cancelled_while_reading)
    await intake.enqueue(cr.id)
    with scripted(monkeypatch, [JSON] * 2):
        async with queue.worker([understand.understand]):
            assert await wait(f"understand:{cr.id}", timeout_s=30) in {
                "aborted",
                "complete",
            }
    found, bundle = await state(cr.id)
    assert found.status == "on_hold"
    assert bundle.run is not None
    assert (bundle.run.outcome, bundle.run.error_kind) == ("error", CANCELLED)
    kinds = [e.type for e in bundle.events]
    assert "run_cancelled" in kinds
    assert not {"run_failed", "finding"} & set(kinds)
    assert bundle.questions == []
    monkeypatch.setattr(understand, "_read", real)
    await reply(cr.id, sofia.id, "An old reply.")  # on hold: stored only
    await _steer(cr.id, sofia, cr.text + " Amended deals re-base.")
    with scripted(monkeypatch, [JSON]) as calls:
        async with queue.worker([understand.understand]):
            assert await wait(f"understand:{cr.id}", timeout_s=30) == "complete"
    sent = str(calls[0]["messages"][-1]["content"])
    assert "Amended deals re-base." in sent
    assert "<reply" not in sent  # the reply came before the edit
    found, _ = await state(cr.id)
    assert found.status == "awaiting_answers"


async def test_stop_mid_call_aborts_at_once_recover_leaves_it_and_an_edit_runs(
    world: Project, monkeypatch: pytest.MonkeyPatch
) -> None:
    cr = await submit(world)
    sofia = await _sofia()
    entered = asyncio.Event()

    async def blocked(alias: str, **kwargs: object) -> object:
        del alias, kwargs
        entered.set()
        await asyncio.Event().wait()  # the provider never answers
        return None

    monkeypatch.setattr(llm, "acompletion", blocked)
    key = f"understand:{cr.id}"
    assert await intake.enqueue(cr.id) is True
    async with queue.worker([understand.understand]):
        async with asyncio.timeout(10):
            await entered.wait()
        began = time.monotonic()
        await _steer(cr.id, sofia)  # Stop: returns once the job has stopped
        assert time.monotonic() - began < 3
        assert await queue.finished(key) == "aborted"
        found, bundle = await state(cr.id)
        assert found.status == "on_hold"
        kinds = [e.type for e in bundle.events]
        assert (kinds.count("run_cancelled"), kinds.count("run_failed")) == (1, 0)
        assert bundle.run is not None
        assert bundle.run.error_kind == CANCELLED  # not the job's own "cancelled"
        queued: list[str] = []

        async def record(job: object, *, key: str, **kwargs: object) -> bool:
            del job, kwargs
            queued.append(key)
            return True

        with monkeypatch.context() as patch:
            patch.setattr(queue, "enqueue", record)
            await intake.recover()
        assert not [k for k in queued if k.endswith(f":{cr.id}")]
        with scripted(monkeypatch, [JSON]):  # edit at once: it runs and completes
            await _steer(cr.id, sofia, cr.text + " From 1 January 2027.")
            assert await wait(key, timeout_s=30) == "complete"
    found, _ = await state(cr.id)
    assert found.status == "awaiting_answers"
