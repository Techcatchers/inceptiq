"""The explore job's moves with the repositories in memory (``store.Store``): on to
business review, a blocking question from the code, an unreadable repo, and the two
failure paths. The same stage against Postgres is ``test_explore.py``."""

import uuid
from datetime import UTC, datetime
from typing import cast

import pytest

from core import queue
from core.cr import explore, explore_map, explore_read
from core.cr.asking import Draft
from core.cr.bundle import load
from core.cr.explore_read import Reading
from core.cr.snapshot import System, systems
from core.cr.tests.fixture import dept_ids, person
from core.cr.tests.store import Store
from core.db import Session
from core.db.cr_rows import RunResult
from core.integrations.registry import Registry

pytestmark = pytest.mark.anyio
NO_SESSION = cast("Session", None)
ORG, PROJECT = uuid.uuid4(), uuid.uuid4()
SOFIA, TOMAS = person("sofia"), person("tomas", "Finance")
DONE = System(
    connection_id=uuid.uuid4(),
    system="toy",
    object="acme/billing",
    state="done",
    commit="a" * 40,
    error=None,
)


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


class _Registry:
    def manifests(self) -> list[object]:
        return []

    def line_url(self, *args: object) -> str | None:
        del args


@pytest.fixture
def store(monkeypatch: pytest.MonkeyPatch) -> Store:
    memory = Store(ORG, [SOFIA, TOMAS])
    memory.install(monkeypatch)
    explore_map.configure(cast("Registry", _Registry()))

    async def enqueue(job: object, *, key: str, **kwargs: object) -> bool:
        del job, kwargs
        memory.queued.append(key)
        return True

    async def done(exploration_id: int, *_: uuid.UUID) -> list[System]:
        del exploration_id
        return [DONE]

    monkeypatch.setattr(queue, "enqueue", enqueue)
    monkeypatch.setattr(explore_map, "wait", done)
    return memory


async def new_cr(store: Store, status: str = "ready_to_explore") -> str:
    cr = await store.create_cr(
        NO_SESSION,
        org_id=ORG,
        project_id=PROJECT,
        owner_id=SOFIA.id,
        title="Pay 8%",
        text="Pay 8% commission on closed deals, net of customer credits.",
        status=status,
        idempotency_key=None,
    )
    await store.update_cr(
        NO_SESSION,
        cr.id,
        change_type="logic_change",
        fingerprint="0" * 64,
        facts={"financial_reporting": {"value": True, "quote": "Pay 8% commission"}},
    )
    return cr.id


def moves(store: Store, cr_id: str) -> list[str]:
    return [
        e.to_status or ""
        for e in store.events
        if e.cr_id == cr_id and e.type == "status_changed"
    ]


async def test_an_unindexed_repo_is_failed_and_the_cr_goes_on_raised(
    store: Store,
) -> None:
    cr_id = await new_cr(store)
    assert await explore.enqueue(cr_id) is True
    assert store.queued == [f"explore:{cr_id}"]
    await explore.explore(cr_id=cr_id)
    assert moves(store, cr_id) == [
        "exploring",
        "impact_mapped",
        "risk_assessed",
        "in_business_review",
    ]
    row = store.explorations[-1]
    assert (row.outcome, row.impact) == ("ok", [])
    assert [s.state for s in systems(row)] == ["failed"]
    texts = [e.reason for e in store.events if e.type == "finding"]
    missing = f"I couldn't read acme/billing: {explore_map.MISSING}"  # ADR 0018 §4
    assert missing in texts
    assert store.risks[-1].level == "Very High"  # High, raised one step
    explored = next(e for e in store.events if e.type == "explored")
    assert (
        explored.data["text"]
        == "I explored 0 repos of 1: 0 files ranked, 0 functions chosen."
    )
    await explore.explore(cr_id=cr_id)  # again from business review: no move
    assert moves(store, cr_id)[-1] == "in_business_review"
    assert len(store.explorations) == 2


async def test_a_blocking_question_from_the_code_waits_for_its_answer(
    store: Store, monkeypatch: pytest.MonkeyPatch
) -> None:
    cr_id = await new_cr(store)
    await store.update_cr(
        NO_SESSION, cr_id, auto_route_departments=dept_ids(["Finance"])
    )
    draft = Draft(
        key="finance.credits.per_invoice",
        scope={},
        text="Per invoice or per deal?",
        detector="code_conflict",
        why="The code nets per invoice.",
        blocking=True,
        options=[{"id": "a", "text": "A", "rules": None, "consequence": None}],
        needs_authority=True,
        given_against={"code": {"ref": "acme/billing:x.py#f", "lines": [3]}},
    )
    started = datetime.now(UTC)

    async def read(*_: object, **__: object) -> Reading:
        return Reading(
            notes=[], drafts=[draft], run=(started, RunResult(outcome="ok")), sent=1
        )

    monkeypatch.setattr(explore_read, "read", read)
    await explore.explore(cr_id=cr_id)
    assert moves(store, cr_id) == [
        "exploring",
        "needs_clarification",
        "awaiting_answers",
    ]
    question = next(q for q in store.questions.values() if q.cr_id == cr_id)
    assert (question.status, question.routed_to) == ("asked", [TOMAS.id])
    # the explored event names it, so Conversation shows it there (CR-1060's D5)
    explored = next(e for e in store.events if e.type == "explored")
    assert explored.data["question_ids"] == [question.id]
    row = store.explorations[-1]
    assert (row.notes, row.agent_run_id) == ([], store.runs[-1].id)
    bundle = await load(NO_SESSION, store.crs[cr_id])
    out = next(iter(bundle.questions))
    assert out.given_against["code"] == draft.given_against["code"]


async def test_a_provider_error_records_the_run_and_fails_the_stage(
    store: Store, monkeypatch: pytest.MonkeyPatch
) -> None:
    cr_id = await new_cr(store)

    async def read(*_: object, **__: object) -> Reading:
        failed = RunResult(outcome="error", error_kind="TimeoutError")
        return Reading(run=(datetime.now(UTC), failed), failed="explorer:TimeoutError")

    monkeypatch.setattr(explore_read, "read", read)
    await explore.explore(cr_id=cr_id)
    assert store.crs[cr_id].status == "exploring"
    row = store.explorations[-1]
    assert (row.outcome, row.error_kind) == ("error", "explorer:TimeoutError")
    assert store.runs[-1].outcome == "error"
    failed = next(e for e in store.events if e.type == "run_failed")
    assert failed.data == {"error_kind": "explorer:TimeoutError", "stage": "explore"}


async def test_a_crash_fails_the_stage_and_is_raised(
    store: Store, monkeypatch: pytest.MonkeyPatch
) -> None:
    cr_id = await new_cr(store)

    async def broken(*_: object) -> object:
        msg = "boom"
        raise RuntimeError(msg)

    monkeypatch.setattr(explore_map, "map_impact", broken)
    with pytest.raises(RuntimeError, match="boom"):
        await explore.explore(cr_id=cr_id)
    assert (store.explorations[-1].outcome, store.crs[cr_id].status) == (
        "error",
        "exploring",
    )


async def test_outside_the_stage_nothing_happens(store: Store) -> None:
    cr_id = await new_cr(store, status="awaiting_answers")
    await explore.explore(
        cr_id=cr_id, traceparent="00-" + "1" * 32 + "-" + "2" * 16 + "-01"
    )
    assert store.explorations == []
    await explore.explore(cr_id="CR-9999")
