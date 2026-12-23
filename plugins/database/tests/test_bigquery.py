"""Opt-in live smoke for the seeded BigQuery dataset.

Run after ``make seed-bigquery`` with ``IQ_TEST_BIGQUERY_PROJECT`` set. Application
default credentials are the only credential source; no key is accepted by the app.
"""

import os

import pytest
from iq_database import plugin
from iq_database.config import DatabaseConfig

from core.db import new_session, session_scope
from core.db.repos import connections, profile
from core.db.repos import tables as table_repo
from core.db.rows import IntegrationScope
from core.integrations import (
    Registry,
    credentials,
    service,
    sync,
    sync_queue,
    table_read,
)
from core.integrations.netguard import Guard
from inceptiq_sdk import Scope
from inceptiq_sdk.tables import RowQuery, TableAttrs

pytestmark = [pytest.mark.anyio, pytest.mark.live]


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


def config() -> dict[str, str]:
    project = os.getenv("IQ_TEST_BIGQUERY_PROJECT")
    if not project:
        pytest.skip("set IQ_TEST_BIGQUERY_PROJECT for the BigQuery live smoke")
    return {
        "engine": "bigquery",
        "project": project,
        "dataset": os.getenv("IQ_TEST_BIGQUERY_DATASET", "iq_synthetic_erp"),
        "location": os.getenv("IQ_TEST_BIGQUERY_LOCATION", "US"),
    }


async def test_seeded_dataset_connects_indexes_and_reads_fresh_rows() -> None:
    settings = config()
    checked = await plugin.verify_credentials(
        DatabaseConfig.model_validate(settings), None
    )
    assert checked.server_version == "BigQuery GoogleSQL"
    connection = await plugin.connect(settings, {})
    table = f"{settings['dataset']}.tabSales_Invoice"
    try:
        assert (await connection.health()).ok
        assert table in {resource.ref for resource in await connection.resources()}
        (node,) = (await connection.export_config(Scope(resources=[table]))).nodes
        rows = await connection.read_rows(
            RowQuery.model_validate(
                {
                    "table": table,
                    "columns": [
                        {"table": table, "column": "name"},
                        {"table": table, "column": "grand_total"},
                    ],
                    "where": [
                        {
                            "column": {"table": table, "column": "deal_id"},
                            "op": "eq",
                            "value": "DL-4471",
                        }
                    ],
                    "limit": 5,
                }
            )
        )
    finally:
        await connection.aclose()
    attrs = TableAttrs.model_validate(node.attrs)
    assert {column.name for column in attrs.columns} >= {"deal_id", "grand_total"}
    assert [row[0] for row in rows.rows] == ["SINV-4471", "SINV-4471-RET"]


@pytest.mark.integration
async def test_app_stores_indexes_and_reads_the_bigquery_connection(
    engine_on: None,
) -> None:
    """Exercise the live source through the app's registry, store, sync and read path."""
    del engine_on
    settings = config()
    table = f"{settings['dataset']}.tabSales_Invoice"
    registry = Registry.load(["database"], {}, guard=Guard((), ()))
    try:
        async with new_session() as session:
            await profile.put_org(session, slug="bigquery-live", name="BigQuery live")
            project = await profile.create_project(session, name="BigQuery smoke")
            row = await credentials.connect(
                session,
                registry,
                project,
                "database",
                credentials.Form(settings, {}),
                by="live-test",
            )
            row = await service.refresh(session, registry, row)
            assert row.health == "ok"
            assert row.resources is not None
            assert table in {resource.ref for resource in row.resources}
            scoped = await connections.put_scope(
                session,
                project.id,
                row.id,
                scope=IntegrationScope(resources=[table]),
                enabled=True,
            )
            assert scoped is not None
            await sync_queue.scope_changed(session, row, scoped)
            await session.commit()
        sync.configure(
            registry,
            redis_url="redis://unused",
            index_slots=1,
            plan_embeddings=False,
        )
        await sync.sync_resource(
            project_id=str(project.id), connection_id=str(row.id), ref=table
        )
        async with session_scope() as session:
            stored = await connections.get_connection(session, project.id, row.id)
            nodes = await table_repo.table_nodes(session, project.id, refs=[table])
        assert stored is not None
        resources = stored.sync.get("resources")
        assert isinstance(resources, dict)
        status = resources.get(table)
        assert isinstance(status, dict)
        assert status.get("status") == "ok"
        assert len(nodes) == 1
        query = RowQuery.model_validate(
            {
                "table": table,
                "columns": [
                    {"table": table, "column": "name"},
                    {"table": table, "column": "grand_total"},
                ],
                "where": [
                    {
                        "column": {"table": table, "column": "deal_id"},
                        "op": "eq",
                        "value": "DL-4471",
                    }
                ],
                "limit": 5,
            }
        )
        async with new_session() as session:
            read = await table_read.read_rows(session, registry, project.id, query)
        assert [source[0] for source in read.rows] == ["SINV-4471", "SINV-4471-RET"]
    finally:
        await registry.aclose()
