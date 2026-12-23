"""QA for ``RunResult.ended_at`` (SIM-0047): each model call's ``agent_run`` row ends when
its call returned, never at the simulation's (or the explore job's) finish. The model
is scripted (no paid call) and each call is staggered on a frozen clock, in an explicit
order, so every call ends at a known, different moment."""

import asyncio
import itertools
from collections.abc import Generator
from contextlib import contextmanager
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from typing import Any, cast

import pytest
import time_machine

from core import llm
from core.agents.protolab import agent
from core.agents.protolab.schemas import Frame
from core.agents.protolab.tests.world import INPUTS, TO_BE, frame_dict, logic
from core.agents.testing import scripted, scripted_by_alias
from core.cr import explore, explore_read, rederive_spend
from core.cr.explore_read import Reading
from core.cr.prototype import derive
from core.cr.prototype.inputs import Read
from core.cr.prototype.pipeline import derive_runs, simulate_inputs
from core.cr.tests.store import Store
from core.cr.tests.test_explore_job import new_cr, store
from core.cr.tests.test_explore_read import explorer_json, read
from core.cr.tests.test_explore_units import DONE, impact, symbol
from core.cr.tests.test_prototype_pipeline import FakeSandbox, replies
from core.cr.tests.test_two_runs import scripted as scripted_two
from core.cr.tests.test_two_runs import two_replies
from core.db.cr_rows import RunResult

__all__ = ["store"]  # fixture
pytestmark = pytest.mark.anyio
STEP = 3600.0
"""The clock each call moves on: the n-th call to return reads ``STEP * n`` seconds
past the start, on a frozen clock (``time_machine``), so every call ends at a known,
different moment however loaded the machine is."""
SLACK = timedelta(0)
"""A result is built right after its call returns, on the clock its call set."""
BASE = datetime(2026, 11, 25, 9, tzinfo=UTC)
GATE_S = 10.0
"""How long a call waits for the calls before it to build their results: past it the
gate is wrong (a reply retried inside the runtime has one result for two calls)."""


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


@dataclass
class Calls:
    ends: list[datetime] = field(default_factory=list[datetime])


@contextmanager
def staggered(monkeypatch: pytest.MonkeyPatch) -> Generator[Calls]:
    """Wrap the scripted model on a frozen clock, in an explicit order: the n-th call to
    arrive waits until the calls before it have built their results, then moves the
    clock to ``STEP * n`` past ``BASE`` and returns. No other call moves the clock
    between a call's return and its result (``derive._result``,
    ``explore_read._result``), so each result reads its own call's end; asyncio's
    sleeps run on the monotonic clock, which time_machine leaves alone."""
    inner = llm.acompletion
    order = itertools.count(1)
    calls = Calls()
    built = 0
    changed = asyncio.Condition()

    def counted(real: Any) -> Any:
        def wrapper(*args: Any, **kwargs: Any) -> Any:
            nonlocal built
            got = real(*args, **kwargs)
            built += 1
            asyncio.get_running_loop().create_task(_notify())
            return got

        return wrapper

    async def _notify() -> None:
        async with changed:
            changed.notify_all()

    with time_machine.travel(BASE, tick=False) as clock:

        async def slow(alias: str, **kwargs: Any) -> Any:
            n = next(order)
            async with changed:
                await asyncio.wait_for(changed.wait_for(lambda: built >= n - 1), GATE_S)
            got = await inner(alias, **kwargs)
            clock.move_to(BASE + timedelta(seconds=STEP * n))
            calls.ends.append(datetime.now(UTC))
            return got

        monkeypatch.setattr(llm, "acompletion", slow)
        monkeypatch.setattr(derive, "_result", counted(derive._result))  # pyright: ignore[reportPrivateUsage]
        monkeypatch.setattr(explore_read, "_result", counted(explore_read._result))  # pyright: ignore[reportPrivateUsage]
        yield calls


