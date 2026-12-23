"""What a PROTOLAB row keeps of its refused replies (the review, 25 Nov): check 3's
retry adds a fixed line, never the sandbox's words, which can quote a record; every
row's problems are capped once, where they're stored; a refused reply's problems are
plain lines, as ``simulation.refusals`` keeps the frame's. Scripted model, offline."""

from typing import Any

import pytest
from pydantic import BaseModel

from core.agents.protolab import agent
from core.agents.protolab.schemas import Logic
from core.agents.protolab.tests.world import TO_BE, logic
from core.agents.runtime.run import AgentSpec
from core.agents.testing import scripted as scripted_plain
from core.cr.prototype import derive, runs
from core.cr.prototype.execute import Ran
from core.cr.prototype.matrix import summed
from core.cr.prototype.runs import SANDBOX_REFUSED
from core.cr.tests.test_two_runs import (
    _simulate,  # pyright: ignore[reportPrivateUsage]
    scripted,
    two_replies,
)
from core.db.cr_rows import MAX_REFUSED, MAX_REFUSED_CHARS, RunResult

pytestmark = pytest.mark.anyio
RUN_1_WHY = "Pay on the net amount, as the workhorse reads it"
SENTINEL = "RECORD-VALUE-77031"
"""A read row's value, as a sandbox error can quote it."""


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


async def test_check_3s_retry_stores_the_fixed_line_never_the_sandboxs_words(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(agent, "TWO_RUNS", True)
    real = runs.execute
    refused: list[Logic] = []

    async def sandbox(*args: Any, **kwargs: Any) -> Ran:
        """Refuses Run 1's first programs, known by their own why, never by the
        order the runs' calls arrive in (they run in parallel)."""
        ran = await real(*args, **kwargs)
        program: Logic = args[2]
        if program.change.why == RUN_1_WHY and not refused:
            refused.append(program)
            ran.problems = [f"S1: KeyError: '{SENTINEL}'"]
        return ran

    monkeypatch.setattr(runs, "execute", sandbox)
    replies = two_replies()
    change: dict[str, object] = {"needed": True, "why": RUN_1_WHY, "decisions": []}
    run_1 = logic(TO_BE, change=change).model_dump_json()
    replies[("workhorse", "logic")] = [run_1, run_1]
    with scripted(monkeypatch, replies):
        done = await _simulate()
    (row,) = [r for m, _, r in done.ledger if m == "workhorse" and r.purpose == "logic"]
    assert row.refusals == 1
    assert row.refused is not None
    assert row.refused[-1] == SANDBOX_REFUSED
    assert len(refused) == 1
    assert SENTINEL not in row.model_dump_json()


def test_a_rows_problems_are_capped_once_however_its_calls_merged() -> None:
    many = [f"{n:02d}" + "x" * 3_000 for n in range(25)]
    capped = RunResult(outcome="ok", refused=many).refused
    assert capped is not None
    assert len(capped) == MAX_REFUSED
    assert {len(p) for p in capped} == {MAX_REFUSED_CHARS}
    assert capped[-1].startswith("24")  # the last ones kept: check 3's line is last
    merged = summed([RunResult(outcome="ok", refused=many[:15])] * 2).refused
    assert merged is not None
    assert len(merged) == MAX_REFUSED
    assert RunResult(outcome="ok", refused=[]).refused is None


class Reply(BaseModel):
    answer: str


SPEC = AgentSpec(name="probe", version="0", model="workhorse", output_schema=Reply)


async def test_a_refused_reply_is_stored_as_plain_lines(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def no_maybe(output: Reply) -> str | None:
        if output.answer != "maybe":
            return None
        return derive._delimited(["write 'a < b' as a rule", "name the output"])  # pyright: ignore[reportPrivateUsage]

    ledger = derive._Ledger("t", "d", "frame", 1)  # pyright: ignore[reportPrivateUsage]
    with scripted_plain(monkeypatch, ['{"answer": "maybe"}', '{"answer": "yes"}']):
        called = await derive._call(SPEC, "p", "m", no_maybe, ledger)  # pyright: ignore[reportPrivateUsage]
    assert called.result.refused == ["write 'a < b' as a rule", "name the output"]
