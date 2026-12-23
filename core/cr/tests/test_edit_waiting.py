"""Edit while the CR waits on clarification, with a scripted model
on the test Redis and the scratch schema: the old wording's unanswered questions are
superseded, LOGIQ reads the new text afresh and may ask the same keys again; refused
with the same text, while LOGIQ runs, or once approvals began."""

import json
from typing import cast

import pytest

from core.agents.logiq.tests.cr1042 import JSON, REPLY
from core.agents.testing import scripted
from core.cr import cancel, explore_map, explore_read, intake
from core.cr.bundle import as_person
from core.cr.question_states import ASKABLE
from core.cr.tests.test_cancel_flow import _sofia, _steer  # pyright: ignore[reportPrivateUsage]
from core.cr.tests.test_reread import state, unplaced, waited
from core.cr.tests.test_understand import run_once, submit, world
from core.db import session_scope
from core.db.cr_rows import NewEvent, NewQuestion
from core.db.repos import crs, questions
from core.db.rows import Person, Project
from core.knowledge import ledger

pytestmark = [
    pytest.mark.anyio,
    pytest.mark.integration,
    pytest.mark.usefixtures("asks_at_understand"),  # these read the questions it asks
]
__all__ = ["waited", "world"]  # fixtures


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


async def _refused(cr_id: str, person: Person, text: str) -> str:
    async with session_scope() as session:
        cr = await crs.get_cr(session, cr_id, for_update=True)
        assert cr is not None
        with pytest.raises(cancel.RefusedError) as refused:
            await cancel.edit(session, cr, person, text)
    return str(refused.value)


async def test_an_edit_supersedes_the_open_questions_and_reads_anew(
    world: Project, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Askable questions (routed, asked, proposed) are superseded; a confirmed and a
    stated answer stand, and a disputed one stays for the owner to settle."""
    cr = await submit(world)
    sofia = await _sofia()
    await intake.enqueue(cr.id)
    with scripted(monkeypatch, [JSON]):
        assert await run_once(cr.id) == "complete"
    found, bundle = await state(cr.id)
    assert found.status == "awaiting_answers"
    first = [q for q in bundle.questions if q.status in ASKABLE]
    assert len(first) == 3
    kept: dict[str, str] = dict(
        zip((q.id for q in first), ("confirmed", "stated"), strict=False)
    )
    async with session_scope() as session:
        for qid, status in kept.items():
            await questions.update_question(session, qid, status=status)
        disputed = NewQuestion(
            seq=9, key="comp.other", scope={}, text="Which other?", detector="vague",
            why="It changes the payout.", blocking=True, options=[],
            department_id=None, routed_to=[sofia.id], routing_reason="the requester's",
            status="disputed",
        )  # fmt: skip
        planted = await questions.add_question(session, cr.org_id, cr.id, disputed)
    kept[planted.id] = "disputed"
    _, bundle = await state(cr.id)
    kept |= {q.id: q.status for q in bundle.questions if q.status not in ASKABLE}
    assert set(kept.values()) >= {"confirmed", "stated", "disputed"}
    open_ = [q for q in first if q.id not in kept]
    asked = {p for q in open_ for p in q.routed_to}
    assert asked
    assert "reads the same" in await _refused(cr.id, sofia, cr.text)
    await _steer(cr.id, sofia, cr.text + " From 1 January 2027.")  # queues understand
    found, bundle = await state(cr.id)
    assert found.status == "reopened"
    assert bundle.run is not None
    assert bundle.run.ended_at is None  # LOGIQ's new run is open
    assert {q.id: q.status for q in bundle.questions} == kept  # same IDs, same states
    edited = next(e for e in bundle.events if e.type == "edited")
    assert edited.data["superseded"] == [q.id for q in open_]
    async with session_scope() as session:
        for person in asked:  # the inbox drops them
            inbox = {q.id for q in await questions.open_for(session, person)}
            assert not inbox & {q.id for q in open_}
    assert "Only a cancelled" in await _refused(cr.id, sofia, cr.text + " Again.")
    with scripted(monkeypatch, [JSON]):
        assert await run_once(cr.id) == "complete"
    _, bundle = await state(cr.id)
    again = {q.key: q for q in bundle.questions if q.id not in kept}
    assert set(again) == {q.key for q in open_}  # asked afresh, under new IDs
    assert not {q.id for q in again.values()} & {q.id for q in open_}
    assert {q.id: q.status for q in bundle.questions if q.id in kept} == kept


async def test_an_edit_is_refused_once_approvals_began(
    world: Project, monkeypatch: pytest.MonkeyPatch
) -> None:
    cr = await unplaced(world, monkeypatch)
    sofia = await _sofia()
    async with session_scope() as session:
        await crs.add_event(
            session,
            cr.org_id,
            cr.id,
            NewEvent(type="behaviour_approved", actor=as_person(sofia.id), data={}),
        )
    assert "Approvals have begun" in await _refused(cr.id, sofia, cr.text + " More.")


def _claiming(today: str) -> str:
    """CR-1042's reading with ``change.from`` saying what happens today."""
    slot = {
        "slot": "change.from",
        "state": "filled",
        "value": today,
        "quote": None,
        "confidence": 0.9,
    }
    slots = cast("list[object]", REPLY["slots"])
    return json.dumps(REPLY | {"slots": [slot, *slots]})


async def test_an_edit_after_the_premise_is_answered_shows_the_new_claim(
    world: Project, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The answered premise hid the old wording's claim about today (CR-1062); an edit
    supersedes it, so the card shows the new wording's ``change.from`` and the
    Explorer may ask the new premise (it isn't in ``asked``)."""
    cr = await submit(world)
    sofia = await _sofia()
    await intake.enqueue(cr.id)
    with scripted(monkeypatch, [_claiming("Credits are ignored")]):
        assert await run_once(cr.id) == "complete"
    async with session_scope() as session:
        premise = NewQuestion(
            seq=9, key=explore_read.PREMISE_KEY,
            scope={**explore_read.premise_scope(cr.id, cr.text)}, text="Already true?",
            detector="premise_conflict", why="The code nets them.", blocking=True,
            options=[], department_id=None, routed_to=[sofia.id],
            routing_reason="the requester's", status="asked",
        )  # fmt: skip
        asked = await questions.add_question(session, cr.org_id, cr.id, premise)
        await ledger.record(
            session, org_id=cr.org_id, question=asked, value="Keep it", rules=None,
            by=sofia.id,
        )  # fmt: skip
        found = await crs.get_cr(session, cr.id)
        assert found is not None
        card, _ = await explore_map.card_query(session, found)
    assert "Credits are ignored" not in card.text  # the answer stands in for it
    await _steer(cr.id, sofia, cr.text + " From 1 January 2027.")
    with scripted(monkeypatch, [_claiming("Credits are netted per deal")]):
        assert await run_once(cr.id) == "complete"
    _, bundle = await state(cr.id)
    edited = next(e for e in bundle.events if e.type == "edited")
    assert asked.id in edited.data["superseded"]  # pyright: ignore[reportOperatorIssue]
    async with session_scope() as session:
        found = await crs.get_cr(session, cr.id)
        assert found is not None
        card, _ = await explore_map.card_query(session, found)
    assert "Credits are netted per deal" in card.text
    assert explore_read.PREMISE_KEY not in card.asked
