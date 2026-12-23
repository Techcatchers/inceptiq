"""The sandbox facade (ADR 0012 §2): the only way core runs PROTOLAB's model-written code,
over ``core.http``, on the no-egress ``sandbox`` service. Both sides of a run are untrusted.

Before sending, :func:`check` refuses imports outside the allow-list, reflection, frames,
private attributes and numeric literals other than 0, 1 and -1 (every other constant is
a cited parameter, ADR 0012 §3). **It is a lint for honest models, not a guarantee**: a
model set on hiding a constant (``len("xxxxxxxx")``) can. Security rests on the service
(container, rlimits, audit hook); "0 rules guessed" on the cites and the exercises check.

After, each result must carry exactly the declared outputs, each of its type, or that
call fails. **What comes back is untrusted data:** ``trace`` (capped at ``TRACE_CHARS``
and ``TRACE_DEPTH``) and ``error`` are written by code steered by records and request
text, so anything that shows them or prompts with them delimits them as data.

Only ``core.cr.prototype``, ``rederive`` and ``guess`` may import this (§8.3, a contract).
Logs carry counts and kinds only, never code, records, params, outputs or error text."""

import asyncio
import json
from collections.abc import Iterable, Sequence
from contextlib import suppress
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal, InvalidOperation
from typing import Literal, TypedDict, cast

from core import http
from core.logging import get_logger
from core.sandbox_lint import (
    ALLOWED_IMPORTS,
    ALLOWED_NUMBER_TEXT,
    ALLOWED_NUMBERS,
    FORBIDDEN_ATTRS,
    FORBIDDEN_NAMES,
    MAX_CODE,
    NUMBER_CALLS,
    NUMBER_TEXT,
    check,
)

__all__ = [  # the lint is core.sandbox_lint's, re-exported here for every caller
    "ALLOWED_IMPORTS",
    "ALLOWED_NUMBERS",
    "ALLOWED_NUMBER_TEXT",
    "FORBIDDEN_ATTRS",
    "FORBIDDEN_NAMES",
    "MAX_CODE",
    "NUMBER_CALLS",
    "NUMBER_TEXT",
    "RECORD_DEPTH",
    "Call",
    "CallResult",
    "CodeRefused",
    "Output",
    "OutputValue",
    "RunResult",
    "Sandbox",
    "SandboxError",
    "check",
]

MAX_CALLS = 500  # calls to one request: more are sent in batches
REQUEST_TIMEOUT_S = 15.0  # the service kills a run at 5 s
ERROR_CHARS = 300
TRACE_CHARS = 8_000  # a trace over this, as JSON, is dropped
TRACE_DEPTH = 8
RECORD_DEPTH = 32  # a record or params nested deeper fails its own call
TRACE_DROPPED = "trace over the cap: dropped"

type OutputType = Literal["int", "decimal", "str", "date", "bool", "enum"]
type OutputValue = int | Decimal | str | date | bool

log = get_logger("sandbox")


class Call(TypedDict):
    record: dict[str, object]
    params: dict[str, object]


@dataclass(frozen=True)
class Output:
    """One declared output of the code (the frame's ``outputs``)."""

    name: str
    type: OutputType


@dataclass(frozen=True)
class CallResult:
    """One call's outcome: ``outputs`` and ``trace``, or ``error``."""

    outputs: dict[str, OutputValue] | None = None
    trace: object = None
    error: str | None = None


@dataclass(frozen=True)
class RunResult:
    results: list[CallResult] = field(default_factory=list[CallResult])
    elapsed_ms: int = 0


class CodeRefused(Exception):  # noqa: N818 - a refusal, not a fault
    """The AST check refused the code; nothing was sent. ``problems`` says why, one
    line each, for the model's retry."""

    def __init__(self, problems: list[str]) -> None:
        super().__init__(f"{len(problems)} problems")
        self.problems = problems


class SandboxError(Exception):
    """The service didn't answer a run: unreachable, an error status, or an answer
    that isn't one result per call."""


def _value(raw: object, kind: OutputType) -> OutputValue:
    """``raw`` as a ``kind``, or ValueError. JSON gives decimals as numbers or strings,
    dates as ISO strings."""
    if kind == "int" and type(raw) is int:
        return raw
    if kind == "bool" and type(raw) is bool:
        return raw
    if kind in ("str", "enum") and type(raw) is str:
        return raw
    if kind == "date" and type(raw) is str:
        return date.fromisoformat(raw)
    if kind == "decimal" and type(raw) in (int, float, str):
        with suppress(InvalidOperation):
            number = Decimal(str(raw))
            if number.is_finite():
                return number
    raise ValueError(kind)


def _too_deep(value: object, limit: int) -> bool:
    # walked without recursion: json's RecursionError depends on the platform's C stack
    stack: list[tuple[object, int]] = [(value, 1)]
    while stack:
        item, depth = stack.pop()
        if isinstance(item, dict | list):
            if depth > limit:
                return True
            kids = cast(
                "Iterable[object]", item.values() if isinstance(item, dict) else item
            )
            stack += [(v, depth + 1) for v in kids]
    return False


def _capped(trace: object) -> object:
    # nested past TRACE_DEPTH or longer than TRACE_CHARS: dropped (data, never instructions)
    too_big = _too_deep(trace, TRACE_DEPTH) or len(json.dumps(trace)) > TRACE_CHARS
    return TRACE_DROPPED if too_big else trace


