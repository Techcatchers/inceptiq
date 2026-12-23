"""What the eval keeps to diagnose a paid run (the 21 Nov diagnosis), no model: every
refused reply's problems, first attempt and retry, with its agent and alias, only
inside ``derive.watched`` (production keeps nothing); the claims check 5 dropped and
why; and a line's ``when``/``params`` waived in ``derive.logic``, never refused."""

from typing import Any

import pytest

from core.agents.protolab.schemas import Line
from core.agents.protolab.tests.test_accept import lint
from core.agents.protolab.tests.world import INPUTS, SYSTEM, TO_BE, frame, logic
from core.agents.testing import scripted_by_alias
from core.cr.prototype import derive
from core.cr.prototype.inputs import Read
from core.cr.tests.test_prototype_pipeline import FakeSandbox, replies, simulate

pytestmark = [pytest.mark.anyio, pytest.mark.usefixtures("k3")]  # k = 3, as written


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


def _bad_frame() -> str:
    """The world's frame with a rate no source holds: check 1 refuses it."""
    params = frame().model_dump(mode="json")["params"]
    params[0] = params[0] | {"value": 0.42}
    return frame(params=params).model_dump_json()


async def test_each_refused_reply_is_kept_with_its_attempt_and_alias(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    good = frame().model_dump_json()
    script = {"workhorse": [_bad_frame(), good]}
    with scripted_by_alias(monkeypatch, script), derive.watched() as seen:
        got = await derive.frame(INPUTS, "t" * 32)
    assert got.output is not None
    (refusal,) = seen
    assert (refusal.agent, refusal.model, refusal.attempt) == (
        "protolab_frame",
        "workhorse",
        1,
    )
    assert any("rate" in p for p in refusal.problems), refusal.problems
    assert all(not p.startswith("<problems>") for p in refusal.problems)


async def test_both_replies_are_kept_when_both_are_refused(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    bad = _bad_frame()
    script = {"workhorse": [bad, bad]}
    with scripted_by_alias(monkeypatch, script), derive.watched() as seen:
        got = await derive.frame(INPUTS, "t" * 32)
    assert got.output is None
    assert [r.attempt for r in seen] == [1, 2]


async def test_nothing_is_kept_outside_the_eval(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    bad, good = _bad_frame(), frame().model_dump_json()
    with scripted_by_alias(monkeypatch, {"workhorse": [bad, good]}):
        got = await derive.frame(INPUTS, "t" * 32)  # no watched(): the simulate job
    assert got.output is not None
    with derive.watched() as seen:
        pass
    assert seen == []


async def test_a_dropped_claim_says_which_and_why(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    with scripted_by_alias(monkeypatch, replies(TO_BE, TO_BE, TO_BE)):
        done = await simulate(Read(INPUTS, ["acme/comp"]), FakeSandbox())
    assert done.dropped == 1
    assert done.dropped_claims == [
        {
            "scenario": "S3",
            "claim": "D2",
            "why": "its best alternative moved an output in 0 of 3 runs",
        }
    ]


async def test_a_lines_when_and_params_are_waived_not_refused(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    line: dict[str, Any] = {
        "text": "Pays the new rate",
        "when": "When the deal is over 9000",
        "params": ["rate", "amount_cents"],
    }
    reply = logic(TO_BE, after=[Line.model_validate(line)]).model_dump_json()
    with scripted_by_alias(monkeypatch, {"workhorse": [reply]}):
        got = await derive.logic(
            derive.agent.LOGIC[0], INPUTS, frame(), SYSTEM, lint, trace="t" * 32
        )
    assert got.attempts == 1  # no retry spent on them
    assert got.output is not None
    (after,) = got.output.after
    assert (after.when, after.params) == (None, ["rate"])
