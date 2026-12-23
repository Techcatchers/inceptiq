"""The requester's answer for a department (ADR 0010 §3): ``stated``, in force for its
CR (fingerprint, behaviour), never reused by another, never a dispute; its department
is asked to approve once the request is clear; ``approved_for_dev`` waits on it."""

import pytest

from core.cr import answers, loop, simulate, tabs, views
from core.cr.answers import Refused
from core.cr.bundle import load
from core.cr.for_you import QuestionCard, WaitingCard
from core.cr.schemas import AnswerIn
from core.cr.tests.routing_world import (
    AISHA,
    LENA,
    NO_SESSION,
    PRIYA,
    SOFIA,
    TOMAS,
    make_store,
    qid,
    understood,
)
from core.cr.tests.store import Store
from core.lifecycle.machine import TransitionError
from core.logging import captured
from core.risk import routing

pytestmark = [
    pytest.mark.anyio,
    pytest.mark.usefixtures("asks_at_understand"),
]  # who is asked
PICKS = {
    "comp.policy.by": "close",
    "crm.deal.amendments": "amended",
    "finance.credits.reduce_basis": "applied",
    "comp.quota.threshold": "accelerator",
}


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


@pytest.fixture
def store(monkeypatch: pytest.MonkeyPatch) -> Store:
    return make_store(monkeypatch)


async def stated(store: Store, monkeypatch: pytest.MonkeyPatch) -> str:
    """A default CR where the requester answered every question herself."""
    cr_id = await understood(monkeypatch)
    for key, pick in PICKS.items():
        await answers.answer(
            NO_SESSION, SOFIA, qid(store, cr_id, key), AnswerIn(option_id=pick)
        )
    intent = qid(store, cr_id, "comp.scope")
    await answers.answer(NO_SESSION, SOFIA, intent, AnswerIn(option_id="change"))
    return cr_id


async def test_the_requesters_answer_is_stated_and_waits_for_clarity(
    store: Store, monkeypatch: pytest.MonkeyPatch
) -> None:
    cr_id = await understood(monkeypatch)
    d1 = qid(store, cr_id, "comp.policy.by")
    with captured() as logs:
        out = await answers.answer(NO_SESSION, SOFIA, d1, AnswerIn(option_id="close"))
    assert out.status == "stated"
    assert out.decision is not None
    assert out.decision.awaiting is not None
    assert (out.decision.awaiting.name, out.decision.by) == (
        "Finance",
        out.answers[0].person,
    )
    assert [p.id for p in out.routed_to] == [SOFIA.id]  # still in clarification
    assert "decision.stated" in [line["event"] for line in logs]
    changed = await answers.answer(NO_SESSION, SOFIA, d1, AnswerIn(option_id="booking"))
    assert changed.status == "stated"
    assert changed.decision is not None
    assert store.decisions[out.decision.id].status == "superseded"


async def test_once_clear_each_department_is_asked_to_approve(
    store: Store, monkeypatch: pytest.MonkeyPatch
) -> None:
    cr_id = await stated(store, monkeypatch)
    cr = store.crs[cr_id]
    assert cr.status == "ready_to_explore"
    routed = {q.key: (q.status, q.routed_to) for q in store.questions.values()}
    finance = [LENA.id, TOMAS.id, PRIYA.id]  # the whole department approves
    assert routed["comp.policy.by"] == ("stated", finance)
    assert routed["crm.deal.amendments"] == ("stated", [AISHA.id])
    assert routed["finance.credits.reduce_basis"] == ("stated", finance)
    assert routed["comp.scope"][0] == "confirmed"  # the requester's own question
    bundle = await load(NO_SESSION, cr)
    assert simulate.behaviour(bundle) is not None  # stated is in force here
    out = views.cr_out(bundle, SOFIA.id)
    assert [u.label for u in out.unapproved] == ["D1", "D2", "D3", "D4"]
    assert out.unapproved[0].asked[0].id == LENA.id
    lena = views.for_you(bundle, LENA.id).cards
    assert [c.question.label for c in lena if isinstance(c, QuestionCard)] == [
        "D1",
        "D3",
        "D4",
    ]
    waiting = next(
        c for c in views.for_you(bundle, SOFIA.id).cards if isinstance(c, WaitingCard)
    )
    assert {a.waiting_for for a in waiting.open} == {"approval"}
    d1 = qid(store, cr_id, "comp.policy.by")
    await answers.note(NO_SESSION, SOFIA, d1, None)  # a reminder to approve
    assert store.events[-1].type == "reminded"


