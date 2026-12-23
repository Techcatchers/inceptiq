"""Database tables as nodes, and row reads (ADR 0013 §6 and §8): no new record classes,
typed attrs.

A database plugin returns one ``table`` node per in-scope ref from ``export_config``
(ref: ``<schema>.<table>``), its attrs built from ``TableAttrs``
(``model_dump(mode="json")``). Columns live in the attrs, not as nodes. Core validates
them on read with ``check``, and so does the testkit.

Rows are read by ``Connection.read_rows(RowQuery) -> Rows``: a method, never a verb,
so rows never reach an agent tool. Cells carry no floats: a decimal arrives as exact
decimal text, a date or a time as ISO 8601.
"""

import hashlib
import json
from collections.abc import Callable, Iterable
from datetime import date, datetime, time
from decimal import Decimal
from enum import StrEnum
from typing import Annotated, Any, Literal, Self

from pydantic import (
    ConfigDict,
    Field,
    NonNegativeInt,
    StrictBool,
    StrictInt,
    StrictStr,
    StringConstraints,
    ValidationError,
    model_validator,
)

from inceptiq_sdk.errors import PluginContractError, QueryRefused, describe
from inceptiq_sdk.records import Node, Provenance, Record, Str1

TABLE = "table"
"""The node kind."""
MAX_COLUMNS = 200
MAX_SAMPLE = 5
MAX_COMMENT = 300
MAX_VALUES = 20
MAX_VALUE = 64
MAX_ROWS = 200
"""Rows a read returns at most. Note: a cap, not paging; a simulation counts its
own total (ADR 0013, seam 4)."""
MAX_TEXT = 1_000
"""A text cell is cut to this many characters. Note: no cell is long-form text
for a simulation."""

Comment = Annotated[str, StringConstraints(max_length=MAX_COMMENT)]
type Cell = StrictInt | StrictStr | StrictBool | None
"""One value read: ``int``, ``bool``, ``str`` (decimal text, ISO 8601 dates, text) or
null. Never a float."""


class ColumnType(StrEnum):
    INT = "int"
    DECIMAL = "decimal"
    STR = "str"
    DATE = "date"
    DATETIME = "datetime"
    BOOL = "bool"
    OTHER = "other"
    """Binary, JSON, arrays, intervals and the rest: never selected or mapped."""


class ColumnRef(Record):
    table: Str1
    """A table's ref, ``<schema>.<table>``."""
    column: Str1


class Column(Record):
    name: Str1
    type: ColumnType
    db_type: str
    """The database's own type name, for people."""
    nullable: bool
    comment: Comment | None = None
    references: ColumnRef | None = None
    """The column a foreign key points to."""
    enum: list[str] | None = None
    """The catalog's own values, for an enumerated type."""
    values: (
        Annotated[
            list[Annotated[str, StringConstraints(max_length=MAX_VALUE)]],
            Field(max_length=MAX_VALUES),
        ]
        | None
    ) = None
    """A ``str`` column's code list, from its data (ADR 0013 §6); never for a column
    marked personal."""


class Table(Record):
    """What reflection reads of one table or view. ``schema`` is the field's name in
    and out (``schema_`` in code: pydantic's ``BaseModel`` has a ``schema``)."""

    model_config = ConfigDict(
        frozen=True,
        extra="forbid",
        validate_by_name=True,
        validate_by_alias=True,
        serialize_by_alias=True,
    )

    schema_: Str1 = Field(alias="schema")
    name: Str1
    view: bool
    comment: Comment | None = None
    primary_key: list[str] = Field(default_factory=list[str])
    columns: list[Column] = Field(max_length=MAX_COLUMNS)

    @property
    def ref(self) -> str:
        return f"{self.schema_}.{self.name}"


class TableAttrs(Table):
    """A ``table`` node's attrs: the reflection, plus its size and a sample."""

    rows_estimate: NonNegativeInt | None
    sample: list[dict[str, Cell]] = Field(
        default_factory=list[dict[str, Cell]], max_length=MAX_SAMPLE
    )
    """Rows keyed by column name: masked by core before storing, admins only, never
    sent to a model."""


Op = Literal["eq", "ne", "lt", "le", "gt", "ge", "in", "is_null", "not_null"]
NO_VALUE: frozenset[str] = frozenset({"is_null", "not_null"})
MAX_IN = 50


class Join(Record):
    """A many-to-one join along a foreign key: ``column`` (a table already in the read)
    to ``to`` (the table it brings in)."""

    column: ColumnRef
    to: ColumnRef


