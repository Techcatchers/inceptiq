"""PROTOLAB 0.7.1 end to end (CR-1065): on a frame that cites a decision to change
nothing, every run's draft is dropped and no change is needed, whatever the models
wrote, while the to-be still shows the what-if."""

from dataclasses import replace
from typing import Any

import pytest

from core.agents.protolab.inputs import DecisionIn
from core.agents.protolab.params import FromDecision
from core.agents.protolab.tests.world import INPUTS, PATCH, REF, TO_BE, frame, logic
from core.agents.testing import scripted_by_alias
from core.cr.prototype.inputs import Read
from core.cr.tests.test_prototype_pipeline import simulate

pytestmark = [pytest.mark.anyio, pytest.mark.usefixtures("k3")]
ONLY = DecisionIn(
    "D1",
    "request.intent",
    "Do you want only an assessment, or the change made?",
    "Only analyze what would be impacted; don't change anything yet.",
)


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


async def test_a_what_if_proposes_nothing_in_any_run(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    draft: dict[str, Any] = {"kind": "code", "target_ref": REF, "text": PATCH}
    what_if = frame(no_change=FromDecision(decision="D1"))
    script = {
        "workhorse": [
            what_if.model_dump_json(),
            logic(TO_BE, draft=draft).model_dump_json(),
            logic(TO_BE, draft=draft).model_dump_json(),
        ],
        "crosscheck": [logic(TO_BE, draft=draft).model_dump_json()],
    }
    inputs = replace(INPUTS, decisions=(ONLY,))
    with scripted_by_alias(monkeypatch, script):
        done = await simulate(Read(inputs, []))
    assert done.outcome == "ok"
    assert done.frame is not None
    assert done.frame.no_change == FromDecision(decision="D1")
    found = [rl.logic for r in done.runs for rl in r.logic]
    assert [(lg.draft, lg.change.needed) for lg in found] == [(None, False)] * 3
    assert all(lg.to_be.code == TO_BE for lg in found)  # the what-if still runs
    assert not any(f.kind == "draft_refused" for r in done.runs for f in r.failures)
