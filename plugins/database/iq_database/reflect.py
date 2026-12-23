"""What a connection reads of the catalog (ADR 0013 §6), live: the tables to scope and
one table's attrs, through ``inceptiq_sdk.sql``. No catalog SQL beyond the engine's
estimates."""

from pydantic import JsonValue

from inceptiq_sdk import Resource
from inceptiq_sdk.sql import MAX_HEAD, Database
from inceptiq_sdk.tables import TableAttrs, split_ref
from iq_database import types
from iq_database.config import DatabaseConfig
from iq_database.engines import EngineBase
from iq_database.engines.base import MAX_TABLES


def resource(ref: str, name: str, view: bool, estimate: int | None) -> Resource:
    schema = ref.partition(".")[0]
    attrs: dict[str, JsonValue] = {
        "schema": schema,
        "view": view,
        "rows_estimate": estimate,
    }
    return Resource(ref=ref, name=name, attrs=attrs)


async def resources(
    db: Database, engine: EngineBase, config: DatabaseConfig
) -> list[Resource]:
    """Every table and view of the business's schemas, at most ``MAX_TABLES``."""
    schemas = await engine.schemas(db, config)
    found = await db.tables(schemas)
    found = sorted(found, key=lambda t: (t.schema, t.name))[:MAX_TABLES]
    estimates: dict[str, dict[str, int | None]] = {}
    for schema in sorted({t.schema for t in found}):
        estimates[schema] = await engine.estimates(db, schema)
    return [
        resource(t.ref, t.name, t.view, estimates[t.schema].get(t.name)) for t in found
    ]


async def table(db: Database, engine: EngineBase, ref: str) -> TableAttrs:
    """One table's attrs, read now: the reflection, its estimate, and its first
    rows for the sample and the code lists."""
    schema, name = split_ref(ref)
    reflected = await db.reflect(ref)
    estimate = (await engine.estimates(db, schema, [name])).get(name)
    columns = types.readable(reflected)
    head = await db.head(ref, columns, MAX_HEAD) if columns else []
    return types.attrs(reflected, estimate, columns, head)
