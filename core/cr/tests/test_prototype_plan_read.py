"""PROTOLAB reads exploration's planning choice by ref (ADR 0016 §7 P4), as it reads
the code's: no search and no embedding when ``link.plan`` is stored, a ref the graph
no longer holds dropped and counted, and with no stored choice today's search, named
``search`` so the job's log says so."""

import uuid
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager

import pytest

from core import llm
from core.cr.prototype import inputs
from core.cr.snapshot import PlanChoice
from core.db.rows import PlanGraph
from core.knowledge import plan
from core.tests.planning import A, B, graph

pytestmark = pytest.mark.anyio
PROJECT = uuid.uuid4()


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


@pytest.fixture
def held(monkeypatch: pytest.MonkeyPatch) -> list[PlanGraph]:
    """The project's planning graph, read through a no-op session."""
    found = [graph()]

    @asynccontextmanager
    async def scope() -> AsyncGenerator[None]:
        yield

    async def plan_graph(*_: object) -> PlanGraph:
        return found[0]

    monkeypatch.setattr(inputs, "session_scope", scope)
    monkeypatch.setattr(inputs.plan_repo, "plan_graph", plan_graph)
    return found


def _never(*_: object, **__: object) -> None:
    raise AssertionError("PROTOLAB must not search or embed with a stored choice")


async def test_a_stored_choice_is_read_by_ref_with_no_search_or_embedding(
    held: list[PlanGraph], monkeypatch: pytest.MonkeyPatch
) -> None:
    del held
    monkeypatch.setattr(plan, "search", _never)
    monkeypatch.setattr(llm, "embed", _never)
    chosen = PlanChoice(
        chosen_by="areas",
        variant=None,
        models=[A],
        items=[f"{A}:line_item/i5", f"{A}:line_item/gone", f"{A}:line_item/i3"],
    )
    got = await inputs._planning(PROJECT, "pay more", chosen, embeddings=True)  # pyright: ignore[reportPrivateUsage]
    assert (got.basis, got.dropped, got.read) == ("link", 1, ["Comp Model"])
    [system] = got.systems
    assert (system.ref.id, system.ref.commit) == (f"plan:{A}", "v1")
    names = [p.name for p in system.pieces]
    assert names[:2] == ["Payout", "Basis"]  # the stored order
    assert "Paid" in names  # what reads them, with a formula


async def test_a_stored_none_sends_no_model(held: list[PlanGraph]) -> None:
    del held
    chosen = PlanChoice(chosen_by="none", variant="A", models=[], items=[])
    got = await inputs._planning(PROJECT, "basis", chosen, embeddings=False)  # pyright: ignore[reportPrivateUsage]
    assert (got.systems, got.read, got.basis) == ([], [], "link")


async def test_with_no_stored_choice_it_searches_as_before(
    held: list[PlanGraph],
) -> None:
    del held
    got = await inputs._planning(PROJECT, "notes provision", None, embeddings=False)  # pyright: ignore[reportPrivateUsage]
    assert (got.basis, got.read) == ("search", ["Budget Model"])
    assert [s.ref.id for s in got.systems] == [f"plan:{B}"]


async def test_no_planning_model_reads_nothing_and_embeds_nothing(
    held: list[PlanGraph], monkeypatch: pytest.MonkeyPatch
) -> None:
    held[0] = PlanGraph(models=[], items=[], reads=[])
    monkeypatch.setattr(llm, "embed", _never)
    got = await inputs._planning(PROJECT, "basis", None, embeddings=True)  # pyright: ignore[reportPrivateUsage]
    assert (got.systems, got.read, got.basis, got.dropped) == ([], [], None, 0)
