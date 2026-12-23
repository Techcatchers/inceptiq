"""The tracing facade (PRD 16 §6): one tree per job, the IDs the logs and the ledger
carry, and never a prompt, a reply or an error's text unless a developer asks."""

import json
from collections.abc import Sequence
from typing import Protocol

import pytest
from pydantic import BaseModel, ValidationError

from core import llm, tracing
from core.agents.runtime.run import AgentSpec, SchemaInvalidError, run
from core.agents.testing import scripted

SECRET = "the Kestrel margin is 41 percent"
CALLER = f"00-{'a' * 32}-{'b' * 16}-01"


class Reply(BaseModel):
    answer: str


SPEC = AgentSpec(name="probe", version="0.0.1", model="workhorse", output_schema=Reply)


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


class Span(Protocol):
    def to_json(self) -> str: ...


def everything(spans: Sequence[Span]) -> str:
    """All a backend would get, as one text to search."""
    return "".join(span.to_json() for span in spans)


@pytest.mark.anyio
async def test_a_job_is_one_tree_of_its_runs_and_calls_and_holds_no_text(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    replies = [f'"{SECRET}"', json.dumps({"answer": SECRET})]  # the first is refused
    with (
        tracing.recorded() as spans,
        scripted(monkeypatch, replies),
        tracing.job("explore", None, cr_id="CR-1042") as trace_id,
    ):
        await run(SPEC, f"Know that {SECRET}.", SECRET)
    chat, again, agent, job = spans.get_finished_spans()  # ADK's own spans: none
    names = [s.name for s in (chat, again, agent, job)]
    assert names == ["chat workhorse"] * 2 + ["invoke_agent probe", "explore"]
    assert chat.parent == again.parent == agent.context
    assert agent.parent == job.context
    assert job.parent is None
    assert job.context
    assert trace_id == f"{job.context.trace_id:032x}"
    assert job.attributes
    assert job.attributes["gen_ai.conversation.id"] == "CR-1042"
    assert chat.attributes
    assert chat.attributes["gen_ai.request.model"] == "workhorse"
    assert chat.attributes["iq.tries"] == 1
    tokens = chat.attributes["gen_ai.usage.input_tokens"]
    assert isinstance(tokens, int)
    assert tokens > 0
    assert SECRET not in everything(spans.get_finished_spans())


@pytest.mark.anyio
async def test_a_failure_leaves_its_class_and_never_its_text(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def refuse() -> str:
        raise ConnectionError(f"could not send {SECRET!r}")

    with tracing.recorded() as spans:
        with (
            scripted(monkeypatch, [f'"{SECRET}"'] * 2),
            pytest.raises(SchemaInvalidError, match="Input should be an object"),
        ):
            await run(SPEC, "Answer.", SECRET)
        with scripted(monkeypatch, [refuse]), pytest.raises(ConnectionError):
            await run(SPEC, "Answer.", SECRET)
    made = spans.get_finished_spans()
    failed = [(s.attributes or {}).get("error.type") for s in made if s.name[0] == "i"]
    assert failed == ["SchemaInvalidError", "ConnectionError"]
    assert not any(s.events or s.status.description for s in made)
    assert SECRET not in everything(made)


class _Down:
    """A router whose provider refuses the call, quoting it."""

    async def acompletion(self, model: str, messages: object) -> None:
        raise ConnectionError(f"{model} refused {messages}")


@pytest.mark.anyio
async def test_a_failed_model_call_is_marked_on_its_own_span(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(llm, "aliases", lambda: ["fast"])
    monkeypatch.setattr(llm, "deadline_s", dict.fromkeys(["fast"], 5.0).__getitem__)
    monkeypatch.setattr(llm, "router", _Down)
    with tracing.recorded() as spans, pytest.raises(ConnectionError, match="Kestrel"):
        await llm.acompletion("fast", messages=[{"role": "user", "content": SECRET}])
    (chat,) = spans.get_finished_spans()
    assert (chat.attributes or {})["error.type"] == "ConnectionError"
    assert SECRET not in everything([chat])


@pytest.mark.anyio
async def test_content_on_puts_the_prompt_and_the_reply_on_the_call(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    reply = json.dumps({"answer": "yes"})
    with tracing.recorded(content=True) as spans, scripted(monkeypatch, [reply]):
        await run(SPEC, "Answer.", SECRET)
    held = spans.get_finished_spans()[0].attributes
    assert held
    assert SECRET in str(held["input.value"])
    assert held["output.value"] == reply


def test_a_job_carries_its_callers_trace_id_on_or_off() -> None:
    with tracing.job("explore", CALLER) as off:
        pass
    with tracing.recorded() as spans, tracing.job("explore", CALLER) as on:
        pass
    assert off == on == "a" * 32
    (span,) = spans.get_finished_spans()
    assert span.parent
    assert f"{span.parent.span_id:016x}" == "b" * 16


def test_with_tracing_off_each_job_still_has_an_id_of_its_own() -> None:
    with tracing.job("explore", None) as one, tracing.job("explore", None) as two:
        pass
    assert one != two
    assert {len(one), len(two)} == {32}


def test_tracing_is_off_without_an_endpoint(monkeypatch: pytest.MonkeyPatch) -> None:
    for name in ("OTEL_EXPORTER_OTLP_ENDPOINT", "OTEL_EXPORTER_OTLP_TRACES_ENDPOINT"):
        monkeypatch.setenv(name, "")
    with tracing.recorded():  # restores the tracer after
        assert tracing.configure() is False
        monkeypatch.setenv("OTEL_EXPORTER_OTLP_ENDPOINT", "http://localhost:6006")
        assert tracing.configure() is True


@pytest.mark.parametrize(
    "bad",
    [
        {"OTEL_EXPORTER_OTLP_ENDPOINT": "phoenix:6006"},
        {"OTEL_EXPORTER_OTLP_PROTOCOL": "grpc"},  # only HTTP is installed
        {"IQ_TRACE_CONTENT": "true", "ENVIRONMENT": "production"},
    ],
)
def test_a_setting_it_cant_honour_stops_the_process(
    monkeypatch: pytest.MonkeyPatch, bad: dict[str, str]
) -> None:
    for name, value in bad.items():
        monkeypatch.setenv(name, value)
    with pytest.raises(ValidationError):
        tracing.configure()
