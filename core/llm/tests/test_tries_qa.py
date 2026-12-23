"""QA for ``model.call_failed`` (PRD 16 §3) through the real ``core.llm.acompletion`` and
a real LiteLLM Router, offline: a test alias points at a local socket that never answers,
a port nobody listens on, or a stub that fails then answers. No paid call, no network
beyond 127.0.0.1."""

import asyncio
import json
import socket
from collections.abc import AsyncGenerator, Awaitable, Callable
from contextlib import asynccontextmanager
from typing import Any, cast

import pytest
from litellm.router import Router

from core import llm
from core.llm import tries
from core.logging import bound, captured

pytestmark = pytest.mark.anyio

ALIAS = "qa-probe"
PROVIDER_ID = "qa-provider-model-id"
KEY = "sk-qa-secret-key"
PROMPT = "Pay 8% commission on DL-4471, net of credits"
type Handler = Callable[[asyncio.StreamReader, asyncio.StreamWriter], Awaitable[None]]


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


def _router(port: int, *, retries: int, timeout: float) -> Router:
    return Router(
        model_list=[
            {
                "model_name": ALIAS,
                "litellm_params": {
                    "model": f"openai/{PROVIDER_ID}",
                    "api_base": f"http://127.0.0.1:{port}/v1",
                    "api_key": KEY,
                },
            }
        ],
        num_retries=retries,
        timeout=timeout,
        retry_after=0,
    )


def _use(monkeypatch: pytest.MonkeyPatch, router: Router) -> None:
    monkeypatch.setattr(llm, "router", lambda: router)


async def _read_request(reader: asyncio.StreamReader) -> None:
    head = await reader.readuntil(b"\r\n\r\n")
    length = next(
        (
            int(line.split(b":", 1)[1])
            for line in head.split(b"\r\n")
            if line.lower().startswith(b"content-length:")
        ),
        0,
    )
    await reader.readexactly(length)


_HELD: list[asyncio.StreamWriter] = []
"""The silent server's open connections, held: an unreferenced waiting handler is
garbage, and collecting it resets the connection (a connection error, not a timeout)."""


@asynccontextmanager
async def _server(handler: Handler) -> AsyncGenerator[int]:
    server = await asyncio.start_server(handler, "127.0.0.1", 0)
    port = server.sockets[0].getsockname()[1]
    try:
        yield port
    finally:
        for writer in _HELD:
            writer.close()
        _HELD.clear()
        server.close()
        server.close_clients()


