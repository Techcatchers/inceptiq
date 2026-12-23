"""An open database connection (ADR 0013 §6, §8): its health (the privilege check,
again), the tables to scope, one table's node per sync, and capped reads for a
simulation. Recorded mode replays ``recorded/catalog_<engine>.json`` through the same
mapping, with no socket."""

from datetime import UTC, datetime

from pydantic import BaseModel, SecretStr

from inceptiq_sdk import (
    Batch,
    ConfigError,
    Connection,
    ConnectRefused,
    DatabaseError,
    Health,
    Mode,
    Node,
    Provenance,
    QueryRefused,
    RecordedSource,
    Resource,
    Scope,
)
from inceptiq_sdk.sql import Database
from inceptiq_sdk.tables import (
    TABLE,
    Cell,
    RowColumn,
    RowQuery,
    Rows,
    Table,
    TableAttrs,
    split_ref,
    table_version,
)
from iq_database import reflect, types
from iq_database.config import DatabaseConfig, Engine
from iq_database.engines import KINDS

SYSTEM = "database"


class Recorded(BaseModel):
    """One table of a recorded catalog: the reflection, the estimate and its head."""

    table: Table
    rows_estimate: int | None
    columns: list[str]
    head: list[list[Cell]]


class Catalog(BaseModel):
    tables: list[Recorded]


class DatabaseConnection(Connection):
    def __init__(
        self,
        mode: Mode,
        config: DatabaseConfig,
        password: SecretStr | None,
        recorded: RecordedSource | None = None,
    ) -> None:
        self.mode = mode
        self._config = config
        self._password = password
        self._recorded = recorded
        self._engine_name = config.engine or Engine.POSTGRES
        self._engine = KINDS[self._engine_name]()
        self._db: Database | None = None

    def _catalog(self) -> dict[str, Recorded]:
        assert self._recorded is not None  # noqa: S101 - recorded mode only
        raw = self._recorded.json(f"catalog_{self._engine_name}.json")
        return {t.table.ref: t for t in Catalog.model_validate(raw).tables}

    def _seen(self, ref: str, version: str) -> Provenance:
        at = self._recorded.recorded_at if self._recorded else datetime.now(UTC)
        return Provenance(
            source_system=SYSTEM, source_ref=ref, source_version=version, observed_at=at
        )

    async def _database(self) -> Database:
        if self._db is None:
            content = None
            if self._engine_name is Engine.SQLITE:
                if self.upload is None:
                    raise ConfigError("file: required", fields=("file",))
                content = await self.upload()
            self._db = await self._engine.open(self._config, self._password, content)
        return self._db

    async def health(self) -> Health:
        if self._recorded is not None:
            return Health(ok=True, mode=self.mode, detail="recorded catalog")
        try:
            checked = await self._engine.check(await self._database())
        except DatabaseError as exc:
            refused = self._engine.refusal(exc)
        else:
            if checked.refused:
                raise ConnectRefused("role_can_write", privileges=checked.refused)
            return Health(ok=True, mode=self.mode, detail="read-only user checked")
        raise refused

    async def resources(self) -> list[Resource]:
        """The tables and views this user can read, by schema."""
        if self._recorded is not None:
            return [
                reflect.resource(ref, t.table.name, t.table.view, t.rows_estimate)
                for ref, t in sorted(self._catalog().items())
            ]
        return await reflect.resources(
            await self._database(), self._engine, self._config
        )

    async def _attrs(self, ref: str) -> TableAttrs:
        if self._recorded is None:
            return await reflect.table(await self._database(), self._engine, ref)
        found = self._catalog().get(ref)
        if found is None:
            raise QueryRefused("schema_changed", "the table isn't in the catalog")
        return types.attrs(found.table, found.rows_estimate, found.columns, found.head)

    async def export_config(self, scope: Scope) -> Batch:
        """Export each scoped table's columns, keys, size and first rows."""
        nodes: list[Node] = []
        for ref in scope.resources:
            attrs = await self._attrs(ref)
            nodes.append(
                Node(
                    kind=TABLE,
                    ref=ref,
                    name=split_ref(ref)[1],
                    attrs=attrs.model_dump(mode="json", by_alias=True),
                    provenance=self._seen(ref, table_version(attrs)),
                )
            )
        return Batch(nodes=nodes)

    def _recorded_read(self, query: RowQuery) -> Rows:
        found = self._catalog().get(query.table)
        if found is None:
            raise QueryRefused("schema_changed", "the table isn't in the catalog")
        if query.joins or query.where:
            raise QueryRefused("invalid_query", "recorded reads take columns only")
        at = {name: i for i, name in enumerate(found.columns)}
        if any(c.table != query.table or c.column not in at for c in query.columns):
            raise QueryRefused("schema_changed", "a column isn't in the catalog")
        types_ = {c.name: c.type for c in found.table.columns}
        rows = [[row[at[c.column]] for c in query.columns] for row in found.head]
        return Rows(
            columns=[
                RowColumn(table=c.table, column=c.column, type=types_[c.column])
                for c in query.columns
            ],
            rows=rows[: query.limit],
            truncated=len(rows) > query.limit,
            provenance=self._seen(query.table, table_version(found.table)),
        )

    async def read_rows(self, query: RowQuery) -> Rows:
        """Read a simulation's rows: at most the query's limit, by primary key."""
        if self._recorded is not None:
            return self._recorded_read(query)
        read = await (await self._database()).select(query)
        return Rows(
            columns=read.columns,
            rows=read.rows,
            truncated=read.truncated,
            provenance=self._seen(query.table, read.version),
        )

    async def aclose(self) -> None:
        try:
            if self._db is not None:
                await self._db.aclose()
        finally:
            self._db = None
            await self._engine.close()
