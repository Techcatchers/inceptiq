"""The engines (ADR 0013 §1): each made per connection."""

from iq_database.config import Engine
from iq_database.engines.base import Checked, EngineBase
from iq_database.engines.bigquery import BigQuery
from iq_database.engines.mysql import MySql
from iq_database.engines.postgres import Postgres
from iq_database.engines.sqlite import Sqlite

KINDS: dict[Engine, type[EngineBase]] = {
    Engine.POSTGRES: Postgres,
    Engine.MYSQL: MySql,
    Engine.SQLITE: Sqlite,
    Engine.BIGQUERY: BigQuery,
}

__all__ = ["KINDS", "Checked", "EngineBase"]
