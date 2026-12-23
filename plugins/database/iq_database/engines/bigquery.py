"""BigQuery through Google's SQLAlchemy dialect and application default credentials.

The SDK facade still builds every query from ``RowQuery``. The URL fixes one dataset,
one job location and a billed-byte ceiling; the plugin never accepts a key file or
emits DDL/DML. BigQuery has no read-only session, so IAM remains the outer boundary.
"""

from collections.abc import Sequence
from urllib.parse import quote

from pydantic import SecretStr

from inceptiq_sdk import sql
from inceptiq_sdk.sql import Database
from iq_database.config import DatabaseConfig
from iq_database.engines.base import Checked, EngineBase

MAXIMUM_BYTES_BILLED = 100_000_000
"""100 MB per generated query, including schema samples and simulation reads."""


class BigQuery(EngineBase):
    async def open(
        self, config: DatabaseConfig, password: SecretStr | None, content: bytes | None
    ) -> Database:
        del password, content
        project = quote(config.project or "", safe="-._~")
        dataset = quote(config.dataset or "", safe="-._~")
        location = quote(config.location or "", safe="-._~")
        query = (
            f"location={location}&arraysize=201&list_tables_page_size=2000"
            f"&maximum_bytes_billed={MAXIMUM_BYTES_BILLED}&use_query_cache=true"
        )
        return sql.open(
            f"bigquery://{project}/{dataset}?{query}",
            connect_args={"prefer_bqstorage_client": False},
        )

    async def check(self, db: Database) -> Checked:
        user = str(await db.scalar("SELECT SESSION_USER()"))
        return Checked(
            user=user,
            version="BigQuery GoogleSQL",
            warnings=["iam_read_only_required"],
        )

    async def estimates(
        self, db: Database, schema: str, names: Sequence[str] | None = None
    ) -> dict[str, int | None]:
        del db, schema
        return dict.fromkeys(names or ())

    def visible(self, schema: str, config: DatabaseConfig) -> bool:
        dataset = config.dataset or ""
        return schema in {dataset, f"{config.project}.{dataset}"}

    async def schemas(self, db: Database, config: DatabaseConfig) -> list[str]:
        del db
        return [config.dataset or ""]

    def tenant(self, config: DatabaseConfig) -> str:
        return f"{config.project}/{config.dataset} ({config.location})"
