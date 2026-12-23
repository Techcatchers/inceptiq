"""The CR loop's decisions with the repositories in memory (``store.Store``) and a
scripted model: LOGIQ's run, answers, disputes and their resolution, the move to
``ready_to_explore`` and back, and every refusal. No database, no network.

The CR here sends questions straight to every department (ADR 0010 §4), so its rule
questions route as before; requester-first routing is ``test_requester_first.py``."""

import asyncio
import json
import uuid
from typing import cast

import pytest

from core import queue
from core.agents.logiq.schemas import ClarifierOutput
from core.agents.logiq.tests.cr1042 import JSON, REPLY, TEXT
from core.agents.testing import scripted
from core.cr import answers, intake, loop, views
from core.cr import understand as understand_module
from core.cr.answers import Refused
from core.cr.bundle import evidence, load
from core.cr.for_you import NoSignOffCard
from core.cr.schemas import AnswerIn
from core.cr.tests.fixture import DEPTS, NAMES, dept_ids, person
from core.cr.tests.store import Store
from core.cr.understand import NOT_A_CHANGE, finding_text, understand
from core.db import Session
from core.db.cr_rows import ExampleRow, NewDecision
from core.db.rows import Project
from core.logging import captured
from synthetic import cr1042

pytestmark = [
    pytest.mark.anyio,
    pytest.mark.usefixtures("asks_at_understand"),
]  # who is asked
NO_SESSION = cast("Session", None)
"""The store ignores sessions."""
ORG = uuid.uuid4()
PROJECT = Project(id=uuid.uuid4(), slug="comp", name="Comp")
SOFIA, LENA, AISHA, RUI = (
    person("sofia"),
    person("lena", "Finance"),
    person("aisha", "Sales Ops"),
    person("rui", "Sales Ops"),
)
TOMAS = person("tomas", "Finance")
PARSED = ClarifierOutput.model_validate(REPLY)


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


@pytest.fixture
def store(monkeypatch: pytest.MonkeyPatch) -> Store:
    memory = Store(ORG, [SOFIA, LENA, AISHA, RUI, TOMAS])
    memory.examples = [
        ExampleRow.model_validate(e | {"project_id": str(PROJECT.id)})
        for e in cr1042.examples()
    ]
    memory.install(monkeypatch)
    queued: list[str] = []

    async def enqueue(job: object, *, key: str, **kwargs: object) -> bool:
        del job, kwargs
        queued.append(key)
        return True

    monkeypatch.setattr(queue, "enqueue", enqueue)
    memory.queued = queued
    return memory


async def submitted(store: Store) -> str:
    await store.add_decision(
        NO_SESSION,
        ORG,
        NewDecision(
            key="finance.credits.reduce_basis",
            scope={},
            value="Customer credits reduce the basis",
            department_id=DEPTS["Finance"].id,
            decided_by=None,
            rules={"credits": "applied_and_tagged"},
            cr_id="CR-0991",
        ),
        decision_id="D-0142",
    )
    cr, created = await intake.submit(
        NO_SESSION,
        ORG,
        PROJECT,
        SOFIA,
        TEXT,
        "k-1",
        auto_route_departments=dept_ids(NAMES),
    )
    again, twice = await intake.submit(NO_SESSION, ORG, PROJECT, SOFIA, TEXT, "k-1")
    assert (created, twice, again.id) == (True, False, cr.id)
    return cr.id


async def understood(
    store: Store, monkeypatch: pytest.MonkeyPatch, reply: str = JSON
) -> str:
    cr_id = await submitted(store)
    with scripted(monkeypatch, [reply]):
        await understand(cr_id=cr_id)
    return cr_id


def qid(store: Store, key: str) -> str:
    return next(q.id for q in store.questions.values() if q.key == key)


async def test_logiq_routes_reuses_and_waits_with_nothing_priced_at_ask_time(
    store: Store, monkeypatch: pytest.MonkeyPatch
) -> None:
    cr_id = await understood(store, monkeypatch)
    cr = store.crs[cr_id]
    assert (cr.status, cr.change_type, cr.card_version) == (
        "awaiting_answers",
        "logic_change",
        1,
    )
    statuses = {q.key: (q.status, len(q.routed_to)) for q in store.questions.values()}
    assert statuses == {
        "comp.policy.by": ("asked", 2),  # all of Finance: Lena and Tomas
        "crm.deal.amendments": ("asked", 2),
        "finance.credits.reduce_basis": ("reused", 2),
        "comp.quota.threshold": ("asked", 2),
    }
    stored = store.questions[qid(store, "comp.policy.by")].options
    assert stored == [  # LOGIQ 0.10.0: no engine rule, so the engine prices nothing
        {
            "id": "close",
            "text": "The close date",
            "detail": None,
            "rules": None,
            "consequence": None,
        },
        {
            "id": "booking",
            "text": "The booking date",
            "detail": None,
            "rules": None,
            "consequence": None,
        },
    ]
    assert store.risks[-1].level == "High"
    assert store.runs[-1].outcome == "ok"
    assert store.slots[cr_id][0].label == "stated"
    bundle = await load(NO_SESSION, cr)
    assert views.for_you(bundle, AISHA.id).cards[0].kind == "question"


