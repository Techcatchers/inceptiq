"""Every model call has a whole deadline (24 Nov: a PROTOLAB eval sat for over an hour
on three calls). LiteLLM's ``timeout`` is httpx's, between two reads: a reply whose
bytes keep coming never times out. Offline: a local server that trickles, a stand-in
router that never answers."""

import asyncio
import time
from collections.abc import AsyncIterator, Iterator
from typing import Any

import pytest
from litellm.router import Router

from core import llm
from core.llm.tries import DeadlineError
from core.logging import captured

pytestmark = pytest.mark.anyio


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


@pytest.fixture(autouse=True)
def fresh_router(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    for name, value in llm.stand_in_env().items():
        monkeypatch.setenv(name, value)
    llm.router.cache_clear()
    yield
    llm.router.cache_clear()


async def _trickle(reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
    """Headers, then a byte of whitespace every 0.1 s, forever: each read gets data."""
    await reader.read(65536)
    head = b"HTTP/1.1 200 OK\r\nContent-Type: application/json\r\n"
    writer.write(head + b"Transfer-Encoding: chunked\r\n\r\n")
    try:
        while True:
            writer.write(b"1\r\n \r\n")
            await writer.drain()
            await asyncio.sleep(0.1)
    except ConnectionError:
        return


@pytest.fixture
async def trickling() -> AsyncIterator[str]:
    server = await asyncio.start_server(_trickle, "127.0.0.1", 0)
    port = server.sockets[0].getsockname()[1]
    try:
        yield f"http://127.0.0.1:{port}/v1"
    finally:
        server.close()


def _second(alias: str) -> float:
    del alias
    return 1


async def _never(**kwargs: Any) -> Any:
    """A call that never answers."""
    del kwargs
    await asyncio.sleep(3600)


def _short(alias: str) -> float:
    del alias
    return 0.05


def test_the_deadline_is_every_try_then_the_slack() -> None:
    assert llm.deadline_s("fast") == 120 * 3 + llm.DEADLINE_SLACK_S  # the router's
    for alias in llm.aliases():  # as the config's own worst case says, slack aside
        assert llm.deadline_s(alias) == llm.worst_case_s(alias) + llm.DEADLINE_SLACK_S


async def test_a_trickling_reply_outlives_litellm_s_timeout_and_meets_ours(
    trickling: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The stall's shape: a 0.3 s ``timeout`` never fires while bytes keep coming."""
    router: Any = Router(
        model_list=[{
            "model_name": "x",
            "litellm_params": {
                "model": "openai/x", "api_base": trickling, "api_key": "sk-test-only",
                "timeout": 0.3,
            },
        }],
        num_retries=0,
    )  # fmt: skip
    message = [{"role": "user", "content": "hi"}]
    with pytest.raises(TimeoutError):  # still waiting at 2 s: LiteLLM's never fired
        await asyncio.wait_for(router.acompletion(model="x", messages=message), 2)
    monkeypatch.setattr(llm, "deadline_s", _second)
    started = time.monotonic()
    with pytest.raises(DeadlineError):
        await llm._bounded("x", router.acompletion(model="x", messages=message))  # pyright: ignore[reportPrivateUsage]
    assert time.monotonic() - started < 3


async def test_a_call_past_its_deadline_fails_and_says_so(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(llm.router(), "acompletion", _never)
    monkeypatch.setattr(llm, "deadline_s", _short)
    with captured() as lines, pytest.raises(DeadlineError) as raised:
        await llm.acompletion("crosscheck", messages=[{"role": "user", "content": "x"}])
    assert isinstance(raised.value, TimeoutError)
    assert llm.failure_kind(raised.value) == "DeadlineError"
    (line,) = [x for x in lines if x["event"] == "model.call_failed"]
    assert (line["error"], line["attrs"]) == (
        {"kind": "deadline"},
        {"model": "crosscheck", "try": 1},
    )
