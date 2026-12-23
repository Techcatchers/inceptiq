"""LOGIQ re-reads on the owner's reply (ADR 0008 §1), with a scripted model on a real
Redis and Postgres: a reply completes a request LOGIQ couldn't place; a burst makes one
run; a reply during the run makes exactly one more; passes stop at three; nobody else's
reply re-reads; an asked question is never asked again; the eleventh re-read is refused."""

import json
import uuid
from typing import Any

import pytest

from core.agents.logiq.tests.cr1042 import JSON, REPLY
from core.agents.testing import scripted
from core.cr import intake, reread, reread_limits, understand
from core.cr.bundle import Bundle, as_person, load
from core.cr.tests.test_understand import run_once, submit, world
from core.db import session_scope
from core.db.cr_rows import CrRow, NewEvent
from core.db.repos import crs, profile
from core.db.rows import Project

pytestmark = [
    pytest.mark.anyio,
    pytest.mark.integration,
    pytest.mark.usefixtures("asks_at_understand"),  # these read the questions it asks
]
__all__ = ["world"]  # the fixture, shared with test_understand
UNKNOWN = json.dumps(REPLY | {"change_type": "unknown", "ambiguities": []})
COMPLETE = json.dumps(REPLY | {"ambiguities": []})


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


@pytest.fixture(autouse=True)
def waited(monkeypatch: pytest.MonkeyPatch) -> list[float]:
    waited: list[float] = []

    async def skip(seconds: float) -> None:
        waited.append(seconds)

    monkeypatch.setattr(understand, "_sleep", skip)
    return waited


async def _person(login: str) -> uuid.UUID:
    async with session_scope() as session:
        org = await profile.get_org(session)
        assert org is not None
        return next(
            p.id for p in await profile.list_people(session, org.id) if p.login == login
        )


async def reply(cr_id: str, person: uuid.UUID, text: str) -> bool:
    """What ``post_cr_message`` does: store the reply, reopen when it triggers, commit,
    then queue LOGIQ. True when it reopened."""
    async with session_scope() as session:
        cr = await crs.get_cr(session, cr_id, for_update=True)
        assert cr is not None
        author = as_person(person)
        await crs.add_event(
            session,
            cr.org_id,
            cr.id,
            NewEvent(type="message", actor=author, data={"text": text}),
        )
        reopened = (
            await reread.request(session, cr) if reread.triggers(cr, author) else None
        )
    if reopened is not None:
        await intake.enqueue(cr_id)
    return reopened is not None


async def state(cr_id: str) -> tuple[CrRow, Bundle]:
    async with session_scope() as session:
        cr = await crs.get_cr(session, cr_id)
        assert cr is not None
        return cr, await load(session, cr)


async def unplaced(project: Project, monkeypatch: pytest.MonkeyPatch) -> CrRow:
    """A CR LOGIQ couldn't place: ``needs_clarification`` with no question."""
    cr = await submit(project)
    await intake.enqueue(cr.id)
    with scripted(monkeypatch, [UNKNOWN]):
        assert await run_once(cr.id) == "complete"
    found, bundle = await state(cr.id)
    assert (found.status, bundle.questions) == ("needs_clarification", [])
    return found


def _sent(call: dict[str, Any]) -> str:
    return str(call["messages"][-1]["content"])


async def test_the_owners_reply_completes_the_request(
    world: Project, monkeypatch: pytest.MonkeyPatch, waited: list[float]
) -> None:
    cr = await unplaced(world, monkeypatch)
    sofia = await _person("sofia")
    assert await reply(cr.id, sofia, "It changes how commission is paid.") is True
    with scripted(monkeypatch, [COMPLETE]) as calls:
        assert await run_once(cr.id) == "complete"
    assert len(calls) == 1
    assert '<reply n="1"' in _sent(calls[0])
    assert "It changes how commission is paid." in _sent(calls[0])
    assert waited == [reread.REPLY_WAIT_S]
    found, bundle = await state(cr.id)
    assert found.status == "ready_to_explore"
    moves = [
        (e.to_status, e.actor) for e in bundle.events if e.type == "status_changed"
    ]
    assert moves[-3:] == [
        ("reopened", as_person(sofia)),
        ("understanding", moves[-2][1]),
        ("ready_to_explore", moves[-1][1]),
    ]
    last = [e for e in bundle.events if e.type == "finding"][-1]
    said = next(e for e in bundle.events if e.type == "message")
    assert (last.data["read_through"], last.data["replies"]) == (said.id, 1)


