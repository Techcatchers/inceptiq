"""A table's attrs from what was read (ADR 0013 §6): the reflection, the estimate, 5
sample rows and the code lists, the same in live and recorded mode. Pure: no I/O."""

from collections.abc import Sequence

from inceptiq_sdk.tables import (
    MAX_SAMPLE,
    MAX_VALUE,
    MAX_VALUES,
    Cell,
    ColumnType,
    Table,
    TableAttrs,
)

MIN_ROWS = 50
"""A code list needs at least this many non-null values in the window."""


def readable(table: Table) -> list[str]:
    """The columns a read may select: never an ``other`` one."""
    return [c.name for c in table.columns if c.type is not ColumnType.OTHER]


def code_values(cells: Sequence[Cell]) -> list[str] | None:
    """A ``str`` column's code list from its first rows: at most 20 distinct values
    among at least 50 non-null ones, each at most 64 characters, sorted; else ``None``."""
    values = [cell for cell in cells if cell is not None]
    distinct = sorted({str(value) for value in values})
    if len(values) < MIN_ROWS or len(distinct) > MAX_VALUES:
        return None
    if any(len(value) > MAX_VALUE for value in distinct):
        return None
    return distinct


def attrs(
    table: Table,
    estimate: int | None,
    columns: Sequence[str],
    head: Sequence[Sequence[Cell]],
) -> TableAttrs:
    """The node's attrs: ``head`` is the first rows (by primary key) of ``columns``.
    Core drops a marked column's code list before storing."""
    at = {name: index for index, name in enumerate(columns)}
    built = []
    for column in table.columns:
        values = None
        if column.type is ColumnType.STR and column.name in at:
            values = code_values([row[at[column.name]] for row in head])
        built.append(column.model_copy(update={"values": values}))
    sample = [dict(zip(columns, row, strict=True)) for row in head[:MAX_SAMPLE]]
    return TableAttrs.model_validate(
        table.model_dump(by_alias=True)
        | {
            "columns": [c.model_dump() for c in built],
            "rows_estimate": estimate,
            "sample": sample,
        }
    )
