"""``flow_links`` against Postgres: ``graph.edges_among`` gives the ``calls`` edges
among a simulation's code slices and the ``reads`` edges among its line items, nothing
outside them, nothing from another project. ``recorded`` stores them on each system;
``fallback`` reads them for a row that recorded none, and queries nothing for one that
did, or for a row that isn't ``ok``."""

from typing import Any

import pytest

from core.agents.protolab.schemas import Matrix
from core.cr import flow_links
from core.db.cr_rows import SimulationRow
from core.db.repos import graph
from core.db.testing import Sessions
from core.db.tests import test_graph as g
from core.db.tests import test_plan_repo as pl
from core.tests.planning import batch

pytestmark = [pytest.mark.integration, pytest.mark.anyio]
CODE = [f"{g.REPO}:{r}" for r in ("app/payout.py#compute", "app/rates.py#net")]
"""Two of ``test_graph.GRAPH``'s functions; ``net`` also calls ``cents``, not sent."""
PLAN = [f"{pl.LI}{i}" for i in ("i3", "i5", "i1")]
EDGES = [
    (CODE[0], CODE[1]),  # compute calls net; net -> cents isn't sent
    (PLAN[0], PLAN[2]),  # Basis reads Amount at Close
    (PLAN[1], PLAN[0]),  # Payout reads Basis
]


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


def system(sid: str, refs: list[str], kind: str, **more: Any) -> dict[str, Any]:
    sources = [{"ref": r, "path": "p", "start_line": 1, "text": ""} for r in refs]
    base = {"label": "x", "commit": "a" * 40, "sources": sources}
    return {"id": sid, "kind": kind, **base, **more}


def matrix(*systems: dict[str, Any]) -> Matrix:
    return Matrix.model_validate({"systems": list(systems), "cells": []})


def row(cells: Matrix | None, outcome: str = "ok") -> SimulationRow:
    dumped = None if cells is None else cells.model_dump(mode="json")
    return SimulationRow.model_construct(outcome=outcome, cells=dumped)


async def test_edges_among_the_slices_are_recorded_and_read_back(db: Sessions) -> None:
    ids = await g.seed(db)
    other = await g.seed(db, "other")
    await g.load(db, ids, g.GRAPH, g.EDGES)
    await g.load(db, other, g.GRAPH, g.EDGES)
    await pl.load(db, ids, batch(pl.MODEL, "v1"))
    sent = matrix(
        system("code:x", CODE, "code"),
        system("plan:x", PLAN, "planning"),
        system("database:x", [], "database"),
    )
    async with db() as s:
        calls = await graph.edges_among(s, ids[1], "calls", [*CODE, *PLAN])
        stored = await flow_links.recorded(s, ids[1], sent)
        old = await flow_links.fallback(s, ids[1], row(sent))
        new = await flow_links.fallback(s, ids[1], row(stored))
        failed = await flow_links.fallback(s, ids[1], row(sent, "error"))
        empty = await flow_links.fallback(s, ids[1], row(None))
        none = await graph.edges_among(s, ids[1], "calls", [])
    assert calls == [EDGES[0]]  # a planning ref joins no call
    assert [x.links for x in stored.systems] == [[EDGES[0]], EDGES[1:], None]
    assert Matrix.model_validate(stored.model_dump(mode="json")) == stored
    assert sorted(old) == sorted(EDGES)
    assert (new, failed, empty, none) == ([], [], [], [])
