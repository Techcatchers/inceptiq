"""repos/plan (ADR 0006 §3 and §6) against Postgres: a planning model's load keeps IDs
and drops the stale, the graph read, the risk facts computed at read, and project
isolation."""

import uuid
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import select

from core.db.models import EdgeTable, NodeTable
from core.db.repos import graph, plan
from core.db.testing import Sessions
from core.db.tests.test_graph import seed
from core.tests.planning import ITEMS, READS, SYSTEM, batch
from inceptiq_sdk import Batch

pytestmark = [pytest.mark.integration, pytest.mark.anyio]
MODEL = "w1/m1"
LI = f"{MODEL}:line_item/"


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


async def load(
    sessions: Sessions, ids: tuple[uuid.UUID, ...], loaded: Batch, minutes: int = 0
) -> tuple[int, int, int]:
    org, project, conn = ids
    async with sessions() as s:
        got = await plan.load_batch(
            s,
            org_id=org,
            project_id=project,
            connection_id=conn,
            system=SYSTEM,
            object_=MODEL,
            batch=loaded,
            observed_at=datetime.now(UTC) + timedelta(minutes=minutes),
        )
        await s.commit()
    return got.nodes, got.edges, got.dropped_edges


async def test_a_model_loads_reloads_with_its_ids_and_drops_the_stale(
    db: Sessions,
) -> None:
    ids = await seed(db)
    first = batch(MODEL, "v1")
    assert await load(db, ids, first) == (1 + 3 + 7, 7 + 6, 0)
    async with db() as s:
        before = dict((await s.execute(select(NodeTable.ref, NodeTable.id))).all())
        row = await s.scalar(select(NodeTable).where(NodeTable.ref == f"{LI}i3"))
    assert row is not None
    assert (row.kind, row.path, row.language, row.source_version) == (
        "line_item",
        None,
        None,
        "v1",
    )
    assert row.attrs["formula"] == ITEMS[2][3]  # stored, never logged

    # i7 is gone, and an edge names a node the export lacks: dropped and counted
    second = batch(MODEL, "v2", items=ITEMS[:-1], reads=[*READS[:-1], ("i6", "zz")])
    assert await load(db, ids, second, minutes=1) == (1 + 3 + 6, 6 + 5, 1)
    async with db() as s:
        after = dict((await s.execute(select(NodeTable.ref, NodeTable.id))).all())
        versions = set(await s.scalars(select(NodeTable.source_version)))
        kinds = set(await s.scalars(select(EdgeTable.kind)))
    assert f"{LI}i7" not in after
    assert {r: after[r] for r in after} == {r: before[r] for r in after}
    assert versions == {"v2"}
    assert kinds == {"contains", "reads"}


async def test_the_graph_read_and_the_facts_are_project_scoped(db: Sessions) -> None:
    ids = await seed(db)
    other = await seed(db, "other")
    await load(db, ids, batch(MODEL, "v1"))
    async with db() as s:
        got = await plan.plan_graph(s, ids[1])
        none = await plan.plan_graph(s, other[1])
        facts = await plan.plan_facts(
            s, ids[1], refs=[f"{LI}i3", f"{LI}i1", f"{LI}i7", "w9/x:line_item/1"]
        )
        hidden = await plan.plan_facts(s, other[1], refs=[f"{LI}i3"])
    assert [m.name for m in got.models] == ["Comp Model"]
    assert len(got.items) == 7
    assert len(got.reads) == 6
    assert (none.models, none.items, none.reads) == ([], [], [])
    assert hidden == []
    by = {f.ref.rpartition("/")[2]: f for f in facts}
    assert sorted(by) == ["i1", "i3", "i7"]
    # i3 (Basis) is read by i5; then i6, then i7: three downstream in two modules
    assert (by["i3"].referenced_by, by["i3"].downstream) == (1, 3)
    assert by["i3"].downstream_modules == 2
    assert (by["i1"].referenced_by, by["i1"].downstream) == (1, 4)
    assert (by["i7"].referenced_by, by["i7"].downstream) == (0, 0)
    assert by["i3"].has_formula
    assert not by["i1"].has_formula
    assert (by["i3"].module, by["i3"].version) == ("CALC Commission", "v1")


async def test_leaving_the_scope_deletes_the_models_rows(db: Sessions) -> None:
    ids = await seed(db)
    await load(db, ids, batch(MODEL, "v1"))
    async with db() as s:
        assert await graph.delete_object(s, ids[1], SYSTEM, MODEL) == 11
        assert await s.scalar(select(EdgeTable.kind).limit(1)) is None


async def test_plan_facts_cycle_terminates_and_does_not_double_count(
    db: Sessions,
) -> None:
    """ADR 0006 §6: a cycle in ``reads`` (A reads B reads A) must terminate (depth
    stops at 10) and ``count(DISTINCT id)`` prevents double-counting each node."""
    ids = await seed(db, "cycle")
    # i1 reads i2, i2 reads i1 (cycle); i3 reads i1 (extra downstream of i1)
    cycle_items = [
        ("c1", "MOD", "Alpha", "Beta"),
        ("c2", "MOD", "Beta", "Alpha"),
        ("c3", "MOD", "Gamma", None),
    ]
    cycle_reads = [("c1", "c2"), ("c2", "c1"), ("c3", "c1")]
    await load(db, ids, batch(MODEL, "vc", items=cycle_items, reads=cycle_reads))
    async with db() as s:
        facts = await plan.plan_facts(s, ids[1], refs=[f"{LI}c1", f"{LI}c2", f"{LI}c3"])
    by = {f.ref.rpartition("/")[2]: f for f in facts}
    # c1 is read by c2 (direct) and c3 (direct); also c2 is in cycle so c1 reads c2
    # downstream of c1 (what reads c1): c2 reads c1, c3 reads c1 → referenced_by=2
    # downstream transitively (depth ≤ 10, DISTINCT): c2 and c3 → 2 (no double count)
    assert by["c1"].referenced_by == 2
    assert by["c1"].downstream == 2  # c2 and c3, each counted once despite cycle
    # c2 is read only by c1 (cycle); c1 is in turn read by c2 and c3
    assert by["c2"].referenced_by == 1  # only c1 reads c2 directly
    # c3 is never read
    assert by["c3"].referenced_by == 0
    assert by["c3"].downstream == 0


async def test_plan_facts_depth_stops_at_10(db: Sessions) -> None:
    """ADR 0006 §6: ``plan_facts``'s recursive CTE stops at depth 10; a chain of 15
    items yields downstream=10 for the root (not 14)."""
    ids = await seed(db, "depth")
    # chain: d0 ← d1 ← d2 ← … ← d14 (d1 reads d0, d2 reads d1, …)
    chain_items = [(f"d{i}", "MOD", f"Item{i}", None) for i in range(15)]
    chain_reads = [(f"d{i + 1}", f"d{i}") for i in range(14)]  # di+1 reads di
    await load(db, ids, batch(MODEL, "vd", items=chain_items, reads=chain_reads))
    async with db() as s:
        facts = await plan.plan_facts(s, ids[1], refs=[f"{LI}d0"])
    (root,) = facts
    # depth ≤ 10: d1 … d10 are downstream, d11 … d14 are cut off
    assert root.downstream == 10
