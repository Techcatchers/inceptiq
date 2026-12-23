"""Tracing facade (PRD 16 §6): the only module that imports OpenTelemetry.

A span for each of the agents' jobs, each agent run and each model call, labelled by
OpenTelemetry's GenAI conventions (``gen_ai.*``), which Phoenix and other viewers read,
and ours (``iq.*``). They go to any OTLP backend, set by OpenTelemetry's own variables:
``OTEL_EXPORTER_OTLP_ENDPOINT``, and ``OTEL_EXPORTER_OTLP_HEADERS`` for its key. With no
endpoint, tracing is off.

The tracer is ours alone, never OpenTelemetry's global one: ADK traces through that, and
records a failed call's message, which can quote the prompt. Its spans must go nowhere.

A span holds names, IDs, counts and timings (PRD 16 §5): never a prompt, a reply or an
error's text, which can quote either. ``IQ_TRACE_CONTENT=true`` adds prompts and replies,
on a developer's machine only.
"""

import json
import os
import uuid
from collections.abc import Generator, Mapping
from contextlib import contextmanager
from dataclasses import dataclass, field
from typing import Literal

from opentelemetry import trace
from opentelemetry.context import Context
from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter
from opentelemetry.sdk.resources import SERVICE_NAME, Resource
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import (
    BatchSpanProcessor,
    SimpleSpanProcessor,
)
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter
from opentelemetry.trace.propagation.tracecontext import TraceContextTextMapPropagator
from pydantic import AliasChoices, AnyHttpUrl, Field, ValidationInfo, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

SERVICE = "inceptiq"

type Value = str | int | float


class TraceSettings(BaseSettings):
    """A bad value stops the process at start, like ``core.settings``'s."""

    model_config = SettingsConfigDict(
        extra="ignore", frozen=True, env_ignore_empty=True, hide_input_in_errors=True
    )

    environment: str = Field(default="development", validation_alias="ENVIRONMENT")
    endpoint: AnyHttpUrl | None = Field(
        default=None,
        validation_alias=AliasChoices(
            "OTEL_EXPORTER_OTLP_TRACES_ENDPOINT", "OTEL_EXPORTER_OTLP_ENDPOINT"
        ),
    )
    """Only whether there is one: the exporter reads the same variables itself."""
    protocol: Literal["http/protobuf"] = Field(
        default="http/protobuf", validation_alias="OTEL_EXPORTER_OTLP_PROTOCOL"
    )
    content: bool = Field(default=False, validation_alias="IQ_TRACE_CONTENT")

    @field_validator("content")
    @classmethod
    def _own_machine_only(cls, content: bool, info: ValidationInfo) -> bool:
        if content and info.data.get("environment") != "development":
            msg = (
                "IQ_TRACE_CONTENT puts prompts and replies on traces: it is allowed "
                "only with ENVIRONMENT=development"
            )
            raise ValueError(msg)
        return content


@dataclass
class _State:
    tracer: trace.Tracer = field(default_factory=trace.NoOpTracer)
    content: bool = False


_state = _State()


def _provider() -> TracerProvider:
    name = os.environ.get("OTEL_SERVICE_NAME") or SERVICE
    # Phoenix files traces by project, named by the second attribute.
    return TracerProvider(
        resource=Resource.create(
            {SERVICE_NAME: name, "openinference.project.name": name}
        )
    )


def configure() -> bool:
    """Once at startup: send spans to the endpoint set, in batches from a thread of their
    own. False with none set: tracing stays off. Spans still queued go at exit.

    Raises:
        pydantic.ValidationError: A setting is malformed, or ``IQ_TRACE_CONTENT`` is on
            outside development.
    """
    settings = TraceSettings()
    if settings.endpoint is None:
        return False
    provider = _provider()
    provider.add_span_processor(BatchSpanProcessor(OTLPSpanExporter()))
    _state.tracer, _state.content = provider.get_tracer("core"), settings.content
    return True


@contextmanager
def recorded(*, content: bool = False) -> Generator[InMemorySpanExporter]:
    """For tests: the spans made inside the block, kept in memory."""
    spans, provider = InMemorySpanExporter(), _provider()
    provider.add_span_processor(SimpleSpanProcessor(spans))
    before = (_state.tracer, _state.content)
    _state.tracer, _state.content = provider.get_tracer("core"), content
    try:
        yield spans
    finally:
        _state.tracer, _state.content = before


@contextmanager
def _span(
    name: str, attributes: Mapping[str, Value | None], context: Context | None = None
) -> Generator[trace.Span]:
    """A span under the current one, or under ``context``'s. An error that escapes marks
    it with the error's class; OpenTelemetry's own way records the text too."""
    span = _state.tracer.start_span(
        name,
        context=context,
        attributes={k: v for k, v in attributes.items() if v is not None},
    )
    with trace.use_span(
        span, end_on_exit=True, record_exception=False, set_status_on_exception=False
    ):
        try:
            yield span
        except BaseException as error:
            span.set_status(trace.StatusCode.ERROR)
            span.set_attribute("error.type", type(error).__name__)
            raise


@contextmanager
def job(
    name: str, traceparent: str | None, *, cr_id: str | None = None
) -> Generator[str]:
    """One queued job: a trace of its own, or part of the caller's when the request that
    queued it carried a W3C ``traceparent``. Yields the trace ID, tracing on or off: the
    job's log lines and ``agent_run`` rows carry it, so each leads to the others."""
    parent = TraceContextTextMapPropagator().extract(
        {"traceparent": traceparent} if traceparent else {}, Context()
    )
    attributes = {
        "openinference.span.kind": "CHAIN",  # GenAI has no name for a job; Phoenix does
        "gen_ai.conversation.id": cr_id,  # groups a change request's traces
    }
    with _span(name, attributes, parent) as span:
        made = span.get_span_context()
        yield (
            trace.format_trace_id(made.trace_id) if made.is_valid else uuid.uuid4().hex
        )


@contextmanager
def agent(name: str, version: str) -> Generator[None]:
    """One agent run, its retry included."""
    attributes = {
        "gen_ai.operation.name": "invoke_agent",
        "gen_ai.agent.name": name,
        "gen_ai.agent.version": version,
    }
    with _span(f"invoke_agent {name}", attributes):
        yield


@dataclass(frozen=True)
class ModelCall:
    span: trace.Span

    def text(self, which: Literal["input", "output"], value: object) -> None:
        if _state.content:
            text = value if isinstance(value, str) else json.dumps(value, default=str)
            self.span.set_attribute(f"{which}.value", text)

    def used(
        self,
        *,
        model: str | None,
        tokens_in: int,
        tokens_out: int,
        cost_usd: float,
        tries: int,
    ) -> None:
        """What answered, and what it took."""
        self.span.set_attributes(
            {
                "gen_ai.usage.input_tokens": tokens_in,
                "gen_ai.usage.output_tokens": tokens_out,
                "iq.cost_usd": cost_usd,
                "iq.tries": tries,
            }
        )
        if model:
            self.span.set_attribute("gen_ai.response.model", model)
            self.span.set_attribute("llm.model_name", model)  # what Phoenix prices by


@contextmanager
def model_call(
    operation: Literal["chat", "embeddings"], alias: str, given: object
) -> Generator[ModelCall]:
    """One call through ``core.llm``, the Router's tries included. ``alias`` is the
    model's name here, as everywhere (AGENTS.md, rule 2)."""
    attributes = {
        "gen_ai.operation.name": operation,
        "gen_ai.request.model": alias,
    }
    with _span(f"{operation} {alias}", attributes) as span:
        call = ModelCall(span)
        call.text("input", given)
        yield call
