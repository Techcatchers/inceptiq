"""What each alias sends, for every file in ``config/`` that needs only API keys: the
provider's address, the model, the key and the thinking level, read off the request itself.
No network: the HTTP client's ``send`` is replaced."""

import json
from collections.abc import Iterator
from typing import Any

import httpx
import pytest

from core import llm

pytestmark = pytest.mark.anyio
ANTHROPIC = "https://api.anthropic.com/v1/messages"
GEMINI = "https://generativelanguage.googleapis.com/"
CLAUDE_REPLY: dict[str, Any] = {
    "id": "msg_1",
    "type": "message",
    "role": "assistant",
    "model": "claude",
    "content": [{"type": "text", "text": "ok"}],
    "stop_reason": "end_turn",
    "stop_sequence": None,
    "usage": {"input_tokens": 1000, "output_tokens": 100},
}
GEMINI_REPLY: dict[str, Any] = {
    "candidates": [
        {
            "content": {"role": "model", "parts": [{"text": "ok"}]},
            "finishReason": "STOP",
            "index": 0,
        }
    ],
    "usageMetadata": {
        "promptTokenCount": 1000,
        "candidatesTokenCount": 100,
        "totalTokenCount": 1100,
    },
}


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


@pytest.fixture
def sent(monkeypatch: pytest.MonkeyPatch) -> Iterator[list[httpx.Request]]:
    """The requests that would have gone out, each answered in its provider's shape."""
    requests: list[httpx.Request] = []

    async def send(
        _self: httpx.AsyncClient, request: httpx.Request, **_: object
    ) -> httpx.Response:
        requests.append(request)
        body = CLAUDE_REPLY if "anthropic" in request.url.host else GEMINI_REPLY
        if "mbed" in request.url.path:
            vector = {"values": [0.5] * 3072}
            body = {"embedding": vector, "embeddings": [vector]}
        return httpx.Response(200, json=body, request=request)

    monkeypatch.setattr(httpx.AsyncClient, "send", send)
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test-anthropic")
    monkeypatch.setenv("GEMINI_API_KEY", "test-gemini")
    yield requests
    llm.router.cache_clear()
    llm._embed_router.cache_clear()  # pyright: ignore[reportPrivateUsage]


def _use(monkeypatch: pytest.MonkeyPatch, name: str) -> None:
    monkeypatch.setattr(llm, "MODELS_YAML", llm.models_file(name))
    llm.router.cache_clear()
    llm._embed_router.cache_clear()  # pyright: ignore[reportPrivateUsage]


@pytest.mark.parametrize("name", ["", "gemini"])
async def test_each_alias_reaches_its_provider_with_its_key(
    name: str, sent: list[httpx.Request], monkeypatch: pytest.MonkeyPatch
) -> None:
    _use(monkeypatch, name)
    config = llm._config()["model_list"]  # pyright: ignore[reportPrivateUsage]
    for entry in config:
        alias, params = entry["model_name"], entry["litellm_params"]
        vendor, model = params["model"].split("/", 1)
        sent.clear()
        with llm.metered() as meter:
            if alias == llm.EMBED:
                (vector,) = await llm.embed(["net book value"])
                assert len(vector) == 3072
            else:
                reply = await llm.acompletion(
                    alias, messages=[{"role": "user", "content": "hi"}], max_tokens=50
                )
                assert reply.choices[0].message.content == "ok"
                assert meter.cost_microusd > 0
        await llm.flush()
        (request,) = sent
        body = json.loads(request.content)
        if vendor == "anthropic":
            assert str(request.url) == ANTHROPIC
            assert request.headers["x-api-key"] == "test-anthropic"
            assert body["model"] == model
        else:
            assert str(request.url).startswith(GEMINI)
            assert f"/{model}:" in request.url.path
            key = request.headers.get("x-goog-api-key") or request.url.params.get("key")
            assert key == "test-gemini"


@pytest.mark.parametrize("name", ["", "gemini"])
async def test_the_crosscheck_sends_its_thinking_level(
    name: str, sent: list[httpx.Request], monkeypatch: pytest.MonkeyPatch
) -> None:
    """Unset, the model thinks at its highest level: ten times the tokens and the wait."""
    _use(monkeypatch, name)
    await llm.acompletion("crosscheck", messages=[{"role": "user", "content": "hi"}])
    await llm.flush()
    (request,) = sent
    config = json.loads(request.content)["generationConfig"]
    assert config["thinkingConfig"]["thinkingLevel"] == "medium"


@pytest.mark.parametrize(
    ("alias", "room"), [("workhorse", 32_000), ("everyday", 16_000)]
)
async def test_gemini_alone_leaves_room_to_answer_after_thinking(
    alias: str, room: int, sent: list[httpx.Request], monkeypatch: pytest.MonkeyPatch
) -> None:
    """Its thinking counts in the reply cap, so an agent's small cap is raised, and the
    cap still goes out beside the thinking level. Claude's stays as the agent set it."""
    assert llm.reply_cap(alias, 4000) == 4000
    _use(monkeypatch, "gemini")
    cap = llm.reply_cap(alias, 4000)
    assert cap == room <= 32_768  # the most one call that doesn't stream may ask for
    message = [{"role": "user", "content": "hi"}]
    await llm.acompletion(alias, messages=message, max_tokens=cap)
    await llm.flush()
    (request,) = sent
    config = json.loads(request.content)["generationConfig"]
    assert config["thinkingConfig"]["thinkingLevel"] == "low"
    assert config["max_output_tokens"] == room
