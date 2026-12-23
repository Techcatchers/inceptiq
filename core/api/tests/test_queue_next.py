"""After an answer's commit, the route queues what comes next (ADR 0007 §2, 0012 §8.5)."""

from types import SimpleNamespace
from typing import Any

import pytest

from core.api import questions as route
from core.api.questions import _queue_next  # pyright: ignore[reportPrivateUsage]

pytestmark = pytest.mark.anyio


@pytest.mark.parametrize(
    ("status", "queued"),
    [
        ("ready_to_explore", ["explore"]),
        ("in_business_review", ["simulate"]),
        ("awaiting_answers", []),
    ],
)
async def test_an_answer_queues_the_stage_its_status_needs(
    monkeypatch: pytest.MonkeyPatch, status: str, queued: list[str]
) -> None:
    calls: list[str] = []
    cr = SimpleNamespace(id="CR-1042", status=status)

    async def get_question(_session: Any, _qid: str) -> Any:
        return SimpleNamespace(cr_id=cr.id)

    async def get_cr(_session: Any, _cr_id: str) -> Any:
        return cr

    async def explore(*_: Any, **__: Any) -> None:
        calls.append("explore")

    async def simulate(*_: Any, **__: Any) -> bool:
        calls.append("simulate")
        return True

    monkeypatch.setattr(route.questions, "get_question", get_question)
    monkeypatch.setattr(route.crs, "get_cr", get_cr)
    monkeypatch.setattr(route.explore, "enqueue", explore)
    monkeypatch.setattr(route.prototype, "enqueue_if_needed", simulate)
    trace = SimpleNamespace(request_id="r1", traceparent=None)
    await _queue_next(None, "Q-1", trace)  # pyright: ignore[reportArgumentType]
    assert calls == queued
