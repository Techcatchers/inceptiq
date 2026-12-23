"""The frame's last reply cleaned (PROTOLAB 0.6.3, CR-1061): the simulation runs on the
cleaned frame, and every run records each cleaning as a waived failure, never
silently, so it still counts as passing."""

from typing import Any

import pytest

from core.agents.protolab.accept import WAIVED
from core.agents.protolab.frame_clean import FRAME_CLEANED
from core.agents.protolab.tests.test_frame_clean import STATEMENT
from core.agents.protolab.tests.world import INPUTS, TO_BE, frame
from core.agents.testing import scripted_by_alias
from core.cr.prototype import derive
from core.cr.prototype.inputs import Read
from core.cr.tests.test_prototype_pipeline import replies, simulate

pytestmark = pytest.mark.anyio


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


async def test_every_run_records_the_frames_cleaning_waived(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    worded = frame(statement=STATEMENT).model_dump_json()
    script: dict[str, Any] = replies(TO_BE, TO_BE, TO_BE)
    script["workhorse"] = [worded, worded, *script["workhorse"][1:]]
    with scripted_by_alias(monkeypatch, script):
        done = await simulate(Read(INPUTS, ["acme/comp"]), two=False)
    assert done.outcome == "ok"
    assert done.frame.statement == "Pay 8% commission on closed deals."
    assert len(done.runs) == 3
    for run in done.runs:
        waived = [f for f in run.failures if f.kind == FRAME_CLEANED]
        assert [f.detail for f in waived] == [
            "statement sentence 2 dropped: it states 'three'"
        ]
        assert all(f.kind in WAIVED for f in run.failures)


async def test_the_frame_stands_on_its_last_reply_cleaned(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    worded = frame(statement=STATEMENT).model_dump_json()
    with scripted_by_alias(monkeypatch, {"workhorse": [worded, worded]}):
        got = await derive.frame(INPUTS, "t" * 32)
    assert got.output is not None
    assert got.attempts == 2
    assert got.output.statement == "Pay 8% commission on closed deals."
    assert got.cleaned == ("statement sentence 2 dropped: it states 'three'",)
    with scripted_by_alias(monkeypatch, {"workhorse": [frame().model_dump_json()]}):
        first = await derive.frame(INPUTS, "t" * 32)
    assert (first.attempts, first.cleaned) == (1, ())  # nothing cleaned on a pass
