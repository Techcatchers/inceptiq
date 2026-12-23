"""Load eval result rows (JSONL) into BigQuery, creating the table if it's missing (PRD 08 §3).

The only module that imports ``google.cloud.bigquery``. The dataset comes from Terraform.

    uv run python -m evals.upload_results --dataset iq_evals --table results [FILE.jsonl ...]

With no files, it loads every ``evals/out/*.jsonl``. ``--project`` defaults to ``$GCP_PROJECT``.
"""

import argparse
import os
import sys
from decimal import Decimal
from pathlib import Path

from google.cloud import bigquery
from pydantic import BaseModel, ConfigDict

OUT_DIR = Path(__file__).parent / "out"


class ResultRow(BaseModel):
    """One case's score on one metric, with what produced it (PRD 08 §3)."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    run_id: str
    eval: str
    case_id: str
    metric: str
    value: float | None
    baseline_value: float | None = None
    model: str | None = None  # the agent's model alias
    prompt_hash: str | None = None
    dataset_version: str
    git_sha: str
    tokens: int | None = None
    cost_usd: Decimal | None = None  # exact, sub-cent: NUMERIC, never a float


SCHEMA = [
    bigquery.SchemaField("run_id", "STRING", mode="REQUIRED"),
    bigquery.SchemaField("eval", "STRING", mode="REQUIRED"),
    bigquery.SchemaField("case_id", "STRING", mode="REQUIRED"),
    bigquery.SchemaField("metric", "STRING", mode="REQUIRED"),
    bigquery.SchemaField("value", "FLOAT64"),
    bigquery.SchemaField("baseline_value", "FLOAT64"),
    bigquery.SchemaField("model", "STRING"),
    bigquery.SchemaField("prompt_hash", "STRING"),
    bigquery.SchemaField("dataset_version", "STRING", mode="REQUIRED"),
    bigquery.SchemaField("git_sha", "STRING", mode="REQUIRED"),
    bigquery.SchemaField("tokens", "INT64"),
    bigquery.SchemaField("cost_usd", "NUMERIC"),
]


def read_rows(path: Path) -> list[dict[str, object]]:
    """Every row of ``path``, validated, so one bad line stops the upload before it starts."""
    lines = path.read_text(encoding="utf-8").splitlines()
    rows = [
        ResultRow.model_validate_json(line).model_dump(mode="json")
        for line in lines
        if line
    ]
    if not rows:
        raise ValueError(f"{path} has no rows")
    return rows


def upload(
    client: bigquery.Client, table: str, path: Path, rows: list[dict[str, object]]
) -> None:
    """Append ``rows`` to ``table``. The job ID comes from the file (one run per file), so
    loading the same run twice is rejected by BigQuery instead of duplicating it."""
    config = bigquery.LoadJobConfig(
        schema=SCHEMA,
        create_disposition=bigquery.CreateDisposition.CREATE_IF_NEEDED,
        write_disposition=bigquery.WriteDisposition.WRITE_APPEND,
        time_partitioning=bigquery.TimePartitioning(),  # by load day: the scoreboard's trend axis
    )
    client.load_table_from_json(
        rows, table, job_id=f"iq_evals_{path.stem}", job_config=config
    ).result()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Load eval JSONL rows into BigQuery.")
    parser.add_argument("--dataset", required=True)
    parser.add_argument("--table", required=True)
    parser.add_argument("--project", default=os.environ.get("GCP_PROJECT"))
    parser.add_argument("files", nargs="*", type=Path)
    args = parser.parse_args(argv)
    if not args.project:
        parser.error("set --project or GCP_PROJECT")
    files: list[Path] = args.files or sorted(OUT_DIR.glob("*.jsonl"))
    if not files:
        parser.error(f"no result files in {OUT_DIR}")
    batches = {path: read_rows(path) for path in files}
    client = bigquery.Client(project=args.project)
    table = f"{args.project}.{args.dataset}.{args.table}"
    for path, rows in batches.items():
        upload(client, table, path, rows)
        sys.stdout.write(f"{path.name}: {len(rows)} rows loaded into {table}\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