def _check_ledger(
    ledger: list[tuple[str, datetime, RunResult]], calls: Calls, finished: datetime
) -> None:
    ends = [r.ended_at for _, _, r in ledger]
    assert all(e is not None for e in ends), ends
    stamped = cast("list[datetime]", ends)
    assert len(set(stamped)) == len(stamped), "every call ends at its own moment"
    for (_, started, _), end in zip(ledger, stamped, strict=True):
        assert end >= started
        assert end - started >= timedelta(seconds=STEP)  # not the start
        assert any(timedelta(0) <= end - e <= SLACK for e in calls.ends), (
            "each end matches one call's return"
        )
    assert min(stamped) < finished - timedelta(seconds=STEP / 2)  # not the finish


async def test_two_runs_each_ledger_entry_ends_at_its_own_call(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    with scripted_two(monkeypatch, two_replies()), staggered(monkeypatch) as calls:
        done = await simulate_inputs(
            Read(INPUTS, ["acme/comp"]), cast("Any", FakeSandbox()), "t" * 32, two=True
        )
        finished = datetime.now(UTC)  # on the frozen clock: the job's finish
    assert done.outcome == "ok"
    assert len(done.ledger) == 6
    _check_ledger(done.ledger, calls, finished)
    (_, _, framed), *rest = done.ledger
    assert framed.ended_at is not None
    assert all(framed.ended_at <= started for _, started, _ in rest)  # frame first


async def test_k3_each_ledger_entry_ends_at_its_own_call(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    with (
        scripted_by_alias(monkeypatch, replies(TO_BE, TO_BE, TO_BE)),
        staggered(monkeypatch) as calls,
    ):
        done = await simulate_inputs(
            Read(INPUTS, ["acme/comp"]),
            cast("Any", FakeSandbox()),
            "t" * 32,
            two=False,
        )
        finished = datetime.now(UTC)  # on the frozen clock: the job's finish
    assert done.outcome == "ok"
    assert len(done.ledger) == 4  # the frame, then the three runs
    _check_ledger(done.ledger, calls, finished)


@pytest.mark.parametrize("specs", [agent.LOGIC, agent.TWO_LOGIC], ids=["k3", "two"])
async def test_act_6s_summed_rows_end_at_their_runs_last_call(
    monkeypatch: pytest.MonkeyPatch, specs: Any
) -> None:
    shown = logic(TO_BE).model_dump_json()
    by_alias = {"workhorse": [shown] * 4, "crosscheck": [shown] * 2}
    with scripted_by_alias(monkeypatch, by_alias), staggered(monkeypatch) as calls:
        derived, lost = await derive_runs(
            INPUTS,
            Frame.model_validate(frame_dict()),
            cast("Any", FakeSandbox()),
            "t" * 32,
            specs,
        )
        finished = datetime.now(UTC)  # on the frozen clock: the job's finish
    assert not lost
    spent = rederive_spend.of_runs(derived)
    assert len(spent) == len(specs)
    _check_ledger(spent, calls, finished)


async def test_the_explorers_result_ends_at_its_call_not_the_reads_return(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    found = [(DONE, impact(symbol("net", 1)))]
    with scripted(monkeypatch, [explorer_json()]), staggered(monkeypatch) as calls:
        reading = await read(found)
    assert reading.run is not None
    started, result = reading.run
    (call_end,) = calls.ends
    assert result.ended_at is not None
    assert started + timedelta(seconds=STEP) <= result.ended_at
    assert timedelta(0) <= result.ended_at - call_end <= SLACK


async def test_the_explore_job_stores_the_explorers_end_not_its_own_finish(
    store: Store, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The job runs on after the read (the rest of the stage); the row keeps the
    call's end."""
    cr_id = await new_cr(store)
    started = datetime.now(UTC) - timedelta(minutes=5)
    call_end = started + timedelta(minutes=1)

    async def read_(*_: object, **__: object) -> Reading:
        ran = RunResult(outcome="ok", ended_at=call_end)
        return Reading(notes=[], run=(started, ran), sent=1)

    monkeypatch.setattr(explore_read, "read", read_)
    await explore.explore(cr_id=cr_id)
    (row,) = [r for r in store.runs if r.cr_id == cr_id]
    assert (row.started_at, row.ended_at) == (started, call_end)
    assert store.crs[cr_id].status == "in_business_review"
