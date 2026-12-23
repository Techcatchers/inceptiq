"""Runs an ``AgentSpec`` on ADK (PRD 14 §1, §4): the only place an agent becomes an ADK
``LlmAgent``. Structured output only: the reply is parsed into the spec's schema, and an
invalid reply gets one retry with the error appended (14 §4) before it is reported.
"""

import json
from collections.abc import Callable, Mapping
from dataclasses import dataclass

from google.adk.agents import LlmAgent
from google.adk.agents.readonly_context import ReadonlyContext
from google.adk.runners import InMemoryRunner
from google.genai import types
from pydantic import BaseModel, ValidationError

from core import llm, tracing
from core.agents.clip import CLIPPED
from core.agents.runtime import AliasLlm
from core.logging import get_logger

log = get_logger("core.agents.runtime")

RETRY_NOTE = (
    "\n\nYour previous reply didn't match the required JSON schema or its rules: "
    "{error}\nReply again with JSON that matches them."
)


@dataclass(frozen=True)
class AgentSpec[T: BaseModel]:
    """An agent, declared without ADK: what it is, which model alias it runs on and the
    schema its one reply must match. No tools and no sub-agents yet (ADR 0004 §4)."""

    name: str
    version: str
    model: str
    """A ``config/models.yaml`` alias."""
    output_schema: type[T]
    max_output_tokens: int | None = None
    """A cap on the reply; ``None`` leaves the model's own."""


@dataclass(frozen=True)
class Result[T: BaseModel]:
    output: T
    attempts: int
    meter: llm.Meter
    refused: tuple[str, ...] = ()
    """Why each refused reply was refused, in order (the schema's or ``check``'s
    problems): the first when the retry was taken, both when the first was kept."""
    clipped: tuple[str, ...] = ()
    """The fields of the reply returned whose prose was clipped to its cap
    (``core.agents.clip``), by name, once each time."""


@dataclass(frozen=True)
class Shape:
    """A reply's shape, never its text (PRD 16): why a reply didn't parse, for the log.
    An empty one that stopped on ``MAX_TOKENS`` thought to the end of its cap."""

    chars: int
    """Its length, stripped: 0 when the model replied nothing."""
    finish: str | None
    """The provider's finish reason (``STOP``, ``MAX_TOKENS``…), when it gave one."""


class SchemaInvalidError(Exception):
    """Two replies in a row didn't match the schema: a finding, never a guess."""

    def __init__(
        self,
        errors: str,
        meter: llm.Meter,
        refused: tuple[str, ...] = (),
        shapes: tuple[Shape, ...] = (),
    ) -> None:
        super().__init__(errors)
        self.meter = meter
        self.refused = refused
        """Both replies' problems, in order."""
        self.shapes = shapes
        """Both replies' shapes, in order."""


def build(spec: AgentSpec[BaseModel], instruction: str) -> LlmAgent:
    """The ADK agent for ``spec``: for ``run`` and for the eval harness."""

    def provide(_context: ReadonlyContext) -> str:
        return instruction  # a provider, so ADK never templates the prompt's braces

    config = (
        types.GenerateContentConfig(
            max_output_tokens=llm.reply_cap(spec.model, spec.max_output_tokens)
        )
        if spec.max_output_tokens
        else None
    )
    # ADK's ``output_schema`` becomes LiteLLM's ``response_format``. The ``workhorse``
    # alias's adapter emulates that by forcing ``tool_choice``, which the model refuses
    # (400), so it goes only to an alias ``config/models.yaml`` opts in
    # (``llm.native_schema``). The prompt carries the schema either way, and ``run``
    # validates every reply (one retry).
    return LlmAgent(
        name=spec.name,
        model=AliasLlm(spec.model),
        instruction=provide,
        generate_content_config=config,
        output_schema=spec.output_schema if llm.native_schema(spec.model) else None,
        disallow_transfer_to_parent=True,
        disallow_transfer_to_peers=True,
    )


async def _reply(
    spec: AgentSpec[BaseModel], instruction: str, message: str
) -> tuple[str, Shape]:
    """The final reply's text, its thought parts left out (a model's thinking, which
    ADK puts before the answer), and its shape."""
    agent = build(spec, instruction)
    runner = InMemoryRunner(agent=agent, app_name=spec.name)
    session = await runner.session_service.create_session(
        app_name=spec.name, user_id="inceptiq"
    )
    content = types.Content(role="user", parts=[types.Part(text=message)])
    text, finish = "", None
    async for event in runner.run_async(
        user_id="inceptiq", session_id=session.id, new_message=content
    ):
        if event.is_final_response():
            finish = event.finish_reason.name if event.finish_reason else finish
            parts = event.content.parts if event.content else None
            if parts:  # a later final event with no parts never wipes the answer
                text = "".join(p.text or "" for p in parts if not p.thought)
    return text, Shape(len(text.strip()), finish)


