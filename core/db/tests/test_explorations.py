"""The explore stage's rows (ADR 0007 §2, §4) against Postgres: a project's sync state,
the ``exploration`` table and the reads beside it."""

import uuid
from datetime import UTC, datetime

import pytest

from core.db.cr_rows import RunResult
from core.db.repos import connections, crs, explorations
from core.db.rows import HealthCheck, IntegrationScope
from core.db.testing import Sessions
from core.db.tests.test_cr_repos import new_cr, setup
from core.db.tests.test_graph import REPO, edge, load, node, seed
from core.db.tests.test_repos import NEW
from inceptiq_sdk import Resource

pytestmark = [pytest.mark.anyio, pytest.mark.integration]


async def test_the_sync_state_lists_each_in_scope_repo_of_every_plugin(
    db: Sessions,
) -> None:
    _, project, _ = await setup(db)
    async with db() as session:
        code = await connections.upsert_connection(
            session, project_id=project.id, plugin_id="code", new=NEW, created_by="a"
        )
        plan = await connections.upsert_connection(
            session, project_id=project.id, plugin_id="plan", new=NEW, created_by="a"
        )
        await connections.put_scope(
            session,
            project.id,
            code.id,
            scope=IntegrationScope(resources=["acme/erp", "acme/web"]),
            enabled=True,
        )
        await connections.record_health(
            session,
            project.id,
            plan.id,
            HealthCheck(
                health="ok",
                detail="",
                checked_at=datetime.now(UTC),
                resources=[Resource(ref="model-1", name="Model 1")],
            ),
        )
        await connections.put_scope(
            session,
            project.id,
            plan.id,
            scope=IntegrationScope(all=True),
            enabled=False,
        )
        await connections.set_sync(
            session,
            project.id,
            code.id,
            "acme/erp",
            {
                "status": "ok",
                "sha": "abc",
                "error": None,
                "finished_at": "2026-11-13T09:00:00+00:00",
            },
        )
        await session.commit()
        state = await connections.project_sync_state(session, project.id)
    by_ref = {s.ref: s for s in state}
    assert set(by_ref) == {"acme/erp", "acme/web", "model-1"}
    erp = by_ref["acme/erp"]
    assert (erp.plugin_id, erp.status, erp.sha, erp.error, erp.enabled) == (
        "code",
        "ok",
        "abc",
        None,
        True,
    )
    assert erp.finished_at == datetime(2026, 11, 13, 9, 0, tzinfo=UTC)
    assert (by_ref["acme/web"].status, by_ref["acme/web"].sha) == (None, None)
    assert (by_ref["model-1"].plugin_id, by_ref["model-1"].enabled) == ("plan", False)


async def test_a_run_opens_closes_an_abandoned_one_and_lists_newest_first(
    db: Sessions,
) -> None:
    org_id, project, owner = await setup(db)
    cr_id = await new_cr(db, org_id, project, owner)
    async with db() as session:
        first = await explorations.start(session, org_id, cr_id)
        second = await explorations.start(session, org_id, cr_id)
        await explorations.update_exploration(
            session,
            second.id,
            systems=[{"object": "acme/erp", "state": "done"}],
            impact=[],
        )
        await explorations.finish(session, second.id, outcome="ok")
        await session.commit()
        rows = await explorations.list_explorations(session, cr_id)
    assert [r.id for r in rows] == [second.id, first.id]
    assert (rows[1].outcome, rows[1].error_kind) == ("error", explorations.ABANDONED)
    assert (rows[0].outcome, rows[0].impact, rows[0].notes) == ("ok", [], None)
    assert rows[0].systems == [{"object": "acme/erp", "state": "done"}]