async def test_approving_the_same_answer_keeps_the_fingerprint_another_moves_it(
    store: Store, monkeypatch: pytest.MonkeyPatch
) -> None:
    cr_id = await stated(store, monkeypatch)
    before = store.crs[cr_id].fingerprint
    d1, d4 = (qid(store, cr_id, k) for k in ("comp.policy.by", "comp.quota.threshold"))
    same = await answers.answer(NO_SESSION, LENA, d1, AnswerIn(option_id="close"))
    assert same.status == "confirmed"
    assert same.decision is not None
    assert same.decision.awaiting is None
    assert store.crs[cr_id].fingerprint == before
    other = await answers.answer(NO_SESSION, LENA, d4, AnswerIn(option_id="cap"))
    assert other.status == "confirmed"  # the department decides: no dispute
    assert store.crs[cr_id].fingerprint != before
    with pytest.raises(Refused) as decided:
        await answers.answer(NO_SESSION, SOFIA, d4, AnswerIn(option_id="accelerator"))
    assert decided.value.status == 409
    assert "Finance has already decided D4" in decided.value.detail


async def test_a_stated_decision_is_never_reused_by_another_cr(
    store: Store, monkeypatch: pytest.MonkeyPatch
) -> None:
    await stated(store, monkeypatch)
    known = [
        routing.Known(
            id=d.id, key=d.key, scope=d.scope, status=d.status, valid_until=None
        )
        for d in store.decisions.values()
    ]
    verdict, _ = routing.reuse("comp.policy.by", {}, known, store.clock)
    assert verdict != "reused"
    second = await understood(monkeypatch, text="Pay 9% on closed deals.")
    reused = [q for q in store.questions.values() if q.cr_id == second]
    assert all(q.status != "reused" for q in reused)


async def test_approved_for_dev_waits_on_every_stated_rule(
    store: Store, monkeypatch: pytest.MonkeyPatch
) -> None:
    cr_id = await stated(store, monkeypatch)
    cr = await store.update_cr(NO_SESSION, cr_id, status="awaiting_approvals")
    with captured() as logs, pytest.raises(TransitionError, match="hasn't approved"):
        await loop.move(NO_SESSION, cr, "approved_for_dev", actor="person:x")
    assert logs[-1]["outcome"] == "denied"
    for key, who in (
        ("comp.policy.by", LENA),
        ("crm.deal.amendments", AISHA),
        ("finance.credits.reduce_basis", TOMAS),
        ("comp.quota.threshold", LENA),
    ):
        await answers.answer(
            NO_SESSION, who, qid(store, cr_id, key), AnswerIn(option_id=PICKS[key])
        )
    cr = await store.update_cr(NO_SESSION, cr_id, status="awaiting_approvals")
    moved = await loop.move(NO_SESSION, cr, "approved_for_dev", actor="person:x")
    assert moved.status == "approved_for_dev"


async def test_people_says_who_was_suggested_asked_and_approves(
    store: Store, monkeypatch: pytest.MonkeyPatch
) -> None:
    cr_id = await understood(monkeypatch)
    d1 = qid(store, cr_id, "comp.policy.by")
    await answers.answer(NO_SESSION, SOFIA, d1, AnswerIn(option_id="close"))
    reasons = {
        p.department.name: (p.raci, p.reason)
        for p in tabs.people(await load(NO_SESSION, store.crs[cr_id]))
        if p.department
    }
    assert reasons["Sales Ops"] == ("not_involved", "Suggested for D2; not asked")
    assert reasons["Finance"] == (
        "consulted",
        "Approves D1, stated by the requester",
    )
