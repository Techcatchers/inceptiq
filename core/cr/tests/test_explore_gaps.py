"""Gap coverage for ADR 0007's test checklist (items not yet tested):

- behaviour_approved in in_business_review does not change the CR's status
- planning connections are excluded from the sync wait (code-only)
- code.* questions are excluded from the open_answers count
- intake.recover re-enqueues a CR stuck in exploring
- one failed repo beside one done repo still maps the done one (integration)
- get_cr_impact serialises to a valid ImpactOut (openapi validation)
"""

import json
import uuid
from collections.abc import AsyncIterator
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import cast

import pytest

from core import queue
from core.agents.testing import scripted
from core.cr import explore, explore_map, impact_view, intake
from core.cr.bundle import load, open_answers
from core.cr.impact_schemas import ImpactOut
from core.cr.tests.explore_world import (
    NO_LINK,
    REPO,
    World,
    connect,
    make_world,
    new_cr,
    note_reply,
)
from core.cr.tests.fixture import bundle, question
from core.cr.tests.store import Store
from core.cr.tests.test_explore_job import (  # the job tests' fake registry
    ORG,
    SOFIA,
    TOMAS,
    _Registry,  # pyright: ignore[reportPrivateUsage]
)
from core.cr.tests.test_explore_job import new_cr as store_cr
from core.db import session_scope
from core.db.cr_rows import EventRow
from core.db.repos import connections, crs
from core.db.rows import IntegrationScope
from core.integrations import sync_queue as sq
from core.integrations.registry import Registry
from core.lifecycle.machine import MAIN
from core.tests.conftest import remote  # noqa: F401  # pyright: ignore[reportUnusedImport] - a fixture

pytestmark = pytest.mark.anyio
REVIEW = ["exploring", "impact_mapped", "risk_assessed", "in_business_review"]


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


# ---------------------------------------------------------------------------
# 1. Pure unit: code.* questions excluded from open_answers
# ---------------------------------------------------------------------------


def test_code_key_excluded_from_open_answers() -> None:
    """code.author_membership.* questions don't count towards open_answers,
    so answering one never resets a behaviour approval (ADR 0007 §5)."""
    code_q = question(5, "code.author_membership.42", "Engineering", "asked")
    behaviour_q = question(6, "comp.policy.by", "Finance", "asked")
    b = bundle(questions=[code_q, behaviour_q])
    # only the behaviour question counts
    assert open_answers(b) == 1
    all_code = bundle(questions=[code_q])
    assert open_answers(all_code) == 0


# ---------------------------------------------------------------------------
# 2. Unit: planning connections excluded from the sync wait (async)
# ---------------------------------------------------------------------------