async def test_a_recorded_run_is_never_open_and_the_waiting_crs_are_listed(
    db: Sessions,
) -> None:
    org_id, project, owner = await setup(db)
    cr_id = await new_cr(db, org_id, project, owner)
    started = datetime(2026, 11, 13, 9, 0, tzinfo=UTC)
    async with db() as session:
        run = await explorations.record_run(
            session,
            org_id=org_id,
            cr_id=cr_id,
            agent="LOGIQ",
            version="0.2.0",
            model="workhorse",
            started_at=started,
            result=RunResult(outcome="ok", tokens_in=10),
        )
        assert (run.started_at, run.ended_at is not None) == (started, True)
        assert cr_id not in await crs.unfinished_runs(session)
        assert cr_id not in await explorations.waiting_crs(session)
        await crs.update_cr(session, cr_id, status="exploring")
        assert cr_id in await explorations.waiting_crs(session)  # no run yet
        run_row = await explorations.start(session, org_id, cr_id)
        assert cr_id in await explorations.waiting_crs(session)  # an open run
        await explorations.finish(session, run_row.id, outcome="error")
        assert cr_id not in await explorations.waiting_crs(session)  # waits for Retry
        await explorations.start(session, org_id, cr_id)
        assert cr_id in await explorations.waiting_crs(session)
        await crs.update_cr(session, cr_id, status="ready_to_explore")
        assert cr_id in await explorations.waiting_crs(session)
        assert await explorations.node_ids(session, project.id, []) == {}
        missing = await explorations.node_ids(
            session, project.id, [f"x:{uuid.uuid4()}"]
        )
        assert missing == {}


async def test_dropping_several_statuses_drops_every_one(db: Sessions) -> None:
    """One call, several refs: an UPDATE … FROM unnest(…) would drop only one."""
    _, project, _ = await setup(db)
    refs = ["w/m1", "w/m2", "w/m3"]
    async with db() as session:
        row = await connections.upsert_connection(
            session, project_id=project.id, plugin_id="plan", new=NEW, created_by="a"
        )
        for ref in refs:
            await connections.set_sync(
                session, project.id, row.id, ref, {"status": "failed"}
            )
        await connections.drop_sync(session, project.id, row.id, refs[:2])
        await session.commit()
        stored = await connections.get_connection(session, project.id, row.id)
    assert stored is not None
    resources = stored.sync["resources"]
    assert isinstance(resources, dict)
    assert set(resources) == {"w/m3"}


async def test_the_repo_map_reads_code_files_and_their_symbols_only(
    db: Sessions,
) -> None:
    """ADR 0016 §1: files (no tests, no JSON), classes, functions and methods, by path
    and line; never another repo's or another project's."""
    ids = await seed(db, "map")
    other = await seed(db, "other")
    variable = node("app/rates.py#RATE").model_copy(update={"symbol_kind": "variable"})
    method = node("app/rates.py#Rates::net").model_copy(
        update={"symbol_kind": "method", "start_line": 4, "signature": "(self)"}
    )
    graph_nodes = [
        node("app/rates.py", kind="file"),
        node("app/rates.py#Rates").model_copy(update={"symbol_kind": "class"}),
        method,
        variable,
        node("app/schema.json", kind="file"),
        node("tests/test_rates.py", kind="file"),
        node("tests/test_rates.py#test_net"),
    ]
    await load(db, ids, graph_nodes, [])
    await load(db, other, [node("app/elsewhere.py", kind="file")], [])
    async with db() as session:
        found = await explorations.map_nodes(session, ids[1], ids[2], REPO)
    assert [(n.path, n.ref, n.symbol_kind) for n in found] == [
        ("app/rates.py", None, None),
        ("app/rates.py", "app/rates.py#Rates", "class"),
        ("app/rates.py", "app/rates.py#Rates::net", "method"),
    ]
    assert found[2].signature == "(self)"


async def test_the_test_calls_into_chosen_functions(db: Sessions) -> None:
    """ADR 0016 §3: a test calling a chosen function is a call site in tests; a code
    caller isn't one (the graph's hop lists it), nor is another project's test."""
    ids = await seed(db, "tests")
    graph_nodes = [
        node("app/rates.py#net"),
        node("app/payout.py#compute"),
        node("tests/test_rates.py#test_net"),
    ]
    edges = [
        edge("tests/test_rates.py#test_net", "app/rates.py#net"),
        edge("app/payout.py#compute", "app/rates.py#net"),
    ]
    await load(db, ids, graph_nodes, edges)
    net = f"{REPO}:app/rates.py#net"
    async with db() as session:
        found = await explorations.test_calls(session, ids[1], [net])
        other = await explorations.test_calls(session, uuid.uuid4(), [net])
        none = await explorations.test_calls(session, ids[1], [])
    assert found == [
        (f"{REPO}:tests/test_rates.py#test_net", "tests/test_rates.py", net)
    ]
    assert (other, none) == ([], [])
