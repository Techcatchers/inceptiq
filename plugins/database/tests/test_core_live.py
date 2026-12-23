"""The plugin through core on a real server (``test-mysql``, ADR 0013 §3, §7, §8):
connect, index and read through the guard, with no host, user, database or table name
in any log line; then a grant added later fails the health check, with its code."""

import ipaddress
import json
import os
from collections.abc import AsyncIterator

import pytest
from pydantic import SecretStr

from core.db import new_session
from core.db.repos import connections, profile
from core.db.rows import IntegrationScope
from core.integrations import Registry, credentials, service, sync, table_read
from core.integrations.netguard import Guard
from core.logging import captured
from inceptiq_sdk.tables import RowQuery
from plugins.database.tests.servers import (
    DB,
    MYSQL_PORT,
    PASSWORDS,
    READER,
    mysql_admin,
    mysql_world,
)

pytestmark = [pytest.mark.integration, pytest.mark.anyio]
INVOICE = f"{DB}.invoice"
CONFIG = {
    "engine": "mysql",
    "host": "localhost",
    "port": MYSQL_PORT,
    "database": DB,
    "user": READER,
    "tls": "off",
}
NEVER = ("localhost", "127.0.0.1", READER, DB, "invoice", "customer", "Client")


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


@pytest.fixture
async def registry(engine_on: None) -> AsyncIterator[Registry]:
    del engine_on
    own = (os.environ["DATABASE_URL"], os.environ["REDIS_URL"])
    # localhost may answer ::1 too: every address must pass, so both are listed.
    loopback = (ipaddress.ip_network("127.0.0.1/32"), ipaddress.ip_network("::1/128"))
    found = Registry.load(["database"], {}, guard=Guard(loopback, own))
    sync.configure(
        found,
        redis_url="redis://unused",
        index_slots=1,
        plan_embeddings=False,
    )
    with mysql_world():
        try:
            yield found
        finally:
            await found.aclose()


async def test_the_flow_logs_no_name_and_a_later_grant_fails_health(
    registry: Registry,
) -> None:
    form = credentials.Form(CONFIG, {"password": SecretStr(PASSWORDS[READER])})
    query = RowQuery.model_validate(
        {
            "table": INVOICE,
            "columns": [{"table": INVOICE, "column": "name"}],
            "where": [
                {
                    "column": {"table": INVOICE, "column": "status"},
                    "op": "eq",
                    "value": "paid",
                }
            ],
            "limit": 3,
        }
    )
    with captured() as logs:
        async with new_session() as s:
            await profile.put_org(s, slug="kestrel", name="K")
            project = await profile.create_project(s, name="Comp")
            row = await credentials.connect(
                s, registry, project, "database", form, by="ada"
            )
            row = await service.refresh(s, registry, row)
            assert row.health == "ok"
            scope = IntegrationScope(resources=[INVOICE])
            await connections.put_scope(
                s, project.id, row.id, scope=scope, enabled=True
            )
            await s.commit()
        await sync.sync_resource(
            project_id=str(project.id), connection_id=str(row.id), ref=INVOICE
        )
        async with new_session() as s:
            read = await table_read.read_rows(s, registry, project.id, query)
    assert read.rows == [["SI-0003"], ["SI-0006"], ["SI-0009"]]
    events = {line["event"] for line in logs}
    assert {
        "plugin.connected",
        "plugin.health",
        "plugin.sync",
        "plugin.read_rows",
    } <= events
    text = json.dumps(logs, default=str)
    for name in (*NEVER, PASSWORDS[READER]):
        assert name not in text, name
    mysql_admin(f"GRANT INSERT ON {DB}.* TO '{READER}'@'%'")
    async with new_session() as s:
        failed = await service.refresh(s, registry, row)
    assert failed.health == "failed"
    assert failed.details is not None
    assert (failed.details.health_code, failed.details.privileges) == (
        "role_can_write",
        ["INSERT"],
    )
