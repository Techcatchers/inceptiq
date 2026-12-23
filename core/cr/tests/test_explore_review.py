"""The review's fixes to the explore stage (ADR 0007), with the repositories in memory:
a blocking question on a re-explore from business review reopens the wait, a sync that
can't be queued closes the run, a dispute while exploring waits for answers, the
understand stage passes its request on, and no code question reaches the Explorer's
card or the approval's count."""

import json
from datetime import UTC, datetime
from types import SimpleNamespace

import pytest

from core import queue
from core.agents.logiq.tests.cr1042 import REPLY, TEXT
from core.agents.testing import scripted
from core.cr import answers, explore, explore_read, intake, views
from core.cr.answers import Refused
from core.cr.asking import Draft
from core.cr.explore_map import explorer_card
from core.cr.explore_read import Reading
from core.cr.for_you import ApproveBehaviourCard
from core.cr.schemas import AnswerIn
from core.cr.tests.fixture import CR, DEPTS, EXAMPLE, KENJI, bundle, person, question
from core.cr.tests.fixture import SOFIA as OWNER
from core.cr.tests.store import Store
from core.cr.tests.test_explore_job import (
    NO_SESSION,
    ORG,
    PROJECT,
    SOFIA,
    TOMAS,
    anyio_backend,
    new_cr,
    store,
)
from core.cr.understand import understand
from core.db.cr_rows import NewQuestion, RunResult, SlotRow
from core.db.repos import connections
from core.db.rows import Project
from core.integrations import sync_queue

__all__ = ["anyio_backend", "store"]  # the job tests' fixtures

pytestmark = pytest.mark.anyio
RUI = person("rui", "Finance")
TRACE = "00-" + "1" * 32 + "-" + "2" * 16 + "-01"


def blocking_reading() -> Reading:
    draft = Draft(
        key="finance.credits.per_invoice",
        scope={},
        text="Per invoice or per deal?",
        detector="code_conflict",
        why="The code nets per invoice.",
        blocking=True,
        options=[{"id": "a", "text": "A", "rules": None, "consequence": None}],
        needs_authority=False,
    )
    return Reading(
        notes=[], drafts=[draft], run=(datetime.now(UTC), RunResult(outcome="ok"))
    )


def moves(store: Store, cr_id: str) -> list[str]:
    return [
        e.to_status or ""
        for e in store.events
        if e.cr_id == cr_id and e.type == "status_changed"
    ]


async def test_a_blocking_question_on_a_re_explore_reopens_business_review(
    store: Store, monkeypatch: pytest.MonkeyPatch
) -> None:
    cr_id = await new_cr(store, status="in_business_review")

    async def read(*_: object, **__: object) -> Reading:
        return blocking_reading()

    monkeypatch.setattr(explore_read, "read", read)
    await explore.explore(cr_id=cr_id)
    assert moves(store, cr_id) == ["needs_clarification", "awaiting_answers"]


async def test_a_sync_that_cant_be_queued_closes_the_run(
    store: Store, monkeypatch: pytest.MonkeyPatch
) -> None:
    cr_id = await new_cr(store)

    code = SimpleNamespace(enabled=True, health="ok", plugin_id="iq_code")

    async def listed(_s: object, project_id: object) -> list[object]:
        del project_id
        return [code]

    async def down(*_: object, **__: object) -> None:
        msg = "Redis is down"
        raise ConnectionError(msg)

    monkeypatch.setattr(connections, "list_connections", listed)

    def code_only(*_: object) -> bool:
        return True

    def scope(_row: object) -> list[str]:
        return ["acme/billing"]

    monkeypatch.setattr(sync_queue, "is_code", code_only)
    monkeypatch.setattr(sync_queue, "enqueue_syncs", down)
    monkeypatch.setattr(explore, "in_scope", scope)
    with pytest.raises(ConnectionError):
        await explore.explore(cr_id=cr_id)
    row = store.explorations[-1]
    assert (row.outcome, row.error_kind) == ("error", "ConnectionError")
    assert any(e.type == "run_failed" for e in store.events)


