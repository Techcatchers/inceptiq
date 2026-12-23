"""A connected database's map through the simulation (ADR 0012 §3a): a bad map gets
the one retry with its problems delimited as data; a map still bad on the last reply
falls back to generated records rather than refusing the frame, even when the first
reply was the schema-invalid one; and a scenario check 5 drops takes its filters with
it. Scripted models, the stand-in sandbox, a stand-in read."""

from dataclasses import replace
from typing import Any, cast

import pytest

from core import llm
from core.agents.protolab.tests.db_world import TABLES, mapped, ref, rows
from core.agents.protolab.tests.world import INPUTS, TO_BE, logic
from core.agents.testing import scripted_by_alias
from core.cr.prototype.inputs import Read
from core.cr.prototype.pipeline import Outcome, simulate_inputs
from core.cr.records import Connected
from core.cr.tests.test_prototype_pipeline import FakeSandbox
from inceptiq_sdk.tables import RowQuery, Rows

pytestmark = [pytest.mark.anyio, pytest.mark.usefixtures("k3")]  # k = 3, as written
SOURCE = "connection:00000000-0000-0000-0000-000000000009"
BAD = mapped(table_map={"amount_cents": ref("gross"), "credits_cents": ref("credits")})


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


async def reader(query: RowQuery) -> Rows:
    del query
    return rows(["10.00", "0.00"])


async def run(
    monkeypatch: pytest.MonkeyPatch, *frames: str
) -> tuple[Outcome, list[str]]:
    script = {
        "workhorse": [*frames, *[logic(TO_BE).model_dump_json()] * 2],
        "crosscheck": [logic(TO_BE).model_dump_json()],
    }
    sent: list[str] = []
    with scripted_by_alias(monkeypatch, script):
        scripted = llm.acompletion

        async def spy(alias: str, **kwargs: Any) -> Any:
            sent.extend(str(m.get("content")) for m in kwargs.get("messages", []))
            return await scripted(alias, **kwargs)

        monkeypatch.setattr(llm, "acompletion", spy)
        inputs = replace(INPUTS, tables=tuple(TABLES.values()))
        source = Connected(SOURCE, "Database · demo", TABLES, reader)
        done = await simulate_inputs(
            Read(inputs, [], sources=(source,)), cast("Any", FakeSandbox()), "t"
        )
    return done, sent


async def test_a_bad_map_is_retried_with_its_problems_as_data(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    done, sent = await run(
        monkeypatch, BAD.model_dump_json(), mapped().model_dump_json()
    )
    assert done.outcome == "ok"
    retry = next(t for t in sent if "Your previous reply" in t)
    assert "<problems>\ntable_map amount_cents: s.invoice.gross wasn't sent" in retry
    assert {r.source for r in done.records if r.id.startswith("row:")} == {SOURCE}
    assert done.frame is not None
    assert done.frame.record_query is not None
    kept = {s.id for s in done.frame.scenarios}
    s3 = next(s for s in done.frame.scenarios if s.id == "S3")
    assert s3.exercises == []  # check 5 dropped its claim; its change shows (0.6.1)
    assert set(done.frame.record_query.filters) <= kept


async def test_a_map_still_bad_on_the_last_reply_falls_back_not_fails(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    done, _ = await run(monkeypatch, "not JSON at all", BAD.model_dump_json())
    assert done.outcome == "ok"
    assert done.frame is not None
    stored = {r.id: r for r in done.records}
    ran = [stored[s.record_id] for s in done.frame.scenarios]
    assert {(r.source, r.fallback) for r in ran} == {("generated", "map_refused")}
