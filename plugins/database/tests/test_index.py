"""The plugin through core (ADR 0013 §2, §6 to §8), on an uploaded file and a scratch
schema: connect by credentials, scope with a mark, the ``table`` sync, the stored
node, the frame's table list (no code list of a marked column, even one marked since
the read) and a read as read; then a column that went is ``schema_changed``."""

import uuid
from collections.abc import AsyncIterator
from dataclasses import dataclass

import pytest
from pydantic import JsonValue

from core.db import new_session, session_scope
from core.db.repos import connections, profile
from core.db.repos import tables as repo
from core.db.rows import IntegrationScope, Mark
from core.integrations import (
    Registry,
    credentials,
    service,
    sync,
    sync_queue,
    table_read,
)
from core.integrations.netguard import Guard
from core.integrations.table_sync import StoredTable
from inceptiq_sdk.tables import RowQuery
from plugins.database.tests.world import sqlite_bytes

pytestmark = [pytest.mark.integration, pytest.mark.anyio]
INV, CUS = "main.invoice", "main.customer"


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


@dataclass(frozen=True)
class World:
    registry: Registry
    project_id: uuid.UUID
    connection_id: uuid.UUID


@pytest.fixture
async def world(engine_on: None) -> AsyncIterator[World]:
    del engine_on
    registry = Registry.load(["database"], {}, guard=Guard((), ()))
    async with new_session() as s:
        await profile.put_org(s, slug="kestrel", name="K")
        project = await profile.create_project(s, name="Comp")
        form = credentials.Form(
            {"engine": "sqlite"}, {}, credentials.Upload("erp.db", sqlite_bytes())
        )
        row = await credentials.connect(
            s, registry, project, "database", form, by="ada"
        )
        row = await service.refresh(s, registry, row)
        scope = IntegrationScope(
            resources=[INV, CUS],
            marks=[Mark(table=CUS, column="customer_name", sensitive=True)],
        )
        after = await connections.put_scope(
            s, project.id, row.id, scope=scope, enabled=True
        )
        assert after is not None
        await sync_queue.scope_changed(s, row, after)
        await s.commit()
    sync.configure(
        registry,
        redis_url="redis://unused",
        index_slots=1,
        plan_embeddings=False,
    )
    try:
        yield World(registry, project.id, row.id)
    finally:
        await registry.aclose()


async def synced(w: World, ref: str) -> dict[str, JsonValue]:
    await sync.sync_resource(
        project_id=str(w.project_id), connection_id=str(w.connection_id), ref=ref
    )
    async with session_scope() as s:
        row = await connections.get_connection(s, w.project_id, w.connection_id)
    assert row is not None
    resources = row.sync["resources"]
    assert isinstance(resources, dict)
    status = resources[ref]
    assert isinstance(status, dict)
    return status


def col(table: str, name: str) -> dict[str, str]:
    return {"table": table, "column": name}


async def test_a_file_is_indexed_and_read_as_it_is(world: World) -> None:
    for ref in (INV, CUS):
        status = await synced(world, ref)
        assert (status["status"], status["error_code"]) == ("ok", None)
    assert status["columns"] == 4
    async with session_scope() as s:
        nodes = await repo.table_nodes(s, world.project_id)
    customer = StoredTable.model_validate(next(n.attrs for n in nodes if n.ref == CUS))
    assert customer.marked == ["customer_name", "email"]  # the admin's, the name's
    assert customer.suggested == ["email"]
    assert customer.sample[0]["email"] == "buyer1@client1.example"  # admins only
    query = RowQuery.model_validate(
        {
            "table": INV,
            "columns": [col(INV, "name"), col(CUS, "customer_name")],
            "joins": [{"column": col(INV, "customer"), "to": col(CUS, "name")}],
            "where": [
                {"column": col(INV, "status"), "op": "eq", "value": "on_account"}
            ],
            "limit": 2,
        }
    )
    async with new_session() as s:
        read = await table_read.read_rows(s, world.registry, world.project_id, query)
    assert read.rows == [["SI-0002", "Client 3"], ["SI-0005", "Client 6"]]
    assert read.truncated