def _unsendable(call: Call) -> str | None:
    """Why ``call`` can't go out as JSON (too deep, an int over 4300 digits, not JSON),
    so a poisoned record fails its own call, not the batch."""
    if _too_deep(call, RECORD_DEPTH):
        return "the record or params can't be sent: nested too deep"
    try:
        json.dumps(call, allow_nan=False)
    except (ValueError, RecursionError, TypeError) as exc:
        return f"the record or params can't be sent: {type(exc).__name__}"
    return None


def _result(item: object, outputs: Sequence[Output]) -> CallResult:
    """One untrusted result, validated against the declared outputs."""
    if not isinstance(item, dict):
        return CallResult(error="malformed result")
    fields = cast("dict[str, object]", item)
    if "error" in fields:
        error = fields["error"]
        text = error if isinstance(error, str) else "malformed result"
        return CallResult(error=text[:ERROR_CHARS])
    got = fields.get("outputs")
    names = [o.name for o in outputs]
    if not isinstance(got, dict) or sorted(cast("dict[str, object]", got)) != sorted(
        names
    ):
        return CallResult(error=f"malformed result: outputs must be {names}")
    raw = cast("dict[str, object]", got)
    values: dict[str, OutputValue] = {}
    for output in outputs:
        try:
            values[output.name] = _value(raw[output.name], output.type)
        except ValueError:
            return CallResult(
                error=f"malformed result: {output.name} is not a {output.type}"
            )
    return CallResult(outputs=values, trace=_capped(fields.get("trace")))


class Sandbox:
    """The client. Build it at boot: no URL fails there, not on PROTOLAB's first run."""

    def __init__(self, url: str | None) -> None:
        if url is None:
            msg = "IQ_SANDBOX_URL is required: PROTOLAB runs its code in the sandbox"
            raise RuntimeError(msg)
        self._url = f"{url.removesuffix('/')}/run"
        # Note: one request in flight per process, since the service runs one at a
        # time anyway; runs queue here (up to 5 s each). More sandbox replicas and a
        # semaphore sized to them, if PROTOLAB's runs ever wait on each other.
        self._lock = asyncio.Lock()

    async def _post(
        self, code: str, entry: str, calls: Sequence[Call]
    ) -> tuple[list[object], int]:
        body = {"code": code, "entry": entry, "calls": list(calls)}
        try:
            res = await http.send(
                "POST",
                self._url,
                headers={},
                json_body=body,
                request_timeout=REQUEST_TIMEOUT_S,
            )
        except http.HttpError as exc:
            msg = "the sandbox is unreachable"
            raise SandboxError(msg) from exc
        if res.status != 200:
            msg = f"the sandbox answered {res.status}"
            raise SandboxError(msg)
        results, elapsed = res.body.get("results"), res.body.get("elapsed_ms")
        if not isinstance(results, list):
            msg = "the sandbox's answer has no results"
            raise SandboxError(msg)
        items = cast("list[object]", results)
        if len(items) != len(calls):
            msg = "the sandbox's answer isn't one result per call"
            raise SandboxError(msg)
        return items, elapsed if type(elapsed) is int else 0

    async def _fitting(
        self, code: str, entry: str, calls: Sequence[Call]
    ) -> tuple[list[object], int]:
        """One batch, halved and sent again while the whole of it overflows the
        service's stdout cap: the cap is per request, so a sweep of small results can
        pass it together (CR-1061, SIM-0031). A single call still too large keeps its
        ``output_too_large``: that's the code's own flood."""
        items, ms = await self._post(code, entry, calls)
        flooded = all(i == {"error": "output_too_large"} for i in items)
        if len(calls) < 2 or not flooded:
            return items, ms
        half = len(calls) // 2
        first, ms1 = await self._fitting(code, entry, calls[:half])
        rest, ms2 = await self._fitting(code, entry, calls[half:])
        return first + rest, ms + ms1 + ms2

    async def _send_all(
        self,
        code: str,
        entry: str,
        calls: Sequence[Call],
        outputs: Sequence[Output],
    ) -> tuple[list[CallResult], int]:
        results: list[CallResult] = []
        elapsed_ms = 0
        for start in range(0, len(calls), MAX_CALLS):
            batch = calls[start : start + MAX_CALLS]
            items, ms = await self._fitting(code, entry, batch)
            results += [_result(item, outputs) for item in items]
            elapsed_ms += ms
        return results, elapsed_ms

    async def run(
        self,
        code: str,
        entry: str,
        calls: Sequence[Call],
        outputs: Sequence[Output],
    ) -> RunResult:
        """Run ``entry`` once per call, ``MAX_CALLS`` to a request.

        Raises:
            CodeRefused: :func:`check` refused the code; nothing was sent.
            SandboxError: The service didn't answer a batch.
        """
        problems = check(code, entry)
        if problems:
            log.info(
                "sandbox.refused", outcome="denied", attrs={"problems": len(problems)}
            )
            raise CodeRefused(problems)
        unsendable = [_unsendable(call) for call in calls]
        sendable = [c for c, why in zip(calls, unsendable, strict=True) if why is None]
        try:
            async with self._lock:
                sent, elapsed_ms = await self._send_all(code, entry, sendable, outputs)
        except SandboxError as exc:
            log.error(
                "sandbox.run",
                outcome="error",
                error={"kind": type(exc).__name__},
                attrs={"calls": len(calls)},
            )
            raise
        answers = iter(sent)
        results = [
            next(answers) if why is None else CallResult(error=why)
            for why in unsendable
        ]
        failed = sum(r.error is not None for r in results)
        log.info(
            "sandbox.run",
            outcome="ok",
            duration_ms=elapsed_ms,
            attrs={"calls": len(calls), "failed": failed},
        )
        return RunResult(results=results, elapsed_ms=elapsed_ms)
