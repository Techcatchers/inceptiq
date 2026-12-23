"""QA for what each ``agent_run`` writer records, with the model
scripted through LiteLLM's mock and no paid call: ``purpose``, PROTOLAB's ``run``,
``tries`` (the Router's) and ``refusals`` (a reply refused, then retried, stores 1).
PROTOLAB's frame, cases, logic and evaluate here, and LOGIQ's Explorer and Linker;
the read, the Titler, the Matcher and the Suggester in ``…_qa_db``."""

from typing import Any

import pytest

from core import llm
from core.agents.protolab import agent
from core.agents.protolab.tests.world import TO_BE, frame, logic
from core.agents.testing import scripted as scripted_plain
from core.cr import explore
from core.cr.explore_read import Reading
from core.cr.tests.store import Store
from core.cr.tests.test_explore_link import (
    LINKED,
    _reading,  # pyright: ignore[reportPrivateUsage]
    new_cr,
    store,
)
from core.cr.tests.test_explore_read import explorer_json, read
from core.cr.tests.test_explore_units import DONE, impact, symbol
from core.cr.tests.test_prototype_pipeline import BROKEN
from core.cr.tests.test_two_runs import (
    _simulate,  # pyright: ignore[reportPrivateUsage]
    scripted,
    two_replies,
)
from core.db.cr_rows import RunResult
from core.db.repos import crs

__all__ = ["store"]  # a fixture
pytestmark = pytest.mark.anyio
BAD = '{"not": "the schema"}'


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


def _rows(done: Any) -> list[tuple[str, str | None, int | None, int, int]]:
    results: list[RunResult] = [r for _, _, r in done.ledger]
    models = [m for m, _, _ in done.ledger]
    return [
        (m, r.purpose, r.run, r.tries, r.refusals)
        for m, r in zip(models, results, strict=True)
    ]


async def test_protolab_records_each_calls_purpose_and_run(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(agent, "TWO_RUNS", True)
    with scripted(monkeypatch, two_replies()):
        done = await _simulate()
    assert _rows(done) == [
        ("workhorse", "frame", 1, 1, 0),
        ("workhorse", "logic", 1, 1, 0),
        ("crosscheck", "logic", 2, 1, 0),
        ("crosscheck", "cases", 2, 1, 0),
        ("evaluator", "evaluate", None, 1, 0),
        ("evaluator", "evaluate", None, 1, 0),
    ]


async def test_a_refused_then_retried_frame_and_cases_store_one_refusal(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(agent, "TWO_RUNS", True)
    replies = two_replies()
    replies[("workhorse", "frame")] = [BAD, frame().model_dump_json()]
    replies[("crosscheck", "cases")] = [BAD, *replies[("crosscheck", "cases")]]
    replies[("crosscheck", "logic")] = [BAD, *replies[("crosscheck", "logic")]]
    with scripted(monkeypatch, replies):
        done = await _simulate()
    got = {(m, p, r): n for m, p, r, _, n in _rows(done) if p != "evaluate"}
    assert got == {
        ("workhorse", "frame", 1): 1,
        ("workhorse", "logic", 1): 0,
        ("crosscheck", "logic", 2): 1,  # a schema refusal inside the run's call
        ("crosscheck", "cases", 2): 1,
    }


async def test_an_evaluator_refused_then_retried_stores_one_refusal(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(agent, "TWO_RUNS", True)
    replies = two_replies()
    judge = replies[("evaluator", "evaluate")][0]
    replies[("evaluator", "evaluate")] = [BAD, BAD, judge, judge]  # each order's first
    with scripted(monkeypatch, replies):
        done = await _simulate()
    refused = [n for _, p, _, _, n in _rows(done) if p == "evaluate"]
    assert sorted(refused) == [1, 1]


async def test_a_logic_reply_the_sandbox_refused_then_retried_stores_one(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(agent, "TWO_RUNS", True)
    replies = two_replies()
    replies[("workhorse", "logic")] = [
        logic(BROKEN).model_dump_json(),
        logic(TO_BE).model_dump_json(),
    ]
    with scripted(monkeypatch, replies):
        done = await _simulate()
    assert done.runs[0].ok  # the retry passed: the run went on
    (refusals,) = [
        n for m, p, _, _, n in _rows(done) if (m, p) == ("workhorse", "logic")
    ]
    assert refusals == 1


async def test_the_explorer_records_explore_and_a_refusal(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    found = [(DONE, impact(symbol("net", 1)))]
    with scripted_plain(monkeypatch, [BAD, explorer_json()]):
        reading: Reading = await read(found)
    assert reading.run is not None
    result = reading.run[1]
    assert (result.purpose, result.refusals, result.tries) == ("explore", 1, 1)


async def test_the_explorer_records_the_routers_tries_on_a_provider_error(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    found = [(DONE, impact(symbol("net", 1)))]
    for name, value in llm.stand_in_env().items():
        monkeypatch.setenv(name, value)
    llm.router.cache_clear()
    real = llm.acompletion

    async def failing(alias: str, **kwargs: Any) -> Any:
        return await real(
            alias, **kwargs, mock_response="litellm.InternalServerError", num_retries=2
        )

    monkeypatch.setattr(llm, "acompletion", failing)
    try:
        reading = await read(found)
    finally:
        llm.router.cache_clear()
    assert reading.run is not None
    result = reading.run[1]
    assert (result.purpose, result.outcome, result.tries) == ("explore", "error", 3)


async def test_the_linker_records_link_and_a_refusal(
    store: Store, monkeypatch: pytest.MonkeyPatch
) -> None:
    from core.cr import explore_read  # noqa: PLC0415

    monkeypatch.setattr(explore_read, "read", _reading([]))
    cr_id = await new_cr(store)
    with scripted_plain(monkeypatch, [BAD, LINKED]):
        await explore.explore(cr_id=cr_id)
    (linker,) = [r for r in store.runs if r.agent == crs.LINKER]
    assert (linker.purpose, linker.refusals, linker.tries) == ("link", 1, 1)
