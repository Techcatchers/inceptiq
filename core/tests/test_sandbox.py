"""The sandbox facade (ADR 0012 §2): the AST check before sending, and every result
validated as untrusted. The service itself is attacked in test_sandbox_attacks.py."""

import asyncio
from datetime import date
from decimal import Decimal

import pytest
from hypothesis import given
from hypothesis import strategies as st
from pydantic import ValidationError

from core import http, sandbox
from core.agents.protolab import constants_check
from core.logging import captured
from core.sandbox import (
    RECORD_DEPTH,
    Call,
    CodeRefused,
    Output,
    Sandbox,
    SandboxError,
    check,
)
from core.settings import Settings
from sandbox import child

pytestmark = pytest.mark.anyio

DISCOUNT = """
from decimal import Decimal

def run(record, params):
    amount = Decimal(record["amount"])
    rate = Decimal(params["rate"])
    eligible = amount >= Decimal(params["threshold"])
    discount = amount * rate if eligible else Decimal(0)
    return {"outputs": {"discount": discount, "eligible": eligible},
            "trace": [f"{amount:>10} at {rate}"]}
"""
OUTPUTS = [Output("discount", "decimal"), Output("eligible", "bool")]
CALL: Call = {"record": {"amount": "SECRET-RECORD"}, "params": {"rate": "0.1"}}


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


def body(code: str) -> str:
    return f"def run(record, params):\n{code}\n"


def test_a_plain_discount_passes() -> None:
    assert check(DISCOUNT, "run") == []


@pytest.mark.parametrize(
    ("code", "says"),
    [
        ("import os\n" + body("    return {}"), "import of os"),
        ("from subprocess import run as r\n" + body("    return {}"), "subprocess"),
        ("import ctypes\n" + body("    return {}"), "ctypes"),
        ("from . import x\n" + body("    return {}"), "relative imports"),
        (body("    return eval(params['e'])"), "eval is not allowed"),
        (body("    exec(params['e'])"), "exec is not allowed"),
        (body("    compile(params['e'], params['f'], params['g'])"), "compile"),
        (body("    open(params['p'])"), "open is not allowed"),
        (body("    __import__(params['m'])"), "__import__ is not allowed"),
        (body("    return globals()"), "globals is not allowed"),
        (body("    return getattr(record, params['a'])"), "getattr is not allowed"),
        (body("    return vars(record)"), "vars is not allowed"),
        (body("    return __builtins__"), "__builtins__ is not allowed"),
        (body("    return ().__class__.__base__.__subclasses__()"), "__class__"),
        (body("    return record.__dict__"), "__dict__"),
        (body("    g = (x for x in record)\n    return g.gi_frame"), "gi_frame"),
        ("import dataclasses\n" + body("    return dataclasses.sys"), "sys"),
        (
            body(
                "    match record:\n        case object(__class__=c):\n            return c"
            ),
            "attribute __class__",
        ),
        (body("    return record['amount'] * 0.08"), "numeric literal 0.08"),
        (body("    return record['amount'] * 2"), "numeric literal 2"),
        (body("    return record['amount'] - 5"), "numeric literal 5"),
        (body("    return 1j"), "numeric literal 1j"),
        (body("    from decimal import Decimal\n    return Decimal('0.08')"), "'0.08'"),
        (body("    return record['rate'] == '8%'"), "'8%'"),
        ("def run(record, params) return 1", "doesn't parse"),
        ("def other(record, params):\n    return {}", "define run(record, params)"),
        ("class run:\n    pass", "define run(record, params)"),
        # The audit's payloads: an expression in a format spec is checked.
        (
            body("    f\"{0:{(g := run.__globals__['__builtins__'])}}\""),
            "attribute __globals__",
        ),
        (body('    f"{0:{(rate := 0.08)}}"'), "numeric literal 0.08"),
        ("import statistics\n" + body("    return statistics.random._os"), "_os"),
        (
            "import typing\n" + body("    return typing.operator.attrgetter"),
            "attribute operator",
        ),
        ("import dataclasses\n" + body("    return dataclasses.types"), "types"),
        (body("    return record._asdict()"), "attribute _asdict"),
        (body("    return record['a'] * (1 + 1)"), "an operation on constants"),
        (body("    return record['a'] * (True + True)"), "an operation on constants"),
        (body("    return record['a'] * +1"), "an operation on constants"),
        (body("    return record['a'] * int('0x8', 0)"), "int() on a string"),
        (body("    return float('8e-2')"), "float() on a string"),
        (body("    return decimal.Decimal('0')"), "Decimal() on a string"),
        (body("    return record['a'] * ord('P')"), "ord is not allowed"),
        (body("    return chr(params['c'])"), "chr is not allowed"),
        (body("    return record['n'] == '0x8'"), "'0x8'"),
        (body("    return record['n'] == '\u0660.\u0660\u0668'"), "in a string"),
    ],
)
def test_refused(code: str, says: str) -> None:
    problems = check(code, "run")
    assert problems, code
    assert any(says in p for p in problems), problems


