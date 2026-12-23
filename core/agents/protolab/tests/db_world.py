"""A connected database for PROTOLAB's tests (synthetic): two tables as ``table_list``
sends them, the world's frame mapped onto them, and rows as a read returns them.

    TABLES                       ``s.invoice`` (a decimal total and credit, a status code
                                 list, a foreign key) and ``s.customer`` (a segment)
    mapped(**query) -> Frame     world.frame() with a record_query on ``s.invoice``
    rows(*cells) -> Rows         a read of the mapped columns
"""

from datetime import UTC, datetime
from typing import Any

from core.agents.protolab.schemas import Frame
from core.agents.protolab.tests.world import frame_dict
from core.integrations.table_sync import StoredTable
from inceptiq_sdk import Provenance
from inceptiq_sdk.tables import ColumnType, Rows

INV, CUS = "s.invoice", "s.customer"


def _column(name: str, kind: str, **extra: Any) -> dict[str, Any]:
    return {"name": name, "type": kind, "db_type": "T", "nullable": True} | extra


def _table(ref: str, columns: list[dict[str, Any]], **extra: Any) -> StoredTable:
    schema, _, name = ref.partition(".")
    raw = {
        "schema": schema,
        "name": name,
        "view": False,
        "rows_estimate": 30,
        "primary_key": ["name"],
        "columns": columns,
        "sample": [],
        "marked": [],
        "suggested": [],
    }
    return StoredTable.model_validate(raw | extra)


CUSTOMER = _table(
    CUS,
    [
        _column("name", "str"),
        _column("segment", "str", values=["Enterprise", "Commercial"]),
    ],
)
INVOICE = _table(
    INV,
    [
        _column("name", "str"),
        _column("customer", "str", references={"table": CUS, "column": "name"}),
        _column("net_total", "decimal"),
        _column("credits", "decimal"),
        _column("status", "str", values=["paid", "unpaid"]),
        _column("posted", "datetime"),
        _column("is_return", "int"),
        _column("blob", "other"),
    ],
    comment="Invoices",
)
TABLES = {INV: INVOICE, CUS: CUSTOMER}


def ref(column: str, table: str = INV) -> dict[str, str]:
    return {"table": table, "column": column}


def query_dict(**changes: Any) -> dict[str, Any]:
    base: dict[str, Any] = {
        "table_map": {
            "amount_cents": ref("net_total"),
            "credits_cents": ref("credits"),
        },
        "filters": {
            "S2": [{"column": ref("credits"), "op": "gt", "value": "0"}],
            "S3": [{"column": ref("status"), "op": "eq", "value": "paid"}],
        },
    }
    return base | changes


def mapped(**changes: Any) -> Frame:
    return Frame.model_validate(frame_dict(record_query=query_dict(**changes)))


def rows(
    *cells: list[Any], columns: tuple[str, ...] = ("net_total", "credits")
) -> Rows:
    return Rows.model_validate(
        {
            "columns": [
                {"table": INV, "column": c, "type": ColumnType.DECIMAL} for c in columns
            ],
            "rows": list(cells),
            "truncated": False,
            "provenance": Provenance(
                source_system="db",
                source_ref=INV,
                source_version="v",
                observed_at=datetime(2026, 11, 16, tzinfo=UTC),
            ),
        }
    )
