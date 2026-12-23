"""Each PROTOLAB model call keeps its own end time: ``derive`` stamps a result as its
call returns, a run's summed result ends with its last call, and the store writes
each ``agent_run.ended_at`` from it, not from the simulation's finish (SIM-0047)."""

import asyncio
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from pydantic import BaseModel

from core import llm
from core.agents.runtime.run import AgentSpec, Result
from core.agents.testing import scripted
from core.cr.prototype import derive, store_interim
from core.cr.prototype.matrix import summed
from core.cr.prototype.pipeline import Outcome
from core.db import session_scope
from core.db.cr_rows import RunResult
from core.db.repos import crs, profile

pytestmark = pytest.mark.anyio


class Reply(BaseModel):
    answer: str


SPEC = AgentSpec(name="probe", version="0", model="workhorse", output_schema=Reply)
LEDGER = derive._Ledger("t", "d", "frame", 1)  # pyright: ignore[reportPrivateUsage]


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


async def _staggered(monkeypatch: pytest.MonkeyPatch) -> list[RunResult]:
    """Two calls, the second returning later than the first."""
    waits = iter([0.0, 0.05])

    async def fake_run(*_args: Any, **_kwargs: Any) -> Result[Reply]:
        await asyncio.sleep(next(waits))
        return Result(Reply(answer="ok"), 1, llm.Meter())

    monkeypatch.setattr(derive, "run", fake_run)
    called = [
        await derive._call(SPEC, "p", "m", lambda _: None, LEDGER)  # pyright: ignore[reportPrivateUsage]
        for _ in range(2)
    ]
    return [c.result for c in called]


async def test_a_result_ends_when_its_call_returns(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    before = datetime.now(UTC)
    first, second = await _staggered(monkeypatch)
    assert first.ended_at is not None
    assert second.ended_at is not None
    assert before <= first.ended_at < second.ended_at <= datetime.now(UTC)
    assert summed([second, first]).ended_at == second.ended_at  # the run's last call
    assert summed([RunResult(outcome="ok")]).ended_at is None  # none: stamped on write


async def test_a_refused_then_retried_reply_stores_one_refusal(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The runtime's one retry reaches the row (``refusals``), with the call's
    purpose and run; a reply that held first stores none."""

    def no_maybe(output: Reply) -> str | None:
        return "not maybe" if output.answer == "maybe" else None

    replies = ['{"answer": "maybe"}', '{"answer": "yes"}', '{"answer": "yes"}']
    with scripted(monkeypatch, replies):
        retried = await derive._call(SPEC, "p", "m", no_maybe, LEDGER)  # pyright: ignore[reportPrivateUsage]
        held = await derive._call(SPEC, "p", "m", no_maybe, LEDGER)  # pyright: ignore[reportPrivateUsage]
    assert (retried.attempts, retried.result.refusals) == (2, 1)
    assert (retried.result.purpose, retried.result.run) == ("frame", 1)
    assert (held.result.refusals, held.result.tries) == (0, 1)


async def test_a_call_the_router_tried_three_times_stores_its_tries(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A provider error after the Router's retries: the row says how often it tried,
    though no reply came back to meter."""
    for name, value in llm.stand_in_env().items():
        monkeypatch.setenv(name, value)
    llm.router.cache_clear()
    real = llm.acompletion

    async def failing(alias: str, **kwargs: Any) -> Any:
        return await real(
            alias, **kwargs, mock_response="litellm.InternalServerError", num_retries=2
        )

    monkeypatch.setattr(llm, "acompletion", failing)
    try:
        failed = await derive._call(SPEC, "p", "m", lambda _: None, LEDGER)  # pyright: ignore[reportPrivateUsage]
    finally:
        llm.router.cache_clear()
    assert (failed.result.outcome, failed.result.tries) == ("error", 3)
    assert failed.result.refusals == 0
    assert summed([failed.result, RunResult(outcome="ok")]).tries == 3


@pytest.mark.integration
async def test_the_stored_rows_keep_each_results_end(engine_on: None) -> None:
    del engine_on
    async with session_scope() as session:
        org, _ = await profile.put_org(session, slug="k", name="Kestrel")
        project = await profile.create_project(session, name="Comp")
        owner = await profile.ensure_person(
            session, login="sofia", app_role="editor", seen=True
        )
        assert owner is not None
        cr = await crs.create_cr(
            session,
            org_id=org.id,
            project_id=project.id,
            owner_id=owner.id,
            title="Pay 8%",
            text="Pay 8% commission on closed deals.",
            status="in_business_review",
            idempotency_key=None,
        )
    start = datetime.now(UTC) - timedelta(minutes=27)
    ends = [start + timedelta(minutes=m) for m in (1, 4, 24)]  # frame, run 1, cases
    ledger = [
        (alias, start, RunResult(outcome="ok", ended_at=end))
        for alias, end in zip(
            ("workhorse", "workhorse", "crosscheck"), ends, strict=True
        )
    ]
    unstamped = ("evaluator", start, RunResult(outcome="ok"))
    async with session_scope() as session:
        await store_interim.ledger(
            session, cr, Outcome("ok", ledger=[*ledger, unstamped])
        )
    async with session_scope() as session:
        rows = await crs.list_runs(session, cr.id)
    by_model = {r.model: r.ended_at for r in rows}
    assert by_model["crosscheck"] == ends[2]
    assert {r.ended_at for r in rows if r.model == "workhorse"} == set(ends[:2])
    evaluator = by_model["evaluator"]
    assert evaluator is not None
    assert evaluator > ends[2]  # no end given: now