def test_problems_name_their_line() -> None:
    assert check("import os\n\n" + body("    return 2"), "run") == [
        "line 1: import of os is not allowed",
        "line 4: numeric literal 2: make it a parameter",
    ]


@pytest.mark.parametrize(
    "code",
    [
        body("    return record['a'] * -1 + 0 - 1"),
        body("    return 1.0 if True else None"),
        body("    return f\"{record['a']:10.2f}\""),  # a format spec is layout
        body("    return {'n': '1', 'm': '-1', 'z': '0', 'tier': 'A1'}"),
        "from collections.abc import Mapping\nimport typing\n"
        + body("    return typing.cast(Mapping, record)"),
        "from dataclasses import dataclass\n@dataclass\nclass P:\n    a: int\n"
        + "    def __init__(self):\n        pass\n"
        + body("    return P().a"),
    ],
)
def test_allowed(code: str) -> None:
    assert check(code, "run") == []


@given(st.integers())
def test_only_zero_and_one_survive(n: int) -> None:
    refused = bool(check(body(f"    return {n}"), "run"))
    assert refused == (abs(n) > 1)


@pytest.mark.parametrize("entry", ["_run", "", "run()", "__init__"])
def test_entry_is_a_public_name(entry: str) -> None:
    assert "public function name" in check(DISCOUNT, entry)[0]


def test_code_over_the_cap_is_refused() -> None:
    assert "over" in check("#" * (sandbox.MAX_CODE + 1), "run")[0]


def test_the_allow_lists_match_the_service() -> None:
    assert child.ALLOWED_MODULES == sandbox.ALLOWED_IMPORTS
    assert set(child.REMOVED_BUILTINS) <= sandbox.FORBIDDEN_NAMES


def test_check_11_reads_numbers_as_the_lint_does() -> None:
    """PROTOLAB's check 11 can't import the sandbox: it holds the lint's two lists."""
    assert constants_check.NUMBER_CALLS == sandbox.NUMBER_CALLS
    assert constants_check.ALLOWED_NUMBERS == sandbox.ALLOWED_NUMBERS


def test_no_url_fails_at_construction() -> None:
    with pytest.raises(RuntimeError, match="IQ_SANDBOX_URL is required"):
        Sandbox(None)


def test_the_url_must_be_an_origin() -> None:
    with pytest.raises(ValidationError):
        Settings(sandbox_url="http://sandbox:8080/run?x=1")
    assert Settings(sandbox_url="http://sandbox:8080/").sandbox_url == (
        "http://sandbox:8080"
    )


class FakeService:
    """Answers each POST with the next canned result, and keeps what was sent."""

    def __init__(self, *answers: http.HttpResult | Exception) -> None:
        self.answers = list(answers)
        self.sent: list[dict[str, object]] = []

    async def __call__(
        self,
        method: str,
        url: str,
        *,
        headers: dict[str, str],
        request_timeout: float,
        json_body: dict[str, object],
    ) -> http.HttpResult:
        assert (method, url, headers) == ("POST", "http://sandbox:8080/run", {})
        del request_timeout
        self.sent.append(json_body)
        answer = self.answers.pop(0)
        if isinstance(answer, Exception):
            raise answer
        return answer


def ok(*results: object) -> http.HttpResult:
    return http.HttpResult(200, {"results": list(results), "elapsed_ms": 7})


def fake(
    monkeypatch: pytest.MonkeyPatch, *answers: http.HttpResult | Exception
) -> FakeService:
    service = FakeService(*answers)
    monkeypatch.setattr(http, "send", service)
    return service


