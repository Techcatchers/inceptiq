"""One ``model.call_failed`` line per failed LiteLLM try (PRD 16 §3): the Router retries
a call ``num_retries`` times on its own, and without this a slow run can't say whether
its tries timed out or the provider refused them.

LiteLLM awaits a ``CustomLogger``'s failure hook once per failed try, in the caller's
task (checked on 1.96.2), so the line carries the log context the caller bound
(``cr_id``, ``trace_id``) and the try count lives in a ``ContextVar`` that
``counting()`` opens around one call. The alias is the Router's ``model_group``, never
the provider's model ID; the line holds no prompt, reply, key or URL.

Note: failures only. A slow-call line on success waits until the ``agent_run``
rows' durations (``RunResult.ended_at``) aren't enough.
"""

import asyncio
import time
from collections.abc import Callable, Generator
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, cast, override

import litellm
from litellm.exceptions import (
    APIConnectionError,
    BadRequestError,
    InternalServerError,
    RateLimitError,
    ServiceUnavailableError,
    Timeout,
)
from litellm.integrations.custom_logger import CustomLogger

from core.logging import get_logger

log = get_logger("core.llm")

_KINDS: tuple[
    tuple[type[BaseException] | tuple[type[BaseException], ...], str], ...
] = (
    (Timeout, "timeout"),
    (RateLimitError, "rate_limited"),
    (BadRequestError, "bad_request"),
    ((ServiceUnavailableError, InternalServerError, APIConnectionError), "unavailable"),
)


def try_kind(error: object, auth: bool) -> str:
    """A failed try's fixed kind; ``auth`` (``llm.failure_kind``'s ``model_auth``) wins,
    else the class name of an error no kind covers. Never the error's text."""
    if auth:
        return "model_auth"
    found = (kind for types, kind in _KINDS if isinstance(error, types))
    return next(found, type(error).__name__)


@dataclass
class _Count:
    alias: str
    tries: int = 0
    since: float = field(default_factory=time.monotonic)
    """When the try under way began: the call's start, then each failed try's end."""


_count: ContextVar[_Count | None] = ContextVar("llm_tries", default=None)


class DeadlineError(TimeoutError):
    """A model call outlived its whole deadline (``llm.deadline_s``): LiteLLM's
    ``timeout`` bounds each read, never the call, so a reply that keeps trickling, or a
    stall it never notices, ends here. Its kind is ``deadline``."""

    def __init__(self, alias: str, seconds: float) -> None:
        super().__init__(f"{alias} took over {seconds:g} s")
        self.alias = alias
        self.seconds = seconds


@contextmanager
def counting(alias: str) -> Generator[_Count]:
    """Number the failed tries of the one call made inside on ``alias``. A try
    cancelled from outside (a job's timeout, Stop, an ``asyncio.timeout``) never
    reaches LiteLLM's hook, so it is logged here as ``cancelled``, then re-raised."""
    count = _Count(alias)
    token = _count.set(count)
    try:
        yield count
    except DeadlineError:  # the facade's own deadline: no try reported it
        log.warning(
            "model.call_failed",
            outcome="error",
            duration_ms=round((time.monotonic() - count.since) * 1000),
            error={"kind": "deadline"},
            attrs={"model": alias, "try": count.tries + 1},
        )
        raise
    except asyncio.CancelledError:
        log.warning(
            "model.call_failed",
            outcome="error",
            duration_ms=round((time.monotonic() - count.since) * 1000),
            error={"kind": "cancelled"},
            attrs={"model": alias, "try": count.tries + 1},
        )
        raise
    finally:
        _count.reset(token)


def _failed(kwargs: dict[str, Any], started: object, ended: object, kind: str) -> None:
    """Log one failed try. ``kwargs`` is LiteLLM's call details; only its metadata's
    ``model_group`` (the alias) is read."""
    params = cast("dict[str, Any]", kwargs.get("litellm_params") or {})
    alias = cast("dict[str, Any]", params.get("metadata") or {}).get("model_group")
    count = _count.get()
    if count is not None:
        count.tries += 1
        count.since = time.monotonic()
    ms = None  # LiteLLM's pre-call path passes a float ``end_time``: no duration then
    if isinstance(started, datetime) and isinstance(ended, datetime):
        ms = round((ended - started).total_seconds() * 1000)
    log.warning(
        "model.call_failed",
        outcome="error",
        duration_ms=ms,
        error={"kind": kind},
        attrs={"model": alias, "try": count.tries if count else None},
    )


type KindOf = Callable[[BaseException], str]
"""``llm.failure_kind``, passed in: ``core.llm`` imports this module."""


class _FailedTries(CustomLogger):
    def __init__(self, kind_of: KindOf) -> None:
        super().__init__()  # pyright: ignore[reportUnknownMemberType] - LiteLLM's **kwargs
        self._kind_of = kind_of

    @override
    async def async_log_failure_event(
        self,
        kwargs: dict[str, Any],
        response_obj: Any,
        start_time: object,
        end_time: object,
    ) -> None:
        error = kwargs.get("exception")
        auth = isinstance(error, BaseException) and self._kind_of(error) == "model_auth"
        _failed(kwargs, start_time, end_time, try_kind(error, auth))


def hooks() -> list[_FailedTries]:
    """This module's hooks among LiteLLM's callbacks: one once ``watch`` has run."""
    callbacks = cast("list[object]", litellm.callbacks)
    return [c for c in callbacks if isinstance(c, _FailedTries)]


def watch(kind_of: KindOf) -> None:
    """Register the hook once, process-wide (LiteLLM's callbacks are global)."""
    if not hooks():
        litellm.callbacks.append(_FailedTries(kind_of))