def _summary(error: ValidationError) -> str:
    return "; ".join(
        f"{'.'.join(str(p) for p in e['loc']) or '<root>'}: {e['msg']}"
        for e in error.errors()[:10]
    )


def unfenced(reply: str) -> str:
    """The reply without one surrounding Markdown code fence (```json … ```), which a
    model may add around the JSON object it was asked for; and when that isn't JSON,
    its text from the first ``{`` to the last ``}``: an object with prose around it
    (0.6.1, SIM-0035). The schema still validates whatever this returns."""
    text = reply.strip()
    if text.startswith("```") and text.endswith("```"):
        text = text[3:-3]
        text = text[text.find("\n") + 1 :] if "\n" in text else text
    try:
        json.loads(text)
    except ValueError, RecursionError:
        start, end = text.find("{"), text.rfind("}")
        if 0 <= start < end:
            return text[start : end + 1]
    return text


type Check[T] = Callable[[T], str | None]
"""A rule the schema can't state: ``None`` when the reply keeps it, else the problem."""


class CheckRefused(str):
    """A problem a ``Check`` found, where a plain ``str`` is the schema's: the retry's
    ``agent.retry`` line names which, never the text (it can quote the reply)."""

    __slots__ = ()


@dataclass(frozen=True)
class _Parsed[T: BaseModel]:
    output: T
    clipped: tuple[str, ...]


def _parse[T: BaseModel](
    spec: AgentSpec[T],
    reply: str,
    context: Mapping[str, object] | None,
    check: Check[T] | None,
) -> _Parsed[T] | str:
    """The reply as ``T`` with the fields it clipped (its own list, so a refused reply's
    clips never count), or what's wrong with it."""
    seen: list[str] = []
    try:
        output = spec.output_schema.model_validate_json(
            unfenced(reply), context={**(context or {}), CLIPPED: seen}
        )
    except ValidationError as error:
        return _summary(error)
    problem = check(output) if check else None
    return _Parsed(output, tuple(seen)) if problem is None else CheckRefused(problem)


async def run[T: BaseModel](
    spec: AgentSpec[T],
    instruction: str,
    message: str,
    *,
    context: Mapping[str, object] | None = None,
    check: Check[T] | None = None,
    last: Check[T] | None = None,
) -> Result[T]:
    """One structured reply from ``spec``, metered. ``context`` reaches the schema's
    validators; ``check`` applies rules beyond the schema. Either failing gets the one
    retry, with the problem appended (14 §4). ``last``, when given, replaces ``check``
    on the retry, the last reply: rules a caller can waive rather than refuse the
    reply for (PROTOLAB's database map, which falls back instead; a draft, which is
    dropped). A first reply that failed ``check`` but passes ``last`` is kept: when
    the retry fails, it is returned (``attempts`` 2) and the caller waives what
    ``last`` left out, so a waivable rule never costs the reply.

    Raises:
        SchemaInvalidError: the reply and its one retry both failed.
        Exception: the model call failed (the router has already retried it).
    """
    with tracing.agent(spec.name, spec.version), llm.metered() as meter:
        reply, shape = await _reply(spec, instruction, message)  # pyright: ignore[reportArgumentType]
        first = _parse(spec, reply, context, check)
        if not isinstance(first, str):
            return Result(first.output, 1, meter, clipped=first.clipped)
        kept = _parse(spec, reply, context, last) if last else first
        kind = "check_refused" if isinstance(first, CheckRefused) else "schema_invalid"
        attrs = {"agent": spec.name, "model": spec.model, "kind": kind, "attempt": 2}
        log.info("agent.retry", outcome="retry", attrs=attrs)
        llm.refused(first)  # the run's ``agent_run.refusals`` and ``refused``
        note = RETRY_NOTE.format(error=first)
        reply, again = await _reply(spec, instruction, message + note)  # pyright: ignore[reportArgumentType]
        second = _parse(spec, reply, context, last or check)
        if not isinstance(second, str):
            return Result(second.output, 2, meter, (first,), second.clipped)
        llm.refused(second, again=False)  # the last reply: kept, never asked again
        if not isinstance(kept, str):
            return Result(kept.output, 2, meter, (first, second), kept.clipped)
        raise SchemaInvalidError(second, meter, (first, second), (shape, again))