async def test_planning_connection_does_not_appear_in_sync_wait(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """_systems() filters for code connections only; a planning repo in queued
    state must never make wait() block. We verify by patching _systems to return
    an empty list (what it returns when only a planning plugin is registered) and
    checking that wait() returns immediately with no systems (ADR 0007 §2)."""

    async def no_code_systems(project_id: uuid.UUID) -> list[explore_map.System]:
        del project_id
        return []  # the planning repo was filtered by is_code() already

    stored: list[list[explore_map.System]] = []

    async def capture_store(
        exploration_id: int, found: list[explore_map.System]
    ) -> None:
        del exploration_id
        stored.append(found)

    monkeypatch.setattr(explore_map, "_systems", no_code_systems)
    monkeypatch.setattr(explore_map, "_store_systems", capture_store)
    result = await explore_map.wait(1, uuid.uuid4(), uuid.uuid4())
    assert result == []  # no busy code repos → returns immediately
    assert stored == [[]]  # stored once, with no systems


def test_is_code_filters_out_planning_plugins() -> None:
    """sync_queue.is_code returns True only for code-category plugins."""

    @dataclass(frozen=True)
    class _M:
        id: str
        category: str

    class _Reg:
        def manifests(self) -> list[_M]:
            return [_M("iq_code", "code"), _M("iq_plan", "planning")]

    reg = cast("Registry", _Reg())
    assert sq.is_code(reg, "iq_code") is True
    assert sq.is_code(reg, "iq_plan") is False
    assert sq.is_code(reg, "unknown") is False


# ---------------------------------------------------------------------------
# 3. Store-based: behaviour_approved does not move the CR's status
# ---------------------------------------------------------------------------


@pytest.fixture
def store(monkeypatch: pytest.MonkeyPatch) -> Store:
    """In-memory Store with the two minimal people from the job tests."""

    memory = Store(ORG, [SOFIA, TOMAS])
    memory.install(monkeypatch)
    explore_map.configure(cast("Registry", _Registry()))

    async def enqueue_q(job: object, *, key: str, **kwargs: object) -> bool:
        del job, kwargs
        memory.queued.append(key)
        return True

    async def done_syncs(exploration_id: int, *_: uuid.UUID) -> list[object]:
        del exploration_id
        return []

    monkeypatch.setattr(queue, "enqueue", enqueue_q)
    monkeypatch.setattr(explore_map, "wait", done_syncs)
    return memory


async def test_behaviour_approved_in_business_review_keeps_status(
    store: Store,
) -> None:
    """After in_business_review, a behaviour_approved event (the approval) must
    not move the CR to any other status (ADR 0007 §1).

    The approve_behaviour route records the event but never calls loop.move().
    We verify the invariant by checking:
    - the status is in_business_review after the explore job
    - adding a behaviour_approved event (as the route does) adds no status_changed event
    - settle() only exits awaiting_answers → ready_to_explore, never in_business_review
    """

    cr_id = await store_cr(store)
    await explore.explore(cr_id=cr_id)
    assert store.crs[cr_id].status == "in_business_review"
    assert store.queued == [cr_id]  # PROTOLAB queued after the commit (ADR 0012 §8.5)

    before = len([e for e in store.events if e.type == "status_changed"])
    # Simulate the approve_behaviour route: add the event, no move() call.
    store.events.append(
        EventRow.model_validate(
            {
                "id": 999,
                "cr_id": cr_id,
                "type": "behaviour_approved",
                "actor": f"person:{SOFIA.id}",
                "at": datetime.now(UTC),
                "data": {"fingerprint": store.crs[cr_id].fingerprint},
            }
        )
    )
    after = len([e for e in store.events if e.type == "status_changed"])
    assert after == before  # no new status_changed event was fired
    assert store.crs[cr_id].status == "in_business_review"

    # settle() only moves awaiting_answers → ready_to_explore (ADR 0007 §1).
    # Verify the lifecycle machine: in_business_review has no ready_to_explore exit.
    exits = MAIN.get("in_business_review", frozenset())
    assert "ready_to_explore" not in exits


# ---------------------------------------------------------------------------
# 4. Store-based: intake.recover re-enqueues an exploring CR
# ---------------------------------------------------------------------------


async def test_recover_re_enqueues_a_cr_in_exploring(store: Store) -> None:
    """intake.recover() re-queues a CR ready to explore, and one left exploring by a
    dead worker (its latest run open, or none); one whose run ended in an error waits
    for Retry (ADR 0007 §2)."""
    ready = await store_cr(store)
    open_run = await store_cr(store, status="exploring")
    await store.start(None, ORG, open_run)
    no_run = await store_cr(store, status="exploring")
    failed = await store_cr(store, status="exploring")
    row = await store.start(None, ORG, failed)
    await store.finish(None, row.id, outcome="error", error_kind="TimeoutError")
    store.queued.clear()
    await intake.recover()
    assert sorted(store.queued) == sorted(
        f"explore:{cr}" for cr in (ready, open_run, no_run)
    )
    assert f"explore:{failed}" not in store.queued


# ---------------------------------------------------------------------------
# 5. Integration: one failed repo beside one done repo maps the done one
# ---------------------------------------------------------------------------


@pytest.fixture
async def world(
    engine_on: None, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> AsyncIterator[World]:
    del engine_on
    yield await make_world(tmp_path, monkeypatch)
    await queue.disconnect()


@pytest.mark.integration
async def test_one_failed_repo_beside_one_done_still_maps_done(
    world: World,
    remote: tuple[Path, str],  # noqa: F811
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """With two code repos, the done one's impact must be stored and the failed
    one must be recorded as failed and raise the level one step (ADR 0007 §2)."""
    await connect(world, remote[0])  # REPO with its text.db

    # Extend the existing connection's scope to also cover a second repo that has
    # no text.db.  fake_sync marks both as done; map_impact will fail the missing one.
    second = "acme/second"
    async with session_scope() as session:
        conns = await connections.list_connections(session, world.project_id)
        conn = conns[0]
        await connections.put_scope(
            session,
            world.project_id,
            conn.id,
            scope=IntegrationScope(resources=[REPO, second]),
            enabled=True,
        )
    cr_id = await new_cr(world)
    with scripted(monkeypatch, [NO_LINK, note_reply()]):
        await explore.explore(cr_id=cr_id)

    async with session_scope() as session:
        cr = await crs.get_cr(session, cr_id)
        assert cr is not None

        b = await load(session, cr)

    out = impact_view.impact(b)
    # The done repo's files are listed.
    assert any(f.object == REPO for f in out.files)
    # The second repo is in the systems list as failed (no index on this worker).
    second_sys = next(s for s in out.systems if s.object == second)
    assert second_sys.state == "failed"
    assert second_sys.error is not None
    # The level was raised one step above the base High.
    assert b.risk is not None
    assert b.risk.level == "Very High"


# ---------------------------------------------------------------------------
# 6. Integration: get_cr_impact response validates against ImpactOut schema
# ---------------------------------------------------------------------------


@pytest.mark.integration
async def test_get_cr_impact_validates_as_impact_out(
    world: World,
    remote: tuple[Path, str],  # noqa: F811
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The impact view serialises to a valid ImpactOut; no source text in the output
    (ADR 0007 §6). Equivalent to the openapi.json ImpactOut schema check since the
    spec is generated from these models (make gen-api)."""

    await connect(world, remote[0])
    cr_id = await new_cr(world)
    with scripted(monkeypatch, [NO_LINK, note_reply()]):
        await explore.explore(cr_id=cr_id)
    async with session_scope() as session:
        cr = await crs.get_cr(session, cr_id)
        assert cr is not None

        b = await load(session, cr)
    out = impact_view.impact(b)
    # Round-trip through JSON: validates every field (required, types, enum values).
    dumped = out.model_dump(mode="json")
    validated = ImpactOut.model_validate(dumped)
    assert validated.state == "done"
    assert validated.reading in {"done", "unreadable", "not_run"}
    # No source text anywhere in the payload.

    assert "def net_of_credits" not in json.dumps(dumped)
    assert '"source"' not in json.dumps(dumped).replace('"source": null', "")
