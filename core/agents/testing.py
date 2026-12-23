"""A scripted model for tests (PRD 14 §9): no network, no provider. Each completion
through ``core.llm`` answers the next scripted reply via LiteLLM's ``mock_response``,
so the real router, ADK adapter and parser all run."""

from collections.abc import Callable, Generator, Mapping, Sequence
from contextlib import contextmanager
from typing import Any

import pytest

from core import llm

type Reply = str | Callable[[], str]
_REAL = llm.acompletion


@contextmanager
def scripted(
    monkeypatch: pytest.MonkeyPatch, replies: Sequence[Reply]
) -> Generator[list[dict[str, Any]]]:
    """Answer completions with ``replies`` in order; a callable raises or builds one.
    Yields the calls' keyword arguments (``Any``: LiteLLM's), for assertions."""
    for name, value in llm.stand_in_env().items():  # what config/models.yaml references
        monkeypatch.setenv(name, value)
    llm.router.cache_clear()
    calls: list[dict[str, Any]] = []
    pending = list(replies)

    async def fake(alias: str, **kwargs: Any) -> Any:
        calls.append(kwargs)
        if not pending:
            msg = "the scripted model ran out of replies"
            raise AssertionError(msg)
        reply = pending.pop(0)
        text = reply() if callable(reply) else reply
        return await _REAL(alias, **kwargs, mock_response=text)

    monkeypatch.setattr(llm, "acompletion", fake)
    try:
        yield calls
    finally:
        monkeypatch.setattr(llm, "acompletion", _REAL)
        llm.router.cache_clear()


@contextmanager
def scripted_by_alias(
    monkeypatch: pytest.MonkeyPatch, replies: Mapping[str, Sequence[Reply]]
) -> Generator[list[str]]:
    """As ``scripted``, with one queue per alias, for agents whose calls run in
    parallel on several models (PROTOLAB's k runs). Yields the aliases called."""
    for name, value in llm.stand_in_env().items():
        monkeypatch.setenv(name, value)
    llm.router.cache_clear()
    pending = {alias: list(queue) for alias, queue in replies.items()}
    called: list[str] = []

    async def fake(alias: str, **kwargs: Any) -> Any:
        called.append(alias)
        queue = pending.get(alias)
        if not queue:
            msg = f"the scripted model ran out of replies for {alias}"
            raise AssertionError(msg)
        reply = queue.pop(0)
        text = reply() if callable(reply) else reply
        return await _REAL(alias, **kwargs, mock_response=text)

    monkeypatch.setattr(llm, "acompletion", fake)
    try:
        yield called
    finally:
        monkeypatch.setattr(llm, "acompletion", _REAL)
        llm.router.cache_clear()