async def test_results_are_validated_against_the_outputs(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    fake(
        monkeypatch,
        ok(
            {"outputs": {"discount": "150.0", "eligible": True}, "trace": ["t"]},
            {"outputs": {"discount": 0, "eligible": False}, "trace": None},
            {"error": "KeyError: 'amount'"},
            {"outputs": {"discount": "1"}},  # an output missing
            {"outputs": {"discount": "1", "eligible": True, "extra": 1}},
            {"outputs": {"discount": "NaN", "eligible": True}},
            {"outputs": {"discount": "1", "eligible": "yes"}},
            ["not", "a", "result"],
            {"error": {"not": "text"}},
        ),
    )
    run = await Sandbox("http://sandbox:8080/").run(
        DISCOUNT, "run", [CALL] * 9, OUTPUTS
    )
    first, second, *failed = run.results
    assert first.outputs == {"discount": Decimal("150.0"), "eligible": True}
    assert first.trace == ["t"]
    assert second.outputs == {"discount": Decimal(0), "eligible": False}
    assert [r.error for r in failed] == [
        "KeyError: 'amount'",
        "malformed result: outputs must be ['discount', 'eligible']",
        "malformed result: outputs must be ['discount', 'eligible']",
        "malformed result: discount is not a decimal",
        "malformed result: eligible is not a bool",
        "malformed result",
        "malformed result",
    ]
    assert all(r.outputs is None for r in failed)
    assert run.elapsed_ms == 7


@pytest.mark.parametrize(
    ("kind", "raw", "value"),
    [
        ("int", 3, 3),
        ("str", "x", "x"),
        ("enum", "gold", "gold"),
        ("date", "2026-11-15", date(2026, 11, 15)),
        ("decimal", 0.5, Decimal("0.5")),
    ],
)
async def test_each_type(
    monkeypatch: pytest.MonkeyPatch,
    kind: sandbox.OutputType,
    raw: object,
    value: object,
) -> None:
    fake(monkeypatch, ok({"outputs": {"x": raw}}))
    run = await Sandbox("http://sandbox:8080").run(
        DISCOUNT, "run", [CALL], [Output("x", kind)]
    )
    assert run.results[0].outputs == {"x": value}


@pytest.mark.parametrize(
    ("kind", "raw"),
    [
        ("int", True),
        ("int", 1.5),
        ("date", "15/11/2026"),
        ("decimal", "1/3"),
        ("bool", 1),
    ],
)
async def test_a_wrong_type_fails_the_call(
    monkeypatch: pytest.MonkeyPatch, kind: sandbox.OutputType, raw: object
) -> None:
    fake(monkeypatch, ok({"outputs": {"x": raw}}))
    run = await Sandbox("http://sandbox:8080").run(
        DISCOUNT, "run", [CALL], [Output("x", kind)]
    )
    assert run.results[0].error == f"malformed result: x is not a {kind}"


async def test_calls_go_in_batches_of_500(monkeypatch: pytest.MonkeyPatch) -> None:
    result = {"outputs": {"discount": 1, "eligible": True}}
    service = fake(monkeypatch, ok(*[result] * 500), ok(*[result] * 220))
    run = await Sandbox("http://sandbox:8080").run(
        DISCOUNT, "run", [CALL] * 720, OUTPUTS
    )
    assert [len(s["calls"]) for s in service.sent] == [500, 220]  # pyright: ignore[reportArgumentType]
    assert len(run.results) == 720
    assert run.elapsed_ms == 14


async def test_no_calls_sends_nothing(monkeypatch: pytest.MonkeyPatch) -> None:
    service = fake(monkeypatch)
    assert (
        await Sandbox("http://sandbox:8080").run(DISCOUNT, "run", [], OUTPUTS)
    ).results == []
    assert service.sent == []


async def test_refused_code_is_never_sent(monkeypatch: pytest.MonkeyPatch) -> None:
    service = fake(monkeypatch)
    with captured() as lines, pytest.raises(CodeRefused) as refused:
        await Sandbox("http://sandbox:8080").run(
            "import os\n" + DISCOUNT, "run", [CALL], OUTPUTS
        )
    assert refused.value.problems == ["line 1: import of os is not allowed"]
    assert service.sent == []
    assert lines == [
        {
            "event": "sandbox.refused",
            "outcome": "denied",
            "attrs": {"problems": 1},
            "log_level": "info",
        }
    ]


@pytest.mark.parametrize(
    "answer",
    [
        http.HttpError("connect refused"),
        http.HttpResult(400, {"error": "calls must be a list"}),
        http.HttpResult(200, {"elapsed_ms": 1}),
        http.HttpResult(200, {"results": [], "elapsed_ms": 1}),
    ],
)
async def test_a_broken_answer_raises(
    monkeypatch: pytest.MonkeyPatch, answer: http.HttpResult | Exception
) -> None:
    fake(monkeypatch, answer)
    with captured() as lines, pytest.raises(SandboxError):
        await Sandbox("http://sandbox:8080").run(DISCOUNT, "run", [CALL], OUTPUTS)
    assert lines[0]["event"] == "sandbox.run"
    assert lines[0]["outcome"] == "error"


async def test_logs_carry_counts_never_contents(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    fake(monkeypatch, ok({"error": "ValueError: SECRET-RECORD"}))
    with captured() as lines:
        await Sandbox("http://sandbox:8080").run(DISCOUNT, "run", [CALL], OUTPUTS)
    assert lines == [
        {
            "event": "sandbox.run",
            "outcome": "ok",
            "duration_ms": 7,
            "attrs": {"calls": 1, "failed": 1},
            "log_level": "info",
        }
    ]
    assert "SECRET" not in repr(lines)
    assert "Decimal" not in repr(lines)


@pytest.mark.parametrize(
    ("trace", "kept"),
    [
        (["a", {"b": [1, 2]}], True),
        ([[[[[[[["eight deep"]]]]]]]], True),
        ([[[[[[[[["nine deep"]]]]]]]]], False),
        ("x" * sandbox.TRACE_CHARS, False),
    ],
)
async def test_traces_are_capped(
    monkeypatch: pytest.MonkeyPatch, trace: object, kept: bool
) -> None:
    fake(
        monkeypatch, ok({"outputs": {"discount": 1, "eligible": True}, "trace": trace})
    )
    run = await Sandbox("http://sandbox:8080").run(DISCOUNT, "run", [CALL], OUTPUTS)
    assert run.results[0].trace == (trace if kept else sandbox.TRACE_DROPPED)


async def test_a_poisoned_record_fails_only_its_own_call(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    deep: object = 0
    for _ in range(100_000):
        deep = [deep]
    poisoned: list[Call] = [
        {"record": {"n": deep}, "params": {}},
        {"record": {"n": 10**4301}, "params": {}},
        {"record": {"n": float("nan")}, "params": {}},
    ]
    service = fake(monkeypatch, ok({"outputs": {"discount": 1, "eligible": True}}))
    run = await Sandbox("http://sandbox:8080").run(
        DISCOUNT, "run", [poisoned[0], CALL, *poisoned[1:]], OUTPUTS
    )
    assert [r.error for r in run.results] == [
        "the record or params can't be sent: nested too deep",
        None,
        "the record or params can't be sent: ValueError",
        "the record or params can't be sent: ValueError",
    ]
    assert len(service.sent) == 1
    assert service.sent[0]["calls"] == [CALL]


async def test_record_depth_is_a_fixed_limit_not_the_platforms_stack(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def nested(levels: int) -> object:
        value: object = 0
        for _ in range(levels - 1):
            value = [value]
        return value

    # nested(n) holds n - 1 lists; the call and record dicts are two more levels
    at_limit: Call = {"record": {"n": nested(RECORD_DEPTH - 1)}, "params": {}}
    past_limit: Call = {"record": {"n": nested(RECORD_DEPTH)}, "params": {}}
    service = fake(monkeypatch, ok({"outputs": {"discount": 1, "eligible": True}}))
    run = await Sandbox("http://sandbox:8080").run(
        DISCOUNT, "run", [at_limit, past_limit], OUTPUTS
    )
    assert [r.error for r in run.results] == [
        None,
        "the record or params can't be sent: nested too deep",
    ]
    assert service.sent[0]["calls"] == [at_limit]


async def test_one_request_in_flight(monkeypatch: pytest.MonkeyPatch) -> None:
    in_flight, most = 0, 0

    async def slow(*args: object, **kwargs: object) -> http.HttpResult:
        nonlocal in_flight, most
        in_flight += 1
        most = max(most, in_flight)
        await asyncio.sleep(0)  # yield, so a second run would overlap here
        in_flight -= 1
        return ok({"outputs": {"discount": 1, "eligible": True}})

    monkeypatch.setattr(http, "send", slow)
    box = Sandbox("http://sandbox:8080")
    await asyncio.gather(*(box.run(DISCOUNT, "run", [CALL], OUTPUTS) for _ in range(3)))
    assert most == 1
