"""A connected database's mapping (ADR 0012 §3a; ADR 0013 seams 2 to 5), pure: the
frame's ``record_query`` checked against the tables it was sent, one ``RowQuery`` per
scenario built from it (shared by the check and the read, so they agree), and a read
row turned into a record by code.

The model maps fields to columns and writes each scenario's filters; code picks the
base table, the joins (many-to-one, along foreign keys between the mapped tables) and
the limit, and converts every value. Problems name fields, tables and columns, never a
value: they go back to the model, and a row's values never do.
"""

from collections.abc import Mapping
from decimal import Decimal

from pydantic import ValidationError

from core.agents.protolab.checks import field_problem
from core.agents.protolab.output_checks import MONEY_UNIT
from core.agents.protolab.schemas import READ_ID, Frame, Record, RecordField, Scalar
from core.agents.protolab.structure import Filter, RecordQuery
from core.integrations.table_read import check_query
from core.integrations.table_sync import StoredTable
from inceptiq_sdk.tables import Cell, Column, ColumnType, RowQuery, Rows
from inceptiq_sdk.tables import Filter as ReadFilter

ROWS_PER_SCENARIO = 5
"""Rows a scenario's read asks for: one that fits the record schema runs. Note: one
record a scenario, as the matrix is scenario by system; more when a scenario fans out
over its rows."""
MAX_COLUMNS = 50
MAX_JOINS = 3
"""A ``RowQuery``'s limits, checked first so the model hears which one."""
_FILLS: Mapping[str, frozenset[ColumnType]] = {
    "int": frozenset({ColumnType.INT}),
    "decimal": frozenset({ColumnType.DECIMAL, ColumnType.INT}),
    "str": frozenset({ColumnType.STR}),
    "enum": frozenset({ColumnType.STR}),
    "date": frozenset({ColumnType.DATE, ColumnType.DATETIME}),
    "bool": frozenset({ColumnType.BOOL, ColumnType.INT}),
}
"""Which column types fill which field type. A money field (``int`` in ``<ISO 4217>
cents``) takes a decimal column (times 100, exact), or an int column whose name or
comment says cents; ``other`` fills nothing."""


class UnmappableError(ValueError):
    """A scenario's query can't be built from the map: why, naming no value."""


def _money(spec: RecordField) -> bool:
    return bool(MONEY_UNIT.fullmatch(spec.unit or ""))


def _says_cents(column: Column) -> bool:
    return any(
        "cent" in (text or "").casefold() for text in (column.name, column.comment)
    )


def fills(spec: RecordField, column: Column) -> bool:
    """Whether ``column`` can fill ``spec``."""
    if spec.type == "int" and _money(spec):
        kind = column.type
        return kind is ColumnType.DECIMAL or (
            kind is ColumnType.INT and _says_cents(column)
        )
    return column.type in _FILLS[spec.type]


def _unfit(spec: RecordField, column: Column) -> str:
    if spec.type == "int" and _money(spec) and column.type is ColumnType.INT:
        return (
            "an int column fills a cents field only when its name or comment says cents"
        )
    return f"a {column.type} column can't fill a {spec.type}"


def _column(tables: Mapping[str, StoredTable], table: str, name: str) -> Column | None:
    found = tables.get(table)
    return next((c for c in found.columns if c.name == name), None) if found else None


def _joins(
    needed: list[str], tables: Mapping[str, StoredTable]
) -> tuple[str, list[dict[str, object]]]:
    """The first of ``needed`` (in map order) from which every other is reached by
    many-to-one joins along foreign keys, and those joins. Note: only through
    mapped tables, never via a table no field reads."""
    for base in needed:
        joined, joins = [base], list[dict[str, object]]()
        for ref in joined:  # grows as tables join
            for c in tables[ref].columns:
                to = c.references
                if to is None or to.table not in needed or to.table in joined:
                    continue
                if tables[to.table].primary_key == [to.column]:
                    joins.append({"column": {"table": ref, "column": c.name}, "to": to})
                    joined.append(to.table)
        if set(needed) <= set(joined):
            return base, joins
    msg = "the mapped tables don't join along foreign keys, many to one"
    raise UnmappableError(msg)


