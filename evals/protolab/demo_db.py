"""The demo's business database for PROTOLAB's mapping cases (ADR 0012 §10, ADR 0013
§12): ``demo-erpdb`` (``make dbs``), read through the database plugin directly, as the
plugin's own tests read it, so ``rows_found`` counts real rows. The connection's
settings are the eval set's (``database``), the password the synthetic database's own.

As in the job, rows go to the sandbox only: never to a model, never to a log.
"""

import asyncio
import uuid
from collections.abc import AsyncIterator, Mapping, Sequence
from contextlib import asynccontextmanager

from iq_database import plugin
from pydantic import JsonValue, SecretStr

from core.cr.records import Connected, Reader
from core.integrations.table_read import READ_TIMEOUT_S, ReadRefused, failure
from core.integrations.table_sync import StoredTable
from inceptiq_sdk import PluginError
from inceptiq_sdk.tables import RowQuery, Rows
from synthetic.erp_db import READER_PASSWORD

SOURCE = f"connection:{uuid.UUID(int=13)}"
"""A fixed connection ID: the eval has no connection row."""


@asynccontextmanager
async def demo_reader(config: Mapping[str, JsonValue]) -> AsyncIterator[Reader]:
    """A read on ``demo-erpdb`` with the set's ``database.config``.

    Raises:
        RuntimeError: it isn't running (``make dbs`` starts it): the mapping cases
            would otherwise score 0 for want of a database, not of a mapping.
    """
    password = {"password": SecretStr(READER_PASSWORD)}
    try:
        async with asyncio.timeout(READ_TIMEOUT_S):
            connection = await plugin.connect(config, password)
            healthy = (await connection.health()).ok
    except (PluginError, OSError, TimeoutError) as error:
        msg = "the mapping cases read demo-erpdb: start it with `make dbs`"
        raise RuntimeError(msg) from error
    if not healthy:
        await connection.aclose()
        msg = "demo-erpdb answered but isn't healthy: `make dbs` again"
        raise RuntimeError(msg)

    async def read(query: RowQuery) -> Rows:
        try:
            async with asyncio.timeout(READ_TIMEOUT_S):
                return await connection.read_rows(query)
        except (PluginError, TimeoutError) as exc:
            raise ReadRefused(failure(exc)) from None

    try:
        yield read
    finally:
        await connection.aclose()


def source(reader: Reader, label: str, tables: Sequence[StoredTable]) -> Connected:
    """The job's own source on the eval's read."""
    return Connected(SOURCE, label, {t.ref: t for t in tables}, reader)