class Filter(Record):
    column: ColumnRef
    op: Op
    value: Cell | list[Cell] = None
    """A list for ``in`` (at most 50), nothing for ``is_null`` and ``not_null``, one
    value otherwise. Always sent as a bound parameter."""

    @model_validator(mode="after")
    def _value_fits_op(self) -> Self:
        many = isinstance(self.value, list)
        if self.op == "in":
            if not isinstance(self.value, list) or not 1 <= len(self.value) <= MAX_IN:
                msg = f"in takes a list of 1 to {MAX_IN} values"
                raise ValueError(msg)
        elif self.op in NO_VALUE:
            if self.value is not None:
                msg = f"{self.op} takes no value"
                raise ValueError(msg)
        elif many or self.value is None:
            msg = f"{self.op} takes one value"
            raise ValueError(msg)
        return self


class RowQuery(Record):
    """One read (ADR 0013 §8), ordered by the base table's primary key so it repeats.
    Built by code from a validated mapping, never written by a model."""

    table: Str1
    """The base table's ref."""
    columns: list[ColumnRef] = Field(min_length=1, max_length=50)
    joins: list[Join] = Field(default_factory=list[Join], max_length=3)
    where: list[Filter] = Field(default_factory=list[Filter], max_length=10)
    """Combined with AND."""
    limit: int = Field(ge=1, le=MAX_ROWS)


class RowColumn(Record):
    table: Str1
    column: Str1
    type: ColumnType


class Rows(Record):
    """A read's result: one list of cells per row, in ``columns``' order."""

    columns: list[RowColumn]
    rows: list[list[Cell]] = Field(max_length=MAX_ROWS)
    truncated: bool
    """More rows matched than the query's limit."""
    provenance: Provenance
    """``source_ref``: the base table; ``source_version``: the sha256 of its reflected
    columns."""

    @model_validator(mode="after")
    def _rows_fit_columns(self) -> Self:
        width = len(self.columns)
        if any(len(row) != width for row in self.rows):
            msg = f"every row has {width} cells"
            raise ValueError(msg)
        return self


def split_ref(ref: str) -> tuple[str, str]:
    """``<schema>.<table>`` as its two parts. A table's name may hold a dot.

    Note: a schema whose name holds a dot isn't supported.

    Raises:
        QueryRefused: ``invalid_query``, not a ref.
    """
    schema, _, name = ref.partition(".")
    if not schema or not name:
        raise QueryRefused("invalid_query", "a table ref is <schema>.<table>")
    return schema, name


def cell(value: object) -> Cell:
    """One value read, with no float: a decimal as exact decimal text, a date or time as
    ISO 8601, text cut at ``MAX_TEXT`` characters."""
    match value:
        case None | bool() | int():
            return value
        case Decimal():
            return format(value, "f")
        case float():
            return format(Decimal(repr(value)), "f")
        case datetime() | date() | time():
            return value.isoformat()
        case str():
            return value[:MAX_TEXT]
        case _:
            return str(value)[:MAX_TEXT]


_GIVEN: dict[ColumnType, type | tuple[type, ...]] = {
    ColumnType.INT: int,
    ColumnType.DECIMAL: (int, str),  # decimal text, never a float
    ColumnType.STR: str,
    ColumnType.DATE: str,
    ColumnType.DATETIME: str,
    ColumnType.BOOL: bool,
}
_PARSE: dict[ColumnType, Callable[[Any], object]] = {
    ColumnType.DECIMAL: lambda value: Decimal(str(value)),
    ColumnType.DATE: date.fromisoformat,
    ColumnType.DATETIME: datetime.fromisoformat,
}


def bind(value: Cell, kind: ColumnType) -> object:
    """A filter's value as its column's Python type, so every dialect binds it.

    Raises:
        ValueError: It isn't a value of that type.
    """
    if value is None:
        return None
    is_bool = isinstance(value, bool)
    if is_bool != (kind is ColumnType.BOOL) or not isinstance(
        value, _GIVEN.get(kind, ())
    ):
        raise ValueError(kind)
    parse = _PARSE.get(kind)
    try:
        return parse(value) if parse else value
    except ArithmeticError:  # decimal's InvalidOperation: not a number
        raise ValueError(kind) from None


def columns_version(columns: Iterable[tuple[str, str, bool]]) -> str:
    """The sha256 of a table's columns as ``(name, db_type, nullable)``: a read's
    ``source_version``."""
    return hashlib.sha256(json.dumps(list(columns)).encode()).hexdigest()


def table_version(table: Table) -> str:
    """The sha256 of a table's reflected columns: a read's ``source_version``."""
    return columns_version((c.name, c.db_type, c.nullable) for c in table.columns)


def check(node: Node) -> TableAttrs | None:
    """``node``'s attrs as ``TableAttrs`` for a ``table`` node; ``None`` for any other
    kind.

    Raises:
        PluginContractError: The attrs don't fit. The message names fields, never
            values: a sample row may hold anything.
    """
    if node.kind != TABLE:
        return None
    try:
        return TableAttrs.model_validate(node.attrs)
    except ValidationError as exc:
        msg = f"{node.kind}: attrs: {describe(exc)}"  # a ref is a table's name
        raise PluginContractError(msg) from None