def row_query(
    query: RecordQuery,
    filters: list[Filter],
    tables: Mapping[str, StoredTable],
    limit: int = ROWS_PER_SCENARIO,
) -> RowQuery:
    """One scenario's read: the mapped columns (map order), the joins code finds, the
    scenario's filters and ``limit``.

    Raises:
        UnmappableError: a table wasn't sent, too many columns or tables, the tables
            don't join, or a filter's value isn't one a read can bind.
    """
    refs = [*query.table_map.values(), *(f.column for f in filters)]
    needed = list(dict.fromkeys(r.table for r in refs))
    if missing := [t for t in needed if t not in tables]:
        raise UnmappableError(f"{', '.join(missing)}: not sent")
    columns = list(dict.fromkeys((r.table, r.column) for r in query.table_map.values()))
    if len(columns) > MAX_COLUMNS:
        raise UnmappableError(f"map at most {MAX_COLUMNS} columns")
    if len(needed) > MAX_JOINS + 1:
        msg = f"read at most {MAX_JOINS + 1} tables: one and {MAX_JOINS} joined to it"
        raise UnmappableError(msg)
    base, joins = _joins(needed, tables)
    try:
        where = [ReadFilter.model_validate(f.model_dump()) for f in filters]
    except ValidationError:
        msg = "a filter's value must be a whole number, text or true/false (a decimal as text)"
        raise UnmappableError(msg) from None
    return RowQuery.model_validate(
        {
            "table": base,
            "columns": [{"table": t, "column": c} for t, c in columns],
            "joins": joins,
            "where": where,
            "limit": limit,
        }
    )


def map_problems(frame: Frame, tables: Mapping[str, StoredTable]) -> list[str]:
    """What's wrong with ``frame``'s ``record_query`` against the sent ``tables`` (by
    ref): every mapped field a field of the schema and not proposed, every column sent
    and of a type that fills its field, every other field mapped, and each scenario's
    query built and passing ``table_read.check_query``. Empty: it maps."""
    query = frame.record_query
    if query is None:
        return []
    specs = {f.name: f for f in frame.record_schema.fields}
    problems: list[str] = []
    for name, ref in query.table_map.items():
        spec, where = specs.get(name), f"table_map {name}"
        column = _column(tables, ref.table, ref.column)
        if spec is None:
            problems.append(f"{where}: no such record field")
        elif spec.proposed:
            problems.append(f"{where}: a proposed field has no column yet")
        elif column is None:
            problems.append(f"{where}: {ref.table}.{ref.column} wasn't sent")
        elif not fills(spec, column):
            problems.append(f"{where}: {_unfit(spec, column)}")
    problems += [
        f"field {n} has no column in table_map"
        for n, s in specs.items()
        if not s.proposed and n not in query.table_map
    ]
    if problems:
        return problems
    for s in frame.scenarios:
        try:
            built = row_query(query, query.filters.get(s.id, []), tables)
        except UnmappableError as error:
            problems.append(f"scenario {s.id}: {error}")
            continue
        problems += [f"scenario {s.id}: {p}" for p in check_query(built, tables)]
    return list(dict.fromkeys(problems))


def value(spec: RecordField, kind: ColumnType, cell: Cell) -> Scalar:
    """A read cell as ``spec``'s value, converted exactly by code: a decimal field's
    value is exact text, as generated records give it; a decimal fills a money field
    times 100 only when whole; a ``0``/``1`` integer fills a bool; a datetime fills a
    date with its date part.

    Raises:
        ValueError: it doesn't convert exactly.
        ArithmeticError: decimal text that isn't a number.
    """
    if cell is None:
        return None
    if spec.type == "int" and kind is ColumnType.DECIMAL:
        cents = Decimal(str(cell)) * 100
        if not _money(spec) or cents != cents.to_integral_value():
            raise ValueError(spec.name)
        return int(cents)
    if spec.type == "decimal":
        return format(Decimal(str(cell)), "f")
    if spec.type == "bool" and kind is ColumnType.INT:
        if cell not in (0, 1) or isinstance(cell, bool):
            raise ValueError(spec.name)
        return cell == 1
    if spec.type == "date" and kind is ColumnType.DATETIME:
        return str(cell)[:10]
    return cell


def to_record(
    frame: Frame,
    scenario: str,
    rows: Rows,
    base: Record,
    tables: Mapping[str, StoredTable],
    skip: int = 0,
) -> Record | None:
    """A row that converts and fits the record schema (check 2's rule), over ``base``
    (the fallback's proposed fields): the ``skip``-th of those that fit, wrapping, so
    scenarios with no filter run on different rows. None when none fits, or when a
    column came back of another type than the one checked (the schema moved)."""
    query = frame.record_query
    assert query is not None  # noqa: S101 - only a mapped frame reads
    specs = {f.name: f for f in frame.record_schema.fields}
    at = {(c.table, c.column): (i, c.type) for i, c in enumerate(rows.columns)}
    for ref in query.table_map.values():
        checked = _column(tables, ref.table, ref.column)
        got = at.get((ref.table, ref.column))
        if checked is None or got is None or got[1] is not checked.type:
            return None
    fitting: list[Record] = []
    for row in rows.rows:
        record: Record = {**base, "id": f"{READ_ID}{scenario}"}
        try:
            for name, ref in query.table_map.items():
                index, kind = at[ref.table, ref.column]
                record[name] = value(specs[name], kind, row[index])
        except ValueError, ArithmeticError:
            continue
        if all(field_problem("", specs[n], record[n]) is None for n in query.table_map):
            fitting.append(record)
    return fitting[skip % len(fitting)] if fitting else None
