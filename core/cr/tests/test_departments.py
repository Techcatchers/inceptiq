"""ADR 0010's review round: a mention moves a waiting CR on as Ask does, no stated
answer once the contract is signed, the Timeline's typed ``department_asked`` fields,
and ``QuestionOut.mentionable``. Repositories in memory and a scripted model."""

import uuid

import pytest

from core.cr import answers, departments, tabs
from core.cr.answers import Refused
from core.cr.bundle import load
from core.cr.question_view import question_out
from core.cr.schemas import AnswerIn, DepartmentRef
from core.cr.tests.fixture import DEPTS, holding
from core.cr.tests.routing_world import (
    FINANCE,
    LENA,
    NO_SESSION,
    SOFIA,
    make_store,
    qid,
    to,
    understood,
)
from core.cr.tests.store import Store

pytestmark = [
    pytest.mark.anyio,
    pytest.mark.usefixtures("asks_at_understand"),
]  # who is asked


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


@pytest.fixture
def store(monkeypatch: pytest.MonkeyPatch) -> Store:
    return make_store(monkeypatch)


async def test_a_mention_that_asks_moves_a_cr_waiting_on_clarification(
    store: Store, monkeypatch: pytest.MonkeyPatch
) -> None:
    cr_id = await understood(monkeypatch)
    cr = await store.update_cr(NO_SESSION, cr_id, status="needs_clarification")
    moved, done = await departments.mention(NO_SESSION, cr, [to(FINANCE)])
    assert moved.status == "awaiting_answers"
    assert [e.to_status for e in store.events if e.type == "status_changed"][-1] == (
        "awaiting_answers"
    )
    assert len(done) == 1
    again, _ = await departments.mention(NO_SESSION, moved, [to(FINANCE)])
    assert again.status == "awaiting_answers"  # moved once, not twice


async def test_no_stated_answer_once_approved_for_dev(
    store: Store, monkeypatch: pytest.MonkeyPatch
) -> None:
    cr_id = await understood(monkeypatch)
    await store.update_cr(NO_SESSION, cr_id, status="approved_for_dev")
    d1 = qid(store, cr_id, "comp.policy.by")
    with pytest.raises(Refused) as refused:
        await answers.answer(NO_SESSION, SOFIA, d1, AnswerIn(option_id="close"))
    assert refused.value.status == 409


async def test_the_timeline_names_the_department_and_the_question(
    store: Store, monkeypatch: pytest.MonkeyPatch
) -> None:
    cr_id = await understood(monkeypatch)
    d1 = qid(store, cr_id, "comp.policy.by")
    await departments.ask(NO_SESSION, SOFIA, d1, to(FINANCE))
    events = tabs.timeline(await load(NO_SESSION, store.crs[cr_id]))
    asked = events[0]
    assert (asked.type, asked.department, asked.question_label) == (
        "department_asked",
        DepartmentRef(id=DEPTS["Finance"].id, name="Finance"),
        "D1",
    )
    assert all(e.department is None for e in events[1:])


async def test_mentionable_is_the_owners_waiting_department_questions(
    store: Store, monkeypatch: pytest.MonkeyPatch
) -> None:
    cr_id = await understood(monkeypatch)
    bundle = await load(NO_SESSION, store.crs[cr_id])
    by_key = {q.key: q for q in bundle.questions}

    def flag(key: str, caller: uuid.UUID = SOFIA.id) -> bool:
        return question_out(bundle, by_key[key], caller).mentionable

    assert flag("comp.policy.by")  # proposed to Sofia, Finance's to decide
    assert not flag("comp.scope")  # her own question: no department
    assert not flag("comp.policy.by", LENA.id)  # only the owner mentions
    d1 = qid(store, cr_id, "comp.policy.by")
    await answers.answer(NO_SESSION, SOFIA, d1, AnswerIn(option_id="close"))
    bundle = await load(NO_SESSION, store.crs[cr_id])
    by_key = {q.key: q for q in bundle.questions}
    assert not flag("comp.policy.by")  # stated: the approval comes later


async def test_not_mentionable_when_the_owner_signs_off_for_it(
    store: Store, monkeypatch: pytest.MonkeyPatch
) -> None:
    store.people[0] = holding(SOFIA, "Finance")
    cr_id = await understood(monkeypatch)
    bundle = await load(NO_SESSION, store.crs[cr_id])
    d1 = next(q for q in bundle.questions if q.key == "comp.policy.by")
    assert not question_out(bundle, d1, SOFIA.id).mentionable  # hers to decide