async def _silent(reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
    """Accept, read what comes, never answer; returns at the client's EOF while the
    held writer keeps the socket open."""
    _HELD.append(writer)
    while await reader.read(65536):
        pass


def _free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def _reply(status: int, body: dict[str, Any]) -> bytes:
    data = json.dumps(body).encode()
    head = (
        f"HTTP/1.1 {status} X\r\nContent-Type: application/json\r\n"
        f"Content-Length: {len(data)}\r\nConnection: close\r\n\r\n"
    )
    return head.encode() + data


OK = {
    "id": "x",
    "object": "chat.completion",
    "created": 0,
    "model": PROVIDER_ID,
    "choices": [
        {
            "index": 0,
            "message": {"role": "assistant", "content": "fine"},
            "finish_reason": "stop",
        }
    ],
    "usage": {"prompt_tokens": 1, "completion_tokens": 1, "total_tokens": 2},
}


def _fails_then_answers(failures: int) -> Handler:
    seen = 0

    async def handle(
        reader: asyncio.StreamReader, writer: asyncio.StreamWriter
    ) -> None:
        nonlocal seen
        try:
            await _read_request(reader)
        except asyncio.IncompleteReadError:
            return  # a connection opened and closed with no request
        seen += 1
        if seen <= failures:
            writer.write(_reply(500, {"error": {"message": f"boom {PROMPT}"}}))
        else:
            writer.write(_reply(200, OK))
        await writer.drain()
        writer.close()

    return handle


def _failed(lines: list[dict[str, object]]) -> list[dict[str, object]]:
    return [line for line in lines if line["event"] == "model.call_failed"]


def _no_secrets(lines: list[dict[str, object]], port: int) -> None:
    text = str(lines)
    for secret in (PROMPT, PROVIDER_ID, KEY, "127.0.0.1", f":{port}", "http://"):
        assert secret not in text, secret


async def _call(**kwargs: Any) -> Any:
    return await llm.acompletion(
        ALIAS, messages=[{"role": "user", "content": PROMPT}], **kwargs
    )


async def test_a_silent_socket_logs_one_timeout_per_try(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async with _server(_silent) as port:
        _use(monkeypatch, _router(port, retries=2, timeout=0.3))
        with (
            captured() as lines,
            bound(cr_id="CR-1042", trace_id="t-qa"),
            pytest.raises(Exception),  # noqa: B017, PT011 - LiteLLM's wrapped Timeout
        ):
            await _call()
        await llm.flush()
    failed = _failed(lines)
    assert [f["attrs"] for f in failed] == [
        {"model": ALIAS, "try": n} for n in (1, 2, 3)
    ]
    assert {json.dumps(f["error"]) for f in failed} == {'{"kind": "timeout"}'}
    assert {(f["cr_id"], f["trace_id"]) for f in failed} == {("CR-1042", "t-qa")}
    assert all(f["log_level"] == "warning" for f in failed)
    _no_secrets(lines, port)


async def test_an_unreachable_port_logs_unavailable_per_try(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    port = _free_port()
    _use(monkeypatch, _router(port, retries=1, timeout=2))
    with captured() as lines, pytest.raises(Exception):  # noqa: B017, PT011
        await _call()
    await llm.flush()
    failed = _failed(lines)
    assert [f["attrs"] for f in failed] == [{"model": ALIAS, "try": n} for n in (1, 2)]
    assert {json.dumps(f["error"]) for f in failed} == {'{"kind": "unavailable"}'}
    assert all("cr_id" not in f for f in failed)  # nothing bound, nothing invented
    _no_secrets(lines, port)


async def test_a_try_that_fails_then_answers_logs_only_the_failure(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async with _server(_fails_then_answers(1)) as port:
        _use(monkeypatch, _router(port, retries=2, timeout=2))
        with captured() as lines:
            response = await _call()
        await llm.flush()
    assert response.choices[0].message.content == "fine"
    failed = _failed(lines)
    assert [(f["attrs"], f["error"]) for f in failed] == [
        ({"model": ALIAS, "try": 1}, {"kind": "unavailable"})
    ]
    _no_secrets(lines, port)


async def test_two_concurrent_calls_keep_their_own_try_counts(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async with _server(_silent) as port:
        _use(monkeypatch, _router(port, retries=2, timeout=0.3))

        async def one(cr: str) -> None:
            with bound(cr_id=cr), pytest.raises(Exception):  # noqa: B017, PT011
                await _call()

        with captured() as lines:
            await asyncio.gather(one("CR-A"), one("CR-B"))
        await llm.flush()
    failed = _failed(lines)
    by_cr: dict[object, list[object]] = {}
    for f in failed:
        attrs = cast("dict[str, object]", f["attrs"])
        by_cr.setdefault(f["cr_id"], []).append(attrs["try"])
    assert by_cr == {"CR-A": [1, 2, 3], "CR-B": [1, 2, 3]}


async def test_a_broken_logger_never_breaks_the_call(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The model call's own outcome stands when ``model.call_failed`` can't be written:
    a retried call still answers, and a failed call raises the model's error."""

    class Broken:
        def warning(self, *_a: object, **_k: object) -> None:
            raise RuntimeError("logger down")

    monkeypatch.setattr(tries, "log", Broken())
    async with _server(_fails_then_answers(1)) as port:
        _use(monkeypatch, _router(port, retries=2, timeout=2))
        response = await _call()
        await llm.flush()
    assert response.choices[0].message.content == "fine"
    port = _free_port()
    _use(monkeypatch, _router(port, retries=0, timeout=2))
    with pytest.raises(Exception) as raised:  # noqa: PT011
        await _call()
    await llm.flush()
    assert "logger down" not in str(raised.value)


async def test_a_broken_failure_kind_never_breaks_the_call(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    (hook,) = tries.hooks()

    def boom(_error: BaseException) -> str:
        raise RuntimeError("kind_of down")

    monkeypatch.setattr(hook, "_kind_of", boom)
    async with _server(_fails_then_answers(1)) as port:
        _use(monkeypatch, _router(port, retries=2, timeout=2))
        response = await _call()
        await llm.flush()
    assert response.choices[0].message.content == "fine"


async def test_mock_response_calls_count_from_one_each_time(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Back-to-back failing calls on one task: the counter restarts per call."""
    for name, value in llm.stand_in_env().items():
        monkeypatch.setenv(name, value)
    llm.router.cache_clear()
    with captured() as lines:
        for _ in range(2):
            with pytest.raises(Exception):  # noqa: B017, PT011
                await llm.acompletion(
                    "fast",
                    messages=[{"role": "user", "content": PROMPT}],
                    mock_response="litellm.RateLimitError",
                    num_retries=0,
                )
        await llm.flush()
    llm.router.cache_clear()
    assert [f["attrs"] for f in _failed(lines)] == [{"model": "fast", "try": 1}] * 2
    assert {json.dumps(f["error"]) for f in _failed(lines)} == {
        '{"kind": "rate_limited"}'
    }
