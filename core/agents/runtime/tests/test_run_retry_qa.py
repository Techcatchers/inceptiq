"""QA for ``agent.retry`` (PRD 16 §3): one line per retry, its fixed kind and attempt,
never the problem's text; none on a first reply that holds. Scripted model, offline."""

import pytest

from core.agents.runtime.run import SchemaInvalidError, run
from core.agents.runtime.tests.test_run import SPEC, Reply
from core.agents.testing import scripted
from core.logging import bound, captured

pytestmark = pytest.mark.anyio


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


def _retries(lines: list[dict[str, object]]) -> list[dict[str, object]]:
    return [line for line in lines if line["event"] == "agent.retry"]


def _never_maybe(output: Reply) -> str | None:
    return "it said maybe PRIVATE-TEXT" if output.answer == "maybe" else None


async def test_no_retry_line_when_the_first_reply_holds(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    with scripted(monkeypatch, ['{"answer": "yes"}']), captured() as lines:
        await run(SPEC, "Answer.", "Is it?", check=_never_maybe)
    assert _retries(lines) == []


async def test_schema_invalid_then_check_refused_logs_one_retry_then_raises(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    replies = ["not json PRIVATE-TEXT", '{"answer": "maybe"}']
    with (
        scripted(monkeypatch, replies),
        captured() as lines,
        bound(cr_id="CR-1042", trace_id="t-run"),
        pytest.raises(SchemaInvalidError),
    ):
        await run(SPEC, "Answer.", "Is it?", check=_never_maybe)
    (line,) = _retries(lines)
    assert line["attrs"] == {
        "agent": "probe",
        "model": "workhorse",
        "kind": "schema_invalid",
        "attempt": 2,
    }
    assert (line["cr_id"], line["trace_id"], line["log_level"]) == (
        "CR-1042",
        "t-run",
        "info",
    )
    assert "PRIVATE-TEXT" not in str(lines)


async def test_check_refused_then_schema_invalid_names_the_first_problem(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    replies = ['{"answer": "maybe"}', "still not json"]
    with (
        scripted(monkeypatch, replies),
        captured() as lines,
        pytest.raises(SchemaInvalidError),
    ):
        await run(SPEC, "Answer.", "Is it?", check=_never_maybe)
    assert [r["attrs"]["kind"] for r in _retries(lines)] == ["check_refused"]  # pyright: ignore[reportIndexIssue]
    assert "PRIVATE-TEXT" not in str(lines)


async def test_a_waivable_check_refusal_is_check_refused(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """``last`` waives the rule on the retry; the first refusal is still the check's."""
    replies = ['{"answer": "maybe"}', '{"answer": "maybe"}']
    with scripted(monkeypatch, replies), captured() as lines:
        result = await run(
            SPEC, "Answer.", "Is it?", check=_never_maybe, last=lambda _: None
        )
    assert (result.output.answer, result.attempts) == ("maybe", 2)
    assert [r["attrs"]["kind"] for r in _retries(lines)] == ["check_refused"]  # pyright: ignore[reportIndexIssue]
