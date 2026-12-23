"""``model.call_failed``: one line per failed LiteLLM try, with the alias, a fixed kind,
the duration and the try number, and never the prompt (PRD 16 §3). Offline."""

import asyncio
import time
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from litellm.exceptions import RateLimitError, Timeout

from core import llm
from core.llm import tries
from core.logging import bound, captured

PROMPT = "Pay 8% commission on DL-4471"


@pytest.fixture(autouse=True)
def fresh_router(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    for name, value in llm.stand_in_env().items():
        monkeypatch.setenv(name, value)
    llm.router.cache_clear()
    yield
    llm.router.cache_clear()


def _details(error: BaseException) -> dict[str, Any]:
    """LiteLLM's call details, as its failure hook gets them."""
    return {
        "exception": error,
        "model": "provider/a-provider-id",
        "messages": [{"role": "user", "content": PROMPT}],
        "api_key": "sk-test-only",
        "litellm_params": {
            "metadata": {"model_group": "crosscheck"},
            "api_base": "https://example.invalid",
        },
    }


@pytest.mark.anyio
async def test_each_failed_try_logs_its_alias_kind_and_number() -> None:
    (hook,) = tries.hooks()
    start = datetime.now(UTC)
    late = Timeout("took too long", model="m", llm_provider="provider")
    busy = RateLimitError("slow down", model="m", llm_provider="provider")
    with (
        captured() as lines,
        bound(cr_id="CR-1064", trace_id="t-1"),
        tries.counting("crosscheck"),
    ):
        await hook.async_log_failure_event(
            _details(late), None, start, start + timedelta(seconds=2)
        )
        await hook.async_log_failure_event(_details(busy), None, start, start)
    assert [(line["event"], line["log_level"]) for line in lines] == [
        ("model.call_failed", "warning")
    ] * 2
    assert [line["error"] for line in lines] == [
        {"kind": "timeout"},
        {"kind": "rate_limited"},
    ]
    assert [line["attrs"] for line in lines] == [
        {"model": "crosscheck", "try": 1},
        {"model": "crosscheck", "try": 2},
    ]
    assert [line["duration_ms"] for line in lines] == [2000, 0]
    assert {(line["cr_id"], line["trace_id"]) for line in lines} == {("CR-1064", "t-1")}
    text = str(lines)
    for secret in (PROMPT, "a-provider-id", "sk-test-only", "example.invalid", "slow"):
        assert secret not in text


@pytest.mark.anyio
async def test_litellm_calls_the_hook_on_a_real_failed_try() -> None:
    """The wiring, through the facade: a mocked provider error on ``fast``."""
    with captured() as lines, pytest.raises(Exception, match="InternalServerError"):
        await llm.acompletion(
            "fast",
            messages=[{"role": "user", "content": PROMPT}],
            mock_response="litellm.InternalServerError",
            num_retries=0,
        )
    await llm.flush()
    failed = [line for line in lines if line["event"] == "model.call_failed"]
    assert [(f["attrs"], f["error"]) for f in failed] == [
        ({"model": "fast", "try": 1}, {"kind": "unavailable"})
    ]
    assert PROMPT not in str(lines)


def test_an_unknown_error_is_its_class_name_and_auth_wins() -> None:
    assert tries.try_kind(KeyError("x"), auth=False) == "KeyError"
    late = Timeout("x", model="m", llm_provider="p")
    assert tries.try_kind(late, auth=True) == llm.MODEL_AUTH


def test_the_hook_is_registered_once() -> None:
    tries.watch(llm.failure_kind)
    assert len(tries.hooks()) == 1


@pytest.mark.anyio
async def test_a_try_cancelled_from_outside_logs_cancelled_and_still_raises() -> None:
    """A job's timeout or Stop cancels the try, so LiteLLM's hook never runs."""
    with captured() as lines:
        call = asyncio.create_task(
            llm.acompletion(
                "fast",
                messages=[{"role": "user", "content": PROMPT}],
                mock_response="late",
                mock_delay=5,
            )
        )
        await asyncio.sleep(0)  # runs the call to its first wait: its try is under way
        began = time.monotonic()
        await asyncio.sleep(0.05)
        waited_ms = (time.monotonic() - began) * 1000
        call.cancel()
        with pytest.raises(asyncio.CancelledError):
            await call
    (line,) = [line for line in lines if line["event"] == "model.call_failed"]
    assert (line["error"], line["attrs"]) == (
        {"kind": "cancelled"},
        {"model": "fast", "try": 1},
    )
    assert isinstance(line["duration_ms"], int)
    assert int(waited_ms) <= line["duration_ms"] < 5000
    assert PROMPT not in str(lines)


@pytest.mark.anyio
async def test_a_float_end_time_logs_no_duration() -> None:
    """LiteLLM's router pre-call path passes ``end_time`` as a float."""
    (hook,) = tries.hooks()
    late = Timeout("x", model="m", llm_provider="p")
    with captured() as lines:
        await hook.async_log_failure_event(
            _details(late), None, datetime.now(UTC), 12.5
        )
    (line,) = lines
    assert (line["duration_ms"], line["error"]) == (None, {"kind": "timeout"})
