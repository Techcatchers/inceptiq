"""The SQL facade (ADR 0013 §1): plugins reach a database only through it, as HTTP goes
through ``inceptiq_sdk.http``. The only module in the SDK that imports SQLAlchemy.

- **Every statement of a read is built from a ``RowQuery``** against the tables as
  reflected live: an identifier the catalog doesn't list is refused before any SQL is
  sent, every value is a bound parameter, and every read has a ``LIMIT``.
- **Errors never quote the driver:** a driver's message may name a host, a user or a
  value, so ``DatabaseError`` keeps its code only, and nothing is chained.

Note: a sync engine in ``asyncio.to_thread`` with ``NullPool``, a fresh connection
per operation. Add a pool if a simulation's reads outgrow it.
"""

import asyncio
import ssl
import uuid
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from typing import Any, cast

import sqlalchemy as sa
from pydantic import SecretStr
from sqlalchemy import event
from sqlalchemy import exc as sa_exc
from sqlalchemy.engine import Connection as SAConnection
from sqlalchemy.engine import Engine, Inspector
from sqlalchemy.pool import NullPool

from inceptiq_sdk.errors import ConfigError, DatabaseError, QueryRefused
from inceptiq_sdk.tables import (
    MAX_COLUMNS,
    MAX_COMMENT,
    Cell,
    Column,
    ColumnRef,
    ColumnType,
    Filter,
    RowColumn,
    RowQuery,
    Table,
    bind,
    cell,
    columns_version,
    split_ref,
)

MAX_HEAD = 1_000
"""The most rows ``head`` reads: the code lists' window (ADR 0013 §6)."""
_NONE = ColumnRef(table="-.-", column="-")
type Creator = Callable[[], Any]
"""Makes a DB-API connection (``Any``: each driver has its own type)."""

_KINDS: tuple[tuple[type | tuple[type, ...], ColumnType], ...] = (
    (bool, ColumnType.BOOL),  # before int: bool is an int
    (int, ColumnType.INT),
    ((Decimal, float), ColumnType.DECIMAL),
    (datetime, ColumnType.DATETIME),  # before date: a datetime is a date
    (date, ColumnType.DATE),
    ((str, uuid.UUID), ColumnType.STR),
)


@dataclass(frozen=True)
class TableName:
    schema: str
    name: str
    view: bool

    @property
    def ref(self) -> str:
        return f"{self.schema}.{self.name}"


@dataclass(frozen=True)
class Selected:
    """A read, before the plugin adds its provenance: ``version`` is the sha256 of the
    base table's reflected columns, as ``Database.reflect`` would give it."""

    columns: list[RowColumn]
    rows: list[list[Cell]]
    truncated: bool
    version: str


def column_type(sql_type: sa.types.TypeEngine[Any]) -> ColumnType:
    """A reflected type's kind, from the Python type its values arrive as."""
    try:
        python = sql_type.python_type
    except NotImplementedError:
        return ColumnType.OTHER
    for classes, kind in _KINDS:
        if issubclass(python, classes):
            return kind
    return ColumnType.OTHER


def _db_type(sql_type: sa.types.TypeEngine[Any], dialect: sa.Dialect) -> str:
    try:
        return str(sql_type.compile(dialect=dialect))
    except sa_exc.SQLAlchemyError:
        return type(sql_type).__name__


def _comment(text: object) -> str | None:
    return text[:MAX_COMMENT] if isinstance(text, str) and text else None


def _references(insp: Inspector, schema: str, name: str) -> dict[str, ColumnRef]:
    found: dict[str, ColumnRef] = {}
    for key in insp.get_foreign_keys(name, schema=schema):
        table = f"{key.get('referred_schema') or schema}.{key['referred_table']}"
        pairs = zip(key["constrained_columns"], key["referred_columns"], strict=False)
        for column, referred in pairs:
            found[column] = ColumnRef(table=table, column=referred)
    return found


