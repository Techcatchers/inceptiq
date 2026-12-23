"""``core.cr.areas`` with its repositories in memory and a scripted model (ADR 0014 §2):
a miss asks the Matcher and stores its pick with the run, a hit asks nothing, a pick
refused twice is ``none``, and a provider error stores nothing. ``test_areas.py`` covers
the same against Postgres."""

import json
import uuid
from collections.abc import AsyncGenerator, Collection
from contextlib import asynccontextmanager

import pytest

from core.agents.testing import scripted
from core.cr import areas
from core.db.cr_rows import AgentRunRow, RunResult
from core.db.people_rows import AreaPick, Department
from core.db.repos import areas as cache
from core.db.repos import explorations
from core.logging import captured
from core.risk.routing import FLOOR_AREAS

pytestmark = pytest.mark.anyio
ORG, PROJECT = uuid.uuid4(), uuid.uuid4()
FINANCE = Department(id=uuid.uuid4(), name="Finance")
LEGAL = Department(id=uuid.uuid4(), name="Legal")


def pick(name: str) -> str:
    return json.dumps({"pick": name})


class Memory:
    def __init__(self) -> None:
        self.candidates = [FINANCE, LEGAL]
        self.picks: dict[str, AreaPick] = {}
        self.runs: list[RunResult] = []

    async def list_candidates(self, _s: object, _p: uuid.UUID) -> list[Department]:
        return self.candidates

    async def cached(
        self, _s: object, _p: uuid.UUID, wanted: Collection[str]
    ) -> dict[str, AreaPick]:
        return {a: p for a, p in self.picks.items() if a in wanted}

    async def put(
        self, _s: object, _p: uuid.UUID, made: AreaPick, _run: uuid.UUID | None
    ) -> None:
        self.picks[made.area] = made

    async def record_run(self, _s: object, **values: object) -> AgentRunRow:
        result = values["result"]
        assert isinstance(result, RunResult)
        self.runs.append(result)
        return AgentRunRow.model_construct(id=uuid.uuid4())  # only its ID is read


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


@pytest.fixture
def memory(monkeypatch: pytest.MonkeyPatch) -> Memory:
    held = Memory()

    @asynccontextmanager
    async def scope() -> AsyncGenerator[None]:
        yield

    monkeypatch.setattr(areas, "session_scope", scope)
    monkeypatch.setattr(cache, "candidates", held.list_candidates)
    monkeypatch.setattr(cache, "cached", held.cached)
    monkeypatch.setattr(cache, "put", held.put)
    monkeypatch.setattr(explorations, "record_run", held.record_run)
    return held


async def test_a_miss_asks_and_a_hit_reads_the_cache(
    memory: Memory, monkeypatch: pytest.MonkeyPatch
) -> None:
    replies = [pick("finance"), *[pick("none")] * len(FLOOR_AREAS)]
    with scripted(monkeypatch, replies) as calls, captured() as logs:
        await areas.resolve(ORG, PROJECT, ["invoice.terms"])
    assert len(calls) == 1 + len(FLOOR_AREAS)
    assert (
        memory.picks["invoice.terms"].verdict,
        memory.picks["invoice.terms"].department_id,
    ) == (
        "department",
        FINANCE.id,
    )
    assert [r.outcome for r in memory.runs] == ["ok"] * len(calls)
    assert {"verdict": "department", "cached": False} in [
        line["attrs"] for line in logs if line["event"] == "department.matched"
    ]
    got = await areas.read(None, PROJECT, ["invoice.terms", "sales.pipeline"])  # pyright: ignore[reportArgumentType] - in memory
    assert got["invoice.terms"] is not None
    assert (got["invoice.terms"].name, got["sales.pipeline"]) == ("Finance", None)
    with scripted(monkeypatch, []) as again, captured() as hits:
        await areas.resolve(ORG, PROJECT, ["invoice.terms"])
    assert again == []
    matched = [line["attrs"] for line in hits if line["event"] == "department.matched"]
    assert matched == [{"verdict": "department", "cached": True}] + [
        {"verdict": "none", "cached": True}
    ] * len(FLOOR_AREAS)
    memory.candidates = [FINANCE]  # Legal left the project: the names changed
    got = await areas.read(None, PROJECT, ["invoice.terms"])  # pyright: ignore[reportArgumentType] - in memory
    assert got["invoice.terms"] is None


async def test_a_refused_pick_is_none_and_a_failure_stores_nothing(
    memory: Memory, monkeypatch: pytest.MonkeyPatch
) -> None:
    def down() -> str:
        msg = "the provider is down"
        raise ConnectionError(msg)

    replies = [pick("Sales"), pick("Sales"), *[down] * (2 * len(FLOOR_AREAS))]
    with scripted(monkeypatch, replies), captured() as logs:
        await areas.resolve(ORG, PROJECT, ["invoice.terms"])
    assert memory.picks["invoice.terms"].verdict == "none"
    assert set(memory.picks) == {"invoice.terms"}  # the floors failed: nothing cached
    refused = [line for line in logs if line["event"] == "department.match_refused"]
    assert refused[0]["error"] == {"kind": "schema_invalid"}
    assert len(refused) == 1 + len(FLOOR_AREAS)
    assert {r.outcome for r in memory.runs} == {"schema_invalid", "error"}


async def test_no_departments_no_call(
    memory: Memory, monkeypatch: pytest.MonkeyPatch
) -> None:
    memory.candidates = []
    with scripted(monkeypatch, []) as calls:
        await areas.resolve(ORG, PROJECT, ["invoice.terms"])
    assert (calls, memory.picks) == ([], {})
