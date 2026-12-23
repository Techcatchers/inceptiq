"""Writes the recorded files (ADR 0013 §12): ``catalog_<engine>.json``, the world as
the plugin reads it on each engine, replayed in recorded mode by the contract tests;
and ``demo_schema.json``, ``demo-erpdb``'s tables as core stores them (marked by the
heuristic, with their samples and code lists), the fixture ADR 0012's mapping cases
read by path.

``uv run python -m plugins.database.tests.capture`` with compose's Postgres,
``test-mysql`` and ``demo-erpdb`` up (``make dbs``). Synthetic rows only."""

import asyncio
import json
from pathlib import Path

from iq_database import plugin
from iq_database.config import DatabaseConfig, Engine, Tls
from iq_database.engines import KINDS, EngineBase
from iq_database.reflect import resources
from iq_database.types import readable
from pydantic import SecretStr

from core.integrations import table_sync
from inceptiq_sdk import Scope
from inceptiq_sdk.sql import Database
from plugins.database.tests.servers import (
    DB,
    MYSQL_PORT,
    PASSWORDS,
    READER,
    mysql_world,
    pg_server,
    postgres_world,
)
from plugins.database.tests.world import sqlite_bytes
from synthetic.erp_db import READER_PASSWORD

RECORDED = Path(__file__).resolve().parents[1] / "iq_database" / "recorded"
HEAD = 60
"""Rows kept per table: enough for a code list (50), small enough to read."""
PG_HOST, PG_ADDRESS, PG_PORT = pg_server()
SERVERS: dict[Engine, dict[str, object]] = {
    Engine.POSTGRES: {
        "host": PG_HOST,
        "address": PG_ADDRESS,
        "port": PG_PORT,
        "database": DB,
    },
    Engine.MYSQL: {
        "host": "localhost",
        "address": "127.0.0.1",
        "port": MYSQL_PORT,
        "database": DB,
    },
}


async def _catalog(
    db: Database, engine: EngineBase, config: DatabaseConfig
) -> dict[str, object]:
    tables: list[dict[str, object]] = []
    for found in await resources(db, engine, config):
        table = await db.reflect(found.ref)
        columns = readable(table)
        tables.append(
            {
                "table": table.model_dump(mode="json", by_alias=True),
                "rows_estimate": found.attrs["rows_estimate"],
                "columns": columns,
                "head": await db.head(found.ref, columns, HEAD),
            }
        )
    return {"tables": tables}


async def capture(name: Engine) -> None:
    content = sqlite_bytes() if name is Engine.SQLITE else None
    fields = SERVERS.get(name, {})
    config = DatabaseConfig.model_validate(
        {"engine": name, "user": READER, "tls": Tls.OFF} | fields
    )
    engine = KINDS[name]()
    db = await engine.open(config, SecretStr(PASSWORDS[READER]), content)
    try:
        catalog = await _catalog(db, engine, config)
    finally:
        await db.aclose()
        await engine.close()
    out = RECORDED / f"catalog_{name}.json"
    out.write_text(json.dumps(catalog, indent=1) + "\n", encoding="utf-8")


DEMO = {
    "engine": "mysql",
    "host": "demo-erpdb",
    "address": "127.0.0.1",
    "port": 3308,
    "database": "erp_demo",
    "user": "iq_reader",
    "tls": "off",
}


async def capture_demo() -> None:
    connection = await plugin.connect(DEMO, {"password": SecretStr(READER_PASSWORD)})
    nodes: list[dict[str, object]] = []
    try:
        for found in await connection.resources():
            batch = await connection.export_config(Scope(resources=[found.ref]))
            attrs = table_sync.checked(batch, found.ref)
            stored = table_sync.apply_marks(found.ref, attrs, [])
            node = batch.nodes[0]
            nodes.append(
                {
                    "kind": node.kind,
                    "ref": node.ref,
                    "name": node.name,
                    "attrs": stored.model_dump(mode="json", by_alias=True),
                }
            )
    finally:
        await connection.aclose()
    out = RECORDED / "demo_schema.json"
    out.write_text(json.dumps({"nodes": nodes}, indent=1) + "\n", encoding="utf-8")


def main() -> None:
    asyncio.run(capture(Engine.SQLITE))
    with postgres_world():
        asyncio.run(capture(Engine.POSTGRES))
    with mysql_world():
        asyncio.run(capture(Engine.MYSQL))
    asyncio.run(capture_demo())


if __name__ == "__main__":
    main()