async def test_a_burst_of_replies_makes_one_run(
    world: Project, monkeypatch: pytest.MonkeyPatch
) -> None:
    cr = await unplaced(world, monkeypatch)
    sofia = await _person("sofia")
    reopened = [await reply(cr.id, sofia, f"Detail {n}.") for n in range(3)]
    assert reopened == [True, False, False]  # reopened: stored only
    with scripted(monkeypatch, [COMPLETE]) as calls:
        assert await run_once(cr.id) == "complete"
    assert len(calls) == 1
    assert _sent(calls[0]).count("<reply ") == 3


async def test_a_reply_during_the_run_makes_exactly_one_more(
    world: Project, monkeypatch: pytest.MonkeyPatch
) -> None:
    cr = await unplaced(world, monkeypatch)
    sofia = await _person("sofia")
    real = understand._read  # pyright: ignore[reportPrivateUsage]
    passes: list[int] = []

    async def read_then_reply(context: Any) -> Any:
        found = await real(context)
        passes.append(len(found.replies))
        if len(passes) == 1:  # the owner adds a line while LOGIQ reads
            assert await reply(cr.id, sofia, "One more thing.") is False
        return found

    monkeypatch.setattr(understand, "_read", read_then_reply)
    await reply(cr.id, sofia, "First.")
    with scripted(monkeypatch, [UNKNOWN, COMPLETE]) as calls:
        assert await run_once(cr.id) == "complete"
    assert (len(calls), passes) == (2, [1, 2])
    found, _ = await state(cr.id)
    assert found.status == "ready_to_explore"


async def test_passes_stop_at_three_and_the_run_stays_open(
    world: Project, monkeypatch: pytest.MonkeyPatch
) -> None:
    cr = await unplaced(world, monkeypatch)
    sofia = await _person("sofia")
    real = understand._read  # pyright: ignore[reportPrivateUsage]

    async def always_more(context: Any) -> Any:
        found = await real(context)
        await reply(cr.id, sofia, "And another.")
        return found

    monkeypatch.setattr(understand, "_read", always_more)
    await reply(cr.id, sofia, "First.")
    with scripted(monkeypatch, [UNKNOWN] * 3) as calls:
        assert await run_once(cr.id) == "complete"
    assert len(calls) == reread.MAX_PASSES
    found, bundle = await state(cr.id)
    assert found.status == "reopened"  # recover takes the open run from here
    assert bundle.run is not None
    assert bundle.run.ended_at is None


async def test_nobody_elses_reply_and_no_other_status_re_reads(
    world: Project, monkeypatch: pytest.MonkeyPatch
) -> None:
    cr = await unplaced(world, monkeypatch)
    assert (
        await reply(cr.id, await _person("lena"), "I think it's close date.") is False
    )
    sofia = await _person("sofia")
    assert await reply(cr.id, sofia, "It's a logic change.") is True
    with scripted(monkeypatch, [COMPLETE]):
        await run_once(cr.id)
    assert await reply(cr.id, sofia, "Thanks.") is False  # ready_to_explore now
    _, bundle = await state(cr.id)
    assert sum(e.type == "message" for e in bundle.events) == 3


async def test_an_asked_question_is_never_asked_again(
    world: Project, monkeypatch: pytest.MonkeyPatch
) -> None:
    cr = await submit(world)
    await intake.enqueue(cr.id)
    with scripted(monkeypatch, [JSON]):
        await run_once(cr.id)
    before, first = await state(cr.id)
    assert before.status == "awaiting_answers"
    asked = {q.id: (q.key, q.status, q.text) for q in first.questions}
    assert await reply(cr.id, await _person("sofia"), "Use the close date.") is True
    with scripted(monkeypatch, [JSON]) as calls:  # it raises the same keys again
        await run_once(cr.id)
    assert '"key": "comp.policy.by"' in _sent(calls[0])
    found, bundle = await state(cr.id)
    assert {q.id: (q.key, q.status, q.text) for q in bundle.questions} == asked
    assert found.status == "awaiting_answers"
    last = [e for e in bundle.events if e.type == "finding"][-1]
    assert last.data["already_asked"] == len(asked)