async def test_a_blocking_dispute_while_exploring_waits_for_answers(
    store: Store,
) -> None:
    store.people.append(RUI)
    cr_id = await new_cr(store, status="exploring")
    asked = await store.add_question(
        NO_SESSION,
        ORG,
        cr_id,
        NewQuestion(
            seq=1,
            key="finance.credits.per_invoice",
            scope={},
            text="Per invoice or per deal?",
            detector="code_conflict",
            why="x",
            blocking=True,
            options=[
                {"id": "a", "text": "A", "rules": None},
                {"id": "b", "text": "B", "rules": None},
            ],
            department_id=DEPTS["Finance"].id,
            routed_to=[TOMAS.id, RUI.id],
            routing_reason="finance.credits.* is the finance head's",
            status="asked",
        ),
    )
    await answers.answer(NO_SESSION, TOMAS, asked.id, AnswerIn(option_id="a"))
    assert store.crs[cr_id].status == "exploring"
    await answers.answer(NO_SESSION, RUI, asked.id, AnswerIn(option_id="b"))
    assert moves(store, cr_id)[-2:] == ["needs_clarification", "awaiting_answers"]
    assert store.questions[asked.id].status == "disputed"


async def test_understand_passes_its_request_on_to_explore(
    store: Store, monkeypatch: pytest.MonkeyPatch
) -> None:
    seen: list[tuple[str, object, object]] = []

    async def enqueue(job: object, *, key: str, **kwargs: object) -> bool:
        del job
        seen.append((key, kwargs.get("request_id"), kwargs.get("traceparent")))
        return True

    monkeypatch.setattr(queue, "enqueue", enqueue)
    project = Project(id=PROJECT, slug="comp", name="Comp")
    cr, _ = await intake.submit(NO_SESSION, ORG, project, SOFIA, TEXT, None)
    complete = json.dumps(REPLY | {"ambiguities": []})
    with scripted(monkeypatch, [complete]):
        await understand(cr_id=cr.id, request_id="req-1", traceparent=TRACE)
    assert store.crs[cr.id].status == "ready_to_explore"
    assert (f"explore:{cr.id}", "req-1", TRACE) in seen


def test_no_code_question_reaches_the_explorers_card_or_the_approval() -> None:
    author = question(
        7,
        "code.author_membership.3",
        "Engineering",
        "asked",
        text="Is Vendor Dev ours?",
    )
    behaviour = question(
        1, "comp.policy.by", "Finance", "confirmed", decision_id="D-0143"
    )
    found = bundle(questions=[behaviour, author])
    slots = [
        SlotRow(
            slot="change.to",
            state="filled",
            value="8%",
            label="stated",
            confidence=0.9,
            sources=[],
        )
    ]
    card = explorer_card(found, slots)
    assert "Vendor Dev" not in card.text
    assert "code.author_membership" not in card.text
    assert card.asked == frozenset({"comp.policy.by"})
    assert "comp.policy.by" in card.text
    review = bundle(
        cr=CR.model_copy(update={"status": "in_business_review"}),
        questions=[behaviour, author],
        examples=[EXAMPLE],
    )
    approve = next(
        c
        for c in views.for_you(review, OWNER.id).cards
        if isinstance(c, ApproveBehaviourCard)
    )
    assert (approve.decided, approve.total) == (1, 1)


async def test_free_text_on_an_author_question_is_refused(store: Store) -> None:
    store.people.append(KENJI)  # signs off for Engineering
    cr_id = await new_cr(store, status="in_business_review")
    asked = await store.add_question(
        NO_SESSION,
        ORG,
        cr_id,
        NewQuestion(
            seq=1,
            key="code.author_membership.3",
            scope={},
            text="Is Vendor Dev one of our people?",
            detector="unknown_author",
            why="x",
            blocking=False,
            options=[],
            department_id=DEPTS["Engineering"].id,
            routed_to=[KENJI.id],
            routing_reason="code.author_membership.* is Engineering's",
            status="asked",
        ),
    )
    with pytest.raises(Refused) as refused:
        await answers.answer(
            NO_SESSION, KENJI, asked.id, AnswerIn(other_text="a vendor")
        )
    assert refused.value.status == 422
