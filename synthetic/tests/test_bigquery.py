"""The BigQuery loader's pure mapping, without a cloud call."""

from decimal import Decimal

from synthetic.bigquery import TABLES, _json
from synthetic.erp_db import table_rows


def test_bigquery_specs_cover_the_synthetic_erp_and_keep_the_hero_rows() -> None:
    rows = table_rows()
    assert {spec.source for spec in TABLES} == set(rows)
    invoices = next(spec for spec in TABLES if spec.source == "tabSales Invoice")
    mapped = _json(invoices, rows[invoices.source])
    hero = [row for row in mapped if row["deal_id"] == "DL-4471"]
    assert [row["name"] for row in hero] == ["SINV-4471", "SINV-4471-RET"]
    assert [row["grand_total"] for row in hero] == ["300000", "-75000"]
    assert all(
        not isinstance(value, Decimal) for row in mapped for value in row.values()
    )