async def test_in_business_review_reply_is_stored_only(
    world: Project, monkeypatch: pytest.MonkeyPatch
) -> None:
    """in_business_review is not in TRIGGERS: the owner's reply is stored, never re-reads."""
    cr = await submit(world)
    # Force the CR directly to in_business_review (bypasses lifecycle machine; test only)
    async with session_scope() as session:
        await crs.update_cr(session, cr.id, status="in_business_review")
        cr_now = await crs.get_cr(session, cr.id)
    assert cr_now is not None
    assert cr_now.status == "in_business_review"
    sofia = await _person("sofia")
    assert await reply(cr.id, sofia, "It applies from Q1 2027.") is False
    found, bundle = await state(cr.id)
    assert found.status == "in_business_review"
    messages = [e for e in bundle.events if e.type == "message"]
    assert len(messages) == 1  # stored
    reopened = [e for e in bundle.events if e.to_status == "reopened"]
    assert reopened == []  # never moved


async def test_a_provider_error_during_reread_leaves_retry_working(
    world: Project, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A provider error on a re-read leaves run_failed in Understanding; Retry succeeds."""
    cr = await unplaced(world, monkeypatch)
    sofia = await _person("sofia")
    assert await reply(cr.id, sofia, "It's about commission only.") is True

    def boom() -> str:
        msg = "provider down"
        raise ConnectionError(msg)

    with scripted(monkeypatch, [boom]):
        assert await run_once(cr.id) == "complete"
    async with session_scope() as session:
        failed = await crs.get_cr(session, cr.id)
        assert failed is not None
        bundle = await load(session, failed)
    assert failed.status == "understanding"
    assert bundle.run is not None
    assert (bundle.run.outcome, bundle.run.error_kind) == ("error", "ConnectionError")
    assert bundle.events[-1].type == "run_failed"
    # Retry: re-open the run and re-enqueue
    async with session_scope() as session:
        await reread.request_run(session, failed)
    with scripted(monkeypatch, [COMPLETE]):
        assert await intake.enqueue(cr.id) is True
        assert await run_once(cr.id) == "complete"
    found, _ = await state(cr.id)
    assert found.status == "ready_to_explore"


async def _used_up(cr: CrRow, *, edited: bool = False) -> None:
    """``MAX_REREADS`` re-reads, after an edit when ``edited``."""
    async with session_scope() as session:
        if edited:
            edit = NewEvent(type="edited", actor="person:x", data={})
            await crs.add_event(session, cr.org_id, cr.id, edit)
        for _ in range(reread_limits.MAX_REREADS):
            await crs.add_event(
                session,
                cr.org_id,
                cr.id,
                NewEvent(
                    type="status_changed",
                    actor="person:x",
                    to_status="reopened",
                    reason=reread_limits.REASON,
                ),
            )


async def test_the_eleventh_re_read_is_refused_with_one_finding_per_edit(
    world: Project, monkeypatch: pytest.MonkeyPatch
) -> None:
    cr = await unplaced(world, monkeypatch)
    await _used_up(cr)
    sofia = await _person("sofia")
    assert [await reply(cr.id, sofia, f"r{n}") for n in range(2)] == [False, False]
    found, bundle = await state(cr.id)
    assert found.status == "needs_clarification"
    capped = [e for e in bundle.events if e.reason == reread_limits.CAPPED]
    assert len(capped) == 1
    await _used_up(cr, edited=True)  # a fresh request, used up again: said again
    assert await reply(cr.id, sofia, "r2") is False
    _, bundle = await state(cr.id)
    assert len([e for e in bundle.events if e.reason == reread_limits.CAPPED]) == 2


async def test_with_too_little_time_left_no_further_pass_starts(
    world: Project, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The 600 s job stops before a pass it may not finish, and leaves the run open."""
    cr = await unplaced(world, monkeypatch)
    sofia = await _person("sofia")
    real = understand._read  # pyright: ignore[reportPrivateUsage]
    ticks = iter([0.0])

    async def more(context: Any) -> Any:
        found = await real(context)
        await reply(cr.id, sofia, "And another.")
        return found

    monkeypatch.setattr(understand, "_read", more)
    monkeypatch.setattr(understand, "_clock", lambda: next(ticks, 400.0))
    await reply(cr.id, sofia, "First.")
    with scripted(monkeypatch, [UNKNOWN] * 3) as calls:
        assert await run_once(cr.id) == "complete"
    assert len(calls) == 1  # 200 s left after the first pass: under PASS_S
    found, bundle = await state(cr.id)
    assert found.status == "reopened"
    assert bundle.run is not None
    assert bundle.run.ended_at is None