def _reflect(conn: SAConnection, schema: str, name: str) -> Table:
    insp = sa.inspect(conn)
    if not insp.has_table(name, schema=schema):
        raise QueryRefused("schema_changed", "the table isn't in the catalog")
    references = _references(insp, schema, name)
    commented = insp.dialect.supports_comments
    columns: list[Column] = []
    for col in insp.get_columns(name, schema=schema)[:MAX_COLUMNS]:
        sql_type = col["type"]
        columns.append(
            Column(
                name=col["name"],
                type=column_type(sql_type),
                db_type=_db_type(sql_type, conn.dialect),
                nullable=col["nullable"],
                comment=_comment(col.get("comment")),
                references=references.get(col["name"]),
                enum=list(getattr(sql_type, "enums", None) or ()) or None,
            )
        )
    comment = insp.get_table_comment(name, schema=schema)["text"] if commented else None
    return Table(
        schema=schema,
        name=name,
        view=name in insp.get_view_names(schema=schema),
        comment=_comment(comment),
        primary_key=list(
            insp.get_pk_constraint(name, schema=schema)["constrained_columns"] or ()
        ),
        columns=columns,
    )


class _Read:
    """One ``RowQuery`` compiled against the live catalog."""

    def __init__(self, conn: SAConnection, query: RowQuery | None = None) -> None:
        self.conn = conn
        self.query = query or RowQuery(table="-.-", columns=[_NONE], limit=1)
        self.tables: dict[str, sa.Table] = {}

    def table(self, ref: str) -> sa.Table:
        schema, name = split_ref(ref)
        try:
            found = sa.Table(
                name, sa.MetaData(), schema=schema, autoload_with=self.conn
            )
        except sa_exc.NoSuchTableError:
            raise QueryRefused(
                "schema_changed", "a table isn't in the catalog"
            ) from None
        self.tables[ref] = found
        return found

    def column(self, ref: ColumnRef) -> sa.ColumnElement[Any]:
        table = self.tables.get(ref.table)
        if table is None:
            raise QueryRefused("invalid_query", "a column's table isn't in the read")
        if ref.column not in table.c:
            raise QueryRefused("schema_changed", "a column isn't in the catalog")
        found = table.c[ref.column]
        if column_type(found.type) is ColumnType.OTHER:
            raise QueryRefused("invalid_query", "a column's type can't be read")
        return found

    def source(self) -> sa.FromClause:
        source: sa.FromClause = self.table(self.query.table)
        for join in self.query.joins:
            left = self.column(join.column)
            if join.to.table in self.tables:
                raise QueryRefused("invalid_query", "a join brings in a table twice")
            self.table(join.to.table)
            source = source.outerjoin(
                self.tables[join.to.table], left == self.column(join.to)
            )
        return source

    def condition(self, where: Filter) -> sa.ColumnElement[bool]:
        col = self.column(where.column)
        kind = column_type(col.type)
        try:
            if where.op == "in":
                return col.in_([bind(v, kind) for v in cast("list[Cell]", where.value)])
            if where.op == "is_null":
                return col.is_(None)
            if where.op == "not_null":
                return col.is_not(None)
            value = bind(cast("Cell", where.value), kind)
        except ValueError, TypeError, InvalidOperation:
            raise QueryRefused(
                "invalid_query", "a value isn't its column's type"
            ) from None
        ops: dict[str, Callable[[object], sa.ColumnElement[bool]]] = {
            "eq": col.__eq__,
            "ne": col.__ne__,
            "lt": col.__lt__,
            "le": col.__le__,
            "gt": col.__gt__,
            "ge": col.__ge__,
        }
        return ops[where.op](value)

    def run(self) -> Selected:
        source = self.source()
        selected = [self.column(ref) for ref in self.query.columns]
        clauses = [self.condition(where) for where in self.query.where]
        base = self.tables[self.query.table]
        order = list(base.primary_key.columns) or selected
        limit = self.query.limit
        statement = (
            sa.select(*selected)
            .select_from(source)
            .where(*clauses)
            .order_by(*order)
            .limit(limit + 1)
        )
        found = self.conn.execute(statement).all()
        dialect = self.conn.dialect
        return Selected(
            columns=[
                RowColumn(table=ref.table, column=ref.column, type=column_type(c.type))
                for ref, c in zip(self.query.columns, selected, strict=True)
            ],
            rows=[[cell(value) for value in row] for row in found[:limit]],
            truncated=len(found) > limit,
            version=columns_version(
                (c.name, _db_type(c.type, dialect), bool(c.nullable))
                for c in base.columns
            ),
        )