async def test_answers_settle_dispute_reopen_and_resolve(
    store: Store, monkeypatch: pytest.MonkeyPatch
) -> None:
    cr_id = await understood(store, monkeypatch)
    d1, d2, d4 = (
        qid(store, k)
        for k in ("comp.policy.by", "crm.deal.amendments", "comp.quota.threshold")
    )
    one = await answers.answer(NO_SESSION, LENA, d1, AnswerIn(option_id="close"))
    assert (one.status, one.decision and one.decision.value) == (
        "confirmed",
        "The close date",
    )
    await answers.answer(
        NO_SESSION, LENA, d4, AnswerIn(other_text="An accelerator of 1.5x above 100%")
    )
    await answers.answer(NO_SESSION, AISHA, d2, AnswerIn(option_id="amended"))
    assert store.crs[cr_id].status == "ready_to_explore"
    disputed = await answers.answer(NO_SESSION, RUI, d2, AnswerIn(option_id="original"))
    assert disputed.status == "disputed"
    assert store.crs[cr_id].status == "awaiting_answers"
    assert any(e.reason == "D2 is disputed" for e in store.events)
    with pytest.raises(Refused) as not_owner:
        await answers.resolve(NO_SESSION, LENA, d2, AnswerIn(option_id="amended"))
    assert not_owner.value.status == 403
    resolved = await answers.resolve(
        NO_SESSION, SOFIA, d2, AnswerIn(option_id="amended")
    )
    assert resolved.status == "confirmed"
    assert store.crs[cr_id].status == "ready_to_explore"
    superseded = [d for d in store.decisions.values() if d.status == "superseded"]
    assert [d.key for d in superseded] == ["crm.deal.amendments"]
    with pytest.raises(Refused) as not_disputed:
        await answers.resolve(NO_SESSION, SOFIA, d2, AnswerIn(option_id="amended"))
    assert not_disputed.value.status == 409


async def test_refusals(store: Store, monkeypatch: pytest.MonkeyPatch) -> None:
    await understood(store, monkeypatch)
    d1, d3 = qid(store, "comp.policy.by"), qid(store, "finance.credits.reduce_basis")
    cases = [
        (AISHA, d1, AnswerIn(option_id="close"), 403),
        (LENA, d1, AnswerIn(option_id="nope"), 422),
        (LENA, "Q-9999-01", AnswerIn(option_id="close"), 404),
        (TOMAS, d3, AnswerIn(option_id="applied"), 409),  # reused: never asked
    ]
    for who, question, body, status in cases:
        with pytest.raises(Refused) as refused:
            await answers.answer(NO_SESSION, who, question, body)
        assert refused.value.status == status
    await answers.note(NO_SESSION, LENA, d1, "Ask Finance")
    await answers.note(NO_SESSION, SOFIA, d1, None)
    assert [e.type for e in store.events[-2:]] == ["reroute_suggested", "reminded"]
    await answers.answer(NO_SESSION, LENA, d1, AnswerIn(option_id="close"))
    with pytest.raises(Refused) as answered:
        await answers.note(NO_SESSION, SOFIA, d1, None)
    assert answered.value.status == 409


async def test_a_failed_run_then_a_retry(
    store: Store, monkeypatch: pytest.MonkeyPatch
) -> None:
    cr_id = await submitted(store)

    def down() -> str:
        msg = "provider down"
        raise TimeoutError(msg)

    with scripted(monkeypatch, [down]):
        await understand(cr_id=cr_id)
    assert (store.crs[cr_id].status, store.runs[-1].error_kind) == (
        "understanding",
        "TimeoutError",
    )
    assert store.events[-1].type == "run_failed"
    bundle = await load(NO_SESSION, store.crs[cr_id])
    assert views.cr_out(bundle, SOFIA.id).run.state == "failed"
    await understand(cr_id=cr_id)  # no run requested: nothing happens
    await intake.request_run(NO_SESSION, store.crs[cr_id])
    await intake.recover()
    assert store.queued == [f"understand:{cr_id}"]
    with scripted(monkeypatch, [JSON]):
        await understand(cr_id=cr_id)
    assert store.crs[cr_id].status == "awaiting_answers"


