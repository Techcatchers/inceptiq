"""Create and load the deterministic synthetic ERP dataset in BigQuery.

Authentication is application default credentials. The named dataset is created when
missing; each named synthetic table is replaced atomically by its load job. No real
customer data is read.
"""

import argparse
from collections.abc import Sequence
from dataclasses import dataclass
from decimal import Decimal

from google.cloud import bigquery

from synthetic.erp_db import table_rows


@dataclass(frozen=True)
class TableSpec:
    source: str
    target: str
    fields: tuple[tuple[str, str], ...]

    @property
    def schema(self) -> list[bigquery.SchemaField]:
        return [bigquery.SchemaField(name, kind) for name, kind in self.fields]


TABLES = (
    TableSpec(
        "tabCustomer",
        "tabCustomer",
        (
            ("name", "STRING"),
            ("customer_name", "STRING"),
            ("customer_group", "STRING"),
            ("territory", "STRING"),
            ("email_id", "STRING"),
            ("mobile_no", "STRING"),
            ("creation", "DATETIME"),
        ),
    ),
    TableSpec(
        "tabSales Person",
        "tabSales_Person",
        (
            ("name", "STRING"),
            ("sales_person_name", "STRING"),
            ("employee", "STRING"),
            ("enabled", "BOOL"),
        ),
    ),
    TableSpec(
        "tabSales Invoice",
        "tabSales_Invoice",
        (
            ("name", "STRING"),
            ("customer", "STRING"),
            ("deal_id", "STRING"),
            ("posting_date", "DATE"),
            ("currency", "STRING"),
            ("net_total", "NUMERIC"),
            ("grand_total", "NUMERIC"),
            ("status", "STRING"),
            ("is_return", "BOOL"),
            ("return_against", "STRING"),
            ("docstatus", "INT64"),
        ),
    ),
    TableSpec(
        "tabSales Invoice Item",
        "tabSales_Invoice_Item",
        (
            ("name", "STRING"),
            ("parent", "STRING"),
            ("item_code", "STRING"),
            ("qty", "NUMERIC"),
            ("rate", "NUMERIC"),
            ("amount", "NUMERIC"),
        ),
    ),
    TableSpec(
        "tabSales Team",
        "tabSales_Team",
        (
            ("name", "STRING"),
            ("parent", "STRING"),
            ("sales_person", "STRING"),
            ("allocated_percentage", "NUMERIC"),
            ("allocated_amount", "NUMERIC"),
        ),
    ),
    TableSpec(
        "tabPayment Entry",
        "tabPayment_Entry",
        (
            ("name", "STRING"),
            ("party", "STRING"),
            ("payment_type", "STRING"),
            ("posting_date", "DATE"),
            ("paid_amount", "NUMERIC"),
            ("reference_no", "STRING"),
        ),
    ),
)


def _json(
    spec: TableSpec, rows: Sequence[tuple[object, ...]]
) -> list[dict[str, object]]:
    names = [name for name, _ in spec.fields]
    return [
        {
            name: str(value) if isinstance(value, Decimal) else value
            for name, value in zip(names, row, strict=True)
        }
        for row in rows
    ]


def load(project: str, dataset: str, location: str) -> None:
    """Create ``project.dataset`` and replace only the six synthetic tables."""
    client = bigquery.Client(project=project, location=location)
    dataset_ref = bigquery.Dataset(f"{project}.{dataset}")
    dataset_ref.location = location
    client.create_dataset(dataset_ref, exists_ok=True)
    source = table_rows()
    for spec in TABLES:
        config = bigquery.LoadJobConfig(
            schema=spec.schema,
            write_disposition=bigquery.WriteDisposition.WRITE_TRUNCATE,
        )
        table = f"{project}.{dataset}.{spec.target}"
        client.load_table_from_json(
            _json(spec, source[spec.source]), table, job_config=config
        ).result()


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Load synthetic ERP rows into BigQuery."
    )
    parser.add_argument("--project", required=True)
    parser.add_argument("--dataset", default="iq_synthetic_erp")
    parser.add_argument("--location", default="US")
    args = parser.parse_args()
    load(args.project, args.dataset, args.location)


if __name__ == "__main__":
    main()