def _head(
    conn: SAConnection, ref: str, columns: Sequence[str], limit: int
) -> list[list[Cell]]:
    read = _Read(conn)
    table = read.table(ref)
    selected = [read.column(ColumnRef(table=ref, column=name)) for name in columns]
    order = list(table.primary_key.columns) or selected
    found = conn.execute(sa.select(*selected).order_by(*order).limit(limit)).all()
    return [[cell(value) for value in row] for row in found]


def _count(conn: SAConnection, ref: str) -> int:
    table = _Read(conn).table(ref)
    return int(conn.execute(sa.select(sa.func.count()).select_from(table)).scalar_one())


_TLS_WORDS = ("ssl", "certificate", "tls")
_AUTH_WORDS = ("authentication", "access denied", "credentials", "permission denied")


def _says(exc: BaseException, words: tuple[str, ...]) -> bool:
    """Whether a driver error's chain says one of ``words``: its message is read here,
    never kept. A connect failure often has no code to go by."""
    seen: BaseException | None = exc
    while seen is not None:
        if isinstance(seen, ssl.SSLError) and "ssl" in words:
            return True
        text = str(seen).lower()
        if any(word in text for word in words):
            return True
        seen = seen.__cause__ or seen.__context__
    return False


def _driver_error(exc: sa_exc.DBAPIError) -> DatabaseError:
    orig = exc.orig
    code = getattr(orig, "sqlstate", None) or getattr(orig, "sqlite_errorname", None)
    if (
        code is None
        and orig is not None
        and orig.args
        and isinstance(orig.args[0], int)
    ):
        code = str(orig.args[0])
    if orig is None:
        return DatabaseError(code)
    return DatabaseError(
        code, tls=_says(orig, _TLS_WORDS), auth=_says(orig, _AUTH_WORDS)
    )