async def test_two_schema_failures_need_clarification(
    store: Store, monkeypatch: pytest.MonkeyPatch
) -> None:
    cr_id = await submitted(store)
    with scripted(monkeypatch, ["{}", "[]"]):
        await understand(cr_id=cr_id)
    assert (store.crs[cr_id].status, store.runs[-1].outcome) == (
        "needs_clarification",
        "schema_invalid",
    )


@pytest.mark.parametrize(
    ("change", "status"),
    [
        ({"ambiguities": []}, "ready_to_explore"),
        ({"change_type": "unknown", "ambiguities": []}, "needs_clarification"),
        ({"change_type_confidence": 0.2, "ambiguities": []}, "needs_clarification"),
    ],
    ids=["complete", "unknown", "unsure"],
)
async def test_what_logiq_cant_tell_stops_the_cr(
    store: Store,
    monkeypatch: pytest.MonkeyPatch,
    change: dict[str, object],
    status: str,
) -> None:
    cr_id = await understood(store, monkeypatch, json.dumps(REPLY | change))
    assert store.crs[cr_id].status == status


async def test_a_request_that_asks_for_no_change_is_rejected_asking_nothing(
    store: Store, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The user, 25 Nov (CR-1070, "List all models and formulas"): no change request,
    so LOGIQ's reading closes it as rejected with code's words; no question is asked,
    even one the reply still carries, and nothing is explored."""
    cr_id = await understood(
        store, monkeypatch, json.dumps(REPLY | {"change_type": "not_a_change"})
    )
    assert store.crs[cr_id].status == "rejected"
    assert [q for q in store.questions.values() if q.cr_id == cr_id] == []
    moved = [e for e in store.events if e.to_status == "rejected"]
    assert [e.reason for e in moved] == [NOT_A_CHANGE]
    found = [e for e in store.events if e.type == "finding"]
    assert found[-1].data["text"] == NOT_A_CHANGE


async def test_a_role_nobody_holds_asks_nobody(
    store: Store, monkeypatch: pytest.MonkeyPatch
) -> None:
    store.people = [SOFIA, LENA, TOMAS]  # no sales-ops lead
    store.settings["authority_roles"] = {
        "comp.*": "Finance",
        "crm.deal.*": "Sales Ops",
    }
    cr_id = await understood(store, monkeypatch)
    amendments = store.questions[qid(store, "crm.deal.amendments")]
    assert (amendments.status, amendments.routed_to) == ("routed", [])
    credits = store.questions[qid(store, "finance.credits.reduce_basis")]
    assert credits.status == "reused"  # D-0142, whoever would have answered
    bundle = await load(NO_SESSION, store.crs[cr_id])
    kinds = [c.kind for c in views.for_you(bundle, SOFIA.id).cards]
    assert "no_sign_off" in kinds


async def test_a_dispute_disputes_the_decision_until_resolved(
    store: Store, monkeypatch: pytest.MonkeyPatch
) -> None:
    cr_id = await understood(store, monkeypatch)
    d2 = qid(store, "crm.deal.amendments")
    first = await answers.answer(NO_SESSION, AISHA, d2, AnswerIn(option_id="amended"))
    assert first.decision is not None
    before = store.crs[cr_id].fingerprint
    await answers.answer(NO_SESSION, RUI, d2, AnswerIn(option_id="original"))
    assert store.decisions[first.decision.id].status == "disputed"
    assert store.crs[cr_id].fingerprint != before  # out of the fingerprint
    await answers.resolve(NO_SESSION, SOFIA, d2, AnswerIn(option_id="original"))
    assert store.decisions[first.decision.id].status == "superseded"


async def test_assigning_a_role_lets_the_owner_reroute(
    store: Store, monkeypatch: pytest.MonkeyPatch
) -> None:
    store.people = [SOFIA, LENA, TOMAS]
    cr_id = await understood(store, monkeypatch)
    d2 = qid(store, "crm.deal.amendments")
    assert store.questions[d2].status == "routed"
    bundle = await load(NO_SESSION, store.crs[cr_id])
    cards = views.for_you(bundle, SOFIA.id).cards
    assign = [c for c in cards if isinstance(c, NoSignOffCard)]
    assert [(c.department.name, c.question_labels) for c in assign] == [
        ("Sales Ops", ["D2"])
    ]
    store.people.append(AISHA)
    await loop.reroute(NO_SESSION, store.crs[cr_id], actor="person:x")
    assert (store.questions[d2].status, store.questions[d2].routed_to) == (
        "asked",
        [AISHA.id],
    )


async def test_the_cap_holds_questions_until_there_is_room(
    store: Store, monkeypatch: pytest.MonkeyPatch
) -> None:
    first_gap = PARSED.ambiguities[0].model_dump(mode="json")
    many = [first_gap | {"key": f"comp.policy.rule_{n}"} for n in range(7)]
    cr_id = await understood(
        store, monkeypatch, json.dumps(REPLY | {"ambiguities": many})
    )
    waiting = sorted(q.status for q in store.questions.values())
    assert waiting == ["asked"] * 5 + ["routed"] * 2
    first = next(q for q in store.questions.values() if q.status == "asked")
    await answers.answer(NO_SESSION, LENA, first.id, AnswerIn(option_id="close"))
    assert sorted(q.status for q in store.questions.values()).count("asked") == 5
    assert store.crs[cr_id].status == "awaiting_answers"


async def test_the_run_is_traced_and_its_logs_bound(
    store: Store, monkeypatch: pytest.MonkeyPatch
) -> None:
    cr_id = await submitted(store)
    parent = f"00-{'a' * 32}-{'b' * 16}-01"
    with scripted(monkeypatch, [JSON]), captured() as logs:
        await understand(cr_id=cr_id, request_id="req-1", traceparent=parent)
    assert store.runs[-1].trace_id == "a" * 32
    finished = next(line for line in logs if line["event"] == "agent.run_finished")
    assert (finished["cr_id"], finished["request_id"]) == (cr_id, "req-1")
    assert finished["run_id"] == str(store.runs[-1].id)


async def test_a_made_up_figure_gets_the_one_retry(
    store: Store, monkeypatch: pytest.MonkeyPatch
) -> None:
    figured = json.dumps(REPLY | {"understood": "DL-4471 pays $18,000."})
    cr_id = await submitted(store)
    with scripted(monkeypatch, [figured, JSON]) as calls:
        await understand(cr_id=cr_id)
    assert store.runs[-1].outcome == "ok"
    assert "18,000" in str(calls[1]["messages"])
    again = await intake.submit(NO_SESSION, ORG, PROJECT, SOFIA, TEXT + " ", None)
    with scripted(monkeypatch, [figured, figured]):
        await understand(cr_id=again[0].id)
    assert store.runs[-1].outcome == "schema_invalid"


async def test_a_cancelled_apply_is_a_failed_run(
    store: Store, monkeypatch: pytest.MonkeyPatch
) -> None:
    cr_id = await submitted(store)

    async def cancelled(*_args: object) -> None:
        raise asyncio.CancelledError

    monkeypatch.setattr(understand_module, "_apply", cancelled)
    with scripted(monkeypatch, [JSON]), pytest.raises(asyncio.CancelledError):
        await understand(cr_id=cr_id)
    assert (store.runs[-1].outcome, store.runs[-1].error_kind) == ("error", "cancelled")


async def test_only_the_routed_say_not_mine_and_only_the_owner_reminds(
    store: Store, monkeypatch: pytest.MonkeyPatch
) -> None:
    await understood(store, monkeypatch)
    d1 = qid(store, "comp.policy.by")
    for who, text in ((AISHA, "Ask Finance"), (LENA, None)):
        with pytest.raises(Refused) as refused:
            await answers.note(NO_SESSION, who, d1, text)
        assert refused.value.status == 403


async def test_org_thresholds_score_open_answers(
    store: Store, monkeypatch: pytest.MonkeyPatch
) -> None:
    store.settings["risk_thresholds"] = {"open_answers": [0, 0, 1, 2]}
    cr_id = await understood(store, monkeypatch)
    bundle = await load(NO_SESSION, store.crs[cr_id])
    assert evidence(bundle).open_answer_bounds == (0, 0, 1, 2)
    assert store.risks[-1].likelihood == 5  # 3 open answers is past every bound


def test_logiqs_finding_counts_in_words() -> None:
    one = PARSED.model_copy(update={"ambiguities": PARSED.ambiguities[:1]})
    assert finding_text(one, 1) == (
        "1 phrase can be read more than one way. I asked 1 question."
    )
