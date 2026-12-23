"""``run`` on ADK with a scripted model (PRD 14 §4): one structured reply, one retry on
a schema failure with the error appended, then a ``SchemaInvalidError``."""

from typing import Annotated

import pytest
from pydantic import BaseModel, StringConstraints

from core import llm
from core.agents.clip import clip, clipping
from core.agents.runtime.run import AgentSpec, SchemaInvalidError, run, unfenced
from core.agents.testing import scripted, scripted_by_alias
from core.logging import captured

pytestmark = pytest.mark.anyio


class Reply(BaseModel):
    answer: str


SPEC = AgentSpec(name="probe", version="0.0.1", model="workhorse", output_schema=Reply)


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


async def test_one_valid_reply(monkeypatch: pytest.MonkeyPatch) -> None:
    with scripted(monkeypatch, ['{"answer": "yes"}']) as calls:
        result = await run(SPEC, "Answer {in JSON}.", "Is it?")
    assert (result.output.answer, result.attempts, result.meter.calls) == ("yes", 1, 1)
    assert len(calls) == 1


async def test_an_invalid_reply_is_retried_with_the_error(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    with scripted(monkeypatch, ["not json", '{"answer": "ok"}']) as calls:
        result = await run(SPEC, "Answer.", "Is it?")
    assert (result.output.answer, result.attempts) == ("ok", 2)
    retried = str(calls[1]["messages"])
    assert "didn't match the required JSON schema" in retried


async def test_two_invalid_replies_raise(monkeypatch: pytest.MonkeyPatch) -> None:
    with (
        scripted(monkeypatch, ['{"nope": 1}', "[]"]),
        pytest.raises(SchemaInvalidError) as raised,
    ):
        await run(SPEC, "Answer.", "Is it?")
    assert raised.value.meter.calls == 2


async def test_a_fenced_reply_parses_and_no_tool_is_forced(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Opus 5.5 refuses a forced ``tool_choice``, so the call sends none (no
    ``response_format`` either); a reply wrapped in a ```json fence still parses."""
    with scripted(monkeypatch, ['```json\n{"answer": "yes"}\n```']) as calls:
        result = await run(SPEC, "Answer.", "Is it?")
    assert (result.output.answer, result.attempts) == ("yes", 1)
    assert calls[0].get("response_format") is None
    assert calls[0].get("tool_choice") is None


def _strict(output: Reply) -> str | None:
    return None if output.answer == "good" else "only good answers"


def _waivable(output: Reply) -> str | None:
    return None if output.answer != "broken" else "broken"


async def test_a_waivable_first_reply_is_kept_when_the_retry_fails(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A first reply that failed ``check`` but passes ``last`` isn't lost to a retry
    that fails: it comes back with ``attempts`` 2, for the caller to waive."""
    script = ['{"answer": "fine"}', '{"answer": "broken"}']
    with scripted(monkeypatch, script):
        result = await run(SPEC, "Answer.", "Is it?", check=_strict, last=_waivable)
    assert (result.output.answer, result.attempts) == ("fine", 2)
    with scripted(monkeypatch, ['{"answer": "fine"}', '{"answer": "ok"}']):
        result = await run(SPEC, "Answer.", "Is it?", check=_strict, last=_waivable)
    assert result.output.answer == "ok"  # a retry that passes ``last`` wins
    with (
        scripted(monkeypatch, ['{"answer": "broken"}', "[]"]),
        pytest.raises(SchemaInvalidError),
    ):
        await run(SPEC, "Answer.", "Is it?", check=_strict, last=_waivable)


async def test_an_enclosing_meter_sees_the_runs_own(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """``run`` meters itself; a caller's meter around it (an eval case's) adds up the
    same calls, tokens and cost rather than reading 0."""
    replies = {"workhorse": ["not json", '{"answer": "ok"}']}
    with scripted_by_alias(monkeypatch, replies), llm.metered() as outer:
        result = await run(SPEC, "Answer.", "Is it?")
    assert outer == result.meter
    assert (outer.calls, outer.tokens_in > 0, outer.tokens_out > 0) == (2, True, True)
    assert outer.cost_microusd > 0  # the alias's price in config/models.yaml


def test_an_object_with_prose_around_it_is_read() -> None:
    """0.6.1, SIM-0035: from the first ``{`` to the last ``}`` when the text isn't
    JSON; JSON as it is stays as it is, and the schema still validates."""
    assert unfenced('Here it is:\n{"answer": "yes"}\nDone.') == '{"answer": "yes"}'
    assert unfenced("[1, 2]") == "[1, 2]"
    assert unfenced("no object at all") == "no object at all"


async def test_two_failed_replies_carry_their_shapes_never_their_text(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    with (
        scripted(monkeypatch, ["  ", "not json"]),  # blank: "" would call out
        pytest.raises(SchemaInvalidError) as raised,
    ):
        await run(SPEC, "Answer.", "Is it?")
    shapes = raised.value.shapes
    assert [s.chars for s in shapes] == [0, len("not json")]
    assert all(s.finish == "STOP" for s in shapes)


async def test_an_opted_in_alias_gets_the_schema_natively(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """``config/models.yaml``'s ``native_schema`` (off for every alias): only an alias
    it lists sends ``response_format``; the reply is validated in code all the same."""
    assert not llm.native_schema(SPEC.model)

    def opted(alias: str) -> bool:
        return alias == "crosscheck"

    monkeypatch.setattr(llm, "native_schema", opted)
    spec = AgentSpec(name="probe", version="0", model="crosscheck", output_schema=Reply)
    with scripted(monkeypatch, ['{"answer": "yes"}']) as calls:
        result = await run(spec, "Answer.", "Is it?")
    assert result.output.answer == "yes"
    sent = calls[0]["response_format"]
    assert sent["json_schema"]["schema"]["properties"]["answer"]["type"] == "string"


class Said(BaseModel):
    text: Annotated[str, StringConstraints(max_length=12), clipping(12)]


def test_prose_is_clipped_at_a_word_with_no_ellipsis() -> None:
    assert clip("Pays the new rate", 12) == "Pays the new"
    assert clip("Pays, then rates", 12) == "Pays, then"  # its comma dropped too
    assert clip("Unbreakableword", 12) == "Unbreakablew"  # no space: cut at the cap
    assert clip("Short", 12) == "Short"


async def test_only_the_accepted_replys_clips_are_counted(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    spec = AgentSpec(name="probe", version="0", model="workhorse", output_schema=Said)
    long = '{"text": "Pays the new rate on net"}'

    def once(output: Said) -> str | None:
        once.calls += 1  # type: ignore[attr-defined]
        return "again" if once.calls == 1 else None  # type: ignore[attr-defined]

    once.calls = 0  # type: ignore[attr-defined]
    with scripted(monkeypatch, [long, '{"text": "Pays"}']):
        result = await run(spec, "Answer.", "Is it?", check=once)
    assert (result.output.text, result.clipped) == ("Pays", ())
    with scripted(monkeypatch, [long]):
        result = await run(spec, "Answer.", "Is it?")
    assert (result.output.text, result.clipped) == ("Pays the new", ("text",))


async def test_a_retry_logs_its_fixed_kind_never_the_problem(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def no_maybe(output: Reply) -> str | None:
        return "it said maybe-SECRET" if output.answer == "maybe" else None

    replies = [
        "not json SECRET",
        '{"answer": "ok"}',
        '{"answer": "maybe"}',
        '{"answer": "yes"}',
    ]
    with scripted(monkeypatch, replies), captured() as lines:
        await run(SPEC, "Answer.", "Is it?")
        await run(SPEC, "Answer.", "Is it?", check=no_maybe)
    retries = [line for line in lines if line["event"] == "agent.retry"]
    assert [r["attrs"] for r in retries] == [
        {"agent": "probe", "model": "workhorse", "kind": kind, "attempt": 2}
        for kind in ("schema_invalid", "check_refused")
    ]
    assert "SECRET" not in str(lines)