class Database:
    """An opened database: reflection, reads and the plugin's own catalog SQL."""

    def __init__(self, engine: Engine) -> None:
        self._engine = engine

    def _sync[T](self, work: Callable[[SAConnection], T]) -> T:
        try:
            with self._engine.connect() as conn:
                return work(conn)  # never committed: closing rolls back
        except sa_exc.DBAPIError as exc:
            failed = _driver_error(exc)
        except sa_exc.SQLAlchemyError:
            failed = DatabaseError(None)
        except ConfigError, QueryRefused:
            raise
        except Exception as exc:  # noqa: BLE001 - cloud dialects raise SDK errors
            failed = DatabaseError(None, auth=_says(exc, _AUTH_WORDS))
        raise failed  # outside the except: the driver's error isn't its __context__

    async def _run[T](self, work: Callable[[SAConnection], T]) -> T:
        return await asyncio.to_thread(self._sync, work)

    async def schemas(self) -> list[str]:
        """Every schema the catalog lists, system ones included."""
        return await self._run(lambda conn: list(sa.inspect(conn).get_schema_names()))

    async def tables(self, schemas: Sequence[str] | None = None) -> list[TableName]:
        """The tables and views of ``schemas``; ``None``: every schema the catalog
        lists, system schemas included (the plugin leaves those out)."""

        def work(conn: SAConnection) -> list[TableName]:
            insp = sa.inspect(conn)
            found: list[TableName] = []
            for schema in insp.get_schema_names() if schemas is None else schemas:
                found += [
                    TableName(schema, name, view=False)
                    for name in insp.get_table_names(schema=schema)
                ]
                found += [
                    TableName(schema, name, view=True)
                    for name in insp.get_view_names(schema=schema)
                ]
            return found

        return await self._run(work)

    async def reflect(self, ref: str) -> Table:
        """One table or view, as the catalog describes it now.

        Raises:
            QueryRefused: ``schema_changed``, the catalog doesn't list it.
            DatabaseError: The driver failed.
        """
        schema, name = split_ref(ref)
        return await self._run(lambda conn: _reflect(conn, schema, name))

    async def select(self, query: RowQuery) -> Selected:
        """Read ``query``'s rows: ``limit`` at most, ``truncated`` when more matched.

        Raises:
            QueryRefused: ``schema_changed`` (a table or column the live catalog
                doesn't list) or ``invalid_query``, before any read is sent.
            DatabaseError: The driver failed.
        """
        return await self._run(lambda conn: _Read(conn, query).run())

    async def head(
        self, ref: str, columns: Sequence[str], limit: int
    ) -> list[list[Cell]]:
        """The first ``limit`` rows (at most ``MAX_HEAD``) of ``columns``, by primary
        key: for a plugin's sample rows and code lists, never for a simulation.

        Raises:
            QueryRefused: As ``select``.
            DatabaseError: The driver failed.
        """
        limit = max(1, min(limit, MAX_HEAD))
        return await self._run(lambda conn: _head(conn, ref, columns, limit))

    async def count(self, ref: str) -> int:
        """How many rows a table holds, counted (a small database's estimate)."""
        return await self._run(lambda conn: _count(conn, ref))

    async def rows(
        self, sql: str, params: Mapping[str, object] | None = None
    ) -> list[tuple[object, ...]]:
        """The plugin's own catalog SQL (estimates, privileges), its values bound."""
        return await self._run(
            lambda conn: [
                tuple(row) for row in conn.execute(sa.text(sql), dict(params or {}))
            ]
        )

    async def scalar(
        self, sql: str, params: Mapping[str, object] | None = None
    ) -> object:
        """The first value of the plugin's own catalog SQL; ``None`` when no row."""
        return await self._run(
            lambda conn: conn.execute(sa.text(sql), dict(params or {})).scalar()
        )

    async def aclose(self) -> None:
        await asyncio.to_thread(self._engine.dispose)


def _session_setup(engine: Engine, setup: Sequence[str]) -> None:
    """Run ``setup`` on every new connection, then commit it: a ``SET`` in a
    transaction that rolls back is undone, and it changes the session, never data."""

    def run(dbapi_connection: Any, _record: object) -> None:  # Any: the driver's own
        cursor = dbapi_connection.cursor()
        try:
            for statement in setup:
                cursor.execute(statement)
        finally:
            cursor.close()
        dbapi_connection.commit()

    event.listen(engine, "connect", run)


def open(
    url: str,
    *,
    password: SecretStr | None = None,
    connect_args: Mapping[str, object] | None = None,
    creator: Creator | None = None,
    setup: Sequence[str] = (),
) -> Database:
    """A database, opened lazily: no connection is made until the first operation.

    Args:
        url: A SQLAlchemy URL without its password; it names the driver.
        password: Set on the URL here, so it's escaped and never formatted into text.
        connect_args: Passed to the driver's ``connect``.
        creator: Makes each DB-API connection instead (an in-memory copy, say).
        setup: Statements run on every new connection, such as session limits.

    Raises:
        ConfigError: The URL doesn't parse or its driver isn't installed. Nothing is
            chained: the URL's text may hold a secret.
    """
    try:
        parsed = sa.make_url(url)
        if password is not None:
            parsed = parsed.set(password=password.get_secret_value())
        engine = sa.create_engine(
            parsed,
            poolclass=NullPool,
            connect_args=dict(connect_args or {}),
            hide_parameters=True,  # a driver error never echoes a bound value
            **({"creator": creator} if creator is not None else {}),
        )
    except sa_exc.ArgumentError, sa_exc.NoSuchModuleError, ImportError:
        refused = ConfigError("the database URL or its driver isn't usable")
    else:
        if setup:
            _session_setup(engine, setup)
        return Database(engine)
    raise refused  # outside the except: the URL isn't in its __context__