async def test_a_marked_columns_values_never_reach_the_frame(world: World) -> None:
    await synced(world, INV)
    async with new_session() as s:
        before = await table_read.table_list(s, world.project_id, text="invoices")
        status = next(c for c in before[0].columns if c.name == "status")
        assert status.values == ["on_account", "paid", "unpaid"]
        row = await connections.get_connection(s, world.project_id, world.connection_id)
        assert row is not None
        marks = [*row.scope.marks, Mark(table=INV, column="status", sensitive=True)]
        scope = row.scope.model_copy(update={"marks": marks})
        await connections.put_scope(
            s, world.project_id, row.id, scope=scope, enabled=True
        )
        await s.commit()  # marked now, not yet read again
        frame = await table_read.table_list(s, world.project_id, text="invoices")
    dumped = "".join(t.model_dump_json() for t in frame)
    for code in ("on_account", "unpaid", "SI-0001"):
        assert code not in dumped
    assert "status" in frame[0].marked


async def test_refusals_come_before_the_read(world: World) -> None:
    await synced(world, INV)
    bad = RowQuery.model_validate(
        {
            "table": INV,
            "columns": [col(INV, "name")],
            "where": [{"column": col(INV, "status"), "op": "eq", "value": "void"}],
            "limit": 1,
        }
    )
    elsewhere = RowQuery.model_validate(
        {"table": "main.gone", "columns": [col("main.gone", "x")], "limit": 1}
    )
    async with new_session() as s:
        with pytest.raises(table_read.ReadRefused) as caught:
            await table_read.read_rows(s, world.registry, world.project_id, bad)
        assert caught.value.reason == "invalid_query"
        assert caught.value.problems == [
            "main.invoice.status: a value isn't one of its codes"
        ]
        with pytest.raises(table_read.ReadRefused) as caught:
            await table_read.read_rows(s, world.registry, world.project_id, elsewhere)
        assert caught.value.reason == "not_in_scope"


async def test_a_column_that_went_is_schema_changed(world: World) -> None:
    await synced(world, INV)
    async with new_session() as s:
        (node,) = await repo.table_nodes(s, world.project_id, refs=[INV])
        stale = StoredTable.model_validate(node.attrs)
        gone = stale.columns[0].model_copy(update={"name": "dropped"})
        attrs = stale.model_copy(update={"columns": [*stale.columns, gone]})
        node = repo.TableNode(
            system=node.system,
            ref=INV,
            attrs=attrs.model_dump(mode="json", by_alias=True),
            source_version=node.source_version,
            observed_at=node.observed_at,
        )
        await repo.load_table(
            s,
            org_id=(await profile.get_org(s)).id,  # type: ignore[union-attr]
            project_id=world.project_id,
            connection_id=world.connection_id,
            system="database",
            node=node,
        )
        await s.commit()
        query = RowQuery.model_validate(
            {"table": INV, "columns": [col(INV, "dropped")], "limit": 1}
        )
        with pytest.raises(table_read.ReadRefused) as caught:
            await table_read.read_rows(s, world.registry, world.project_id, query)
    assert caught.value.reason == "schema_changed"
    async with session_scope() as s:
        row = await connections.get_connection(s, world.project_id, world.connection_id)
    assert row is not None
    assert row.sync["resources"][INV]["error_code"] == "schema_changed"  # type: ignore[index, call-overload]


async def test_a_switched_off_connection_gives_the_frame_nothing(world: World) -> None:
    await synced(world, INV)
    async with new_session() as s:
        row = await connections.get_connection(s, world.project_id, world.connection_id)
        assert row is not None
        await connections.put_scope(
            s, world.project_id, row.id, scope=row.scope, enabled=False
        )
        await s.commit()
        assert await table_read.table_list(s, world.project_id, text="invoices") == []
        narrowed = row.scope.model_copy(update={"resources": [CUS]})
        await connections.put_scope(
            s, world.project_id, row.id, scope=narrowed, enabled=True
        )
        await s.commit()  # its node stays until the purge: out of scope, left out
        assert await table_read.table_list(s, world.project_id, text="invoices") == []
