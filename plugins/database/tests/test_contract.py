"""The SDK contract, once per engine, on the recorded catalogs (ADR 0013 §12)."""

from collections.abc import Mapping
from typing import ClassVar

from iq_database import plugin
from pydantic import JsonValue

from inceptiq_sdk.testkit import PluginContract


def _read(table: str) -> Mapping[str, JsonValue]:
    return {
        "table": table,
        "columns": [
            {"table": table, "column": "name"},
            {"table": table, "column": "grand total"},
        ],
        "limit": 50,
    }


class TestPostgres(PluginContract):
    plugin = plugin
    config: ClassVar[Mapping[str, JsonValue]] = {"engine": "postgres"}
    scope: ClassVar[Mapping[str, JsonValue]] = {"resources": ["sales.invoice"]}
    read_query: ClassVar[Mapping[str, JsonValue]] = _read("sales.invoice")


class TestMySql(PluginContract):
    plugin = plugin
    config: ClassVar[Mapping[str, JsonValue]] = {"engine": "mysql"}
    scope: ClassVar[Mapping[str, JsonValue]] = {"resources": ["iq_dbtest.invoice"]}
    read_query: ClassVar[Mapping[str, JsonValue]] = _read("iq_dbtest.invoice")


class TestSqlite(PluginContract):
    plugin = plugin
    config: ClassVar[Mapping[str, JsonValue]] = {"engine": "sqlite"}
    scope: ClassVar[Mapping[str, JsonValue]] = {"resources": ["main.invoice"]}
    read_query: ClassVar[Mapping[str, JsonValue]] = _read("main.invoice")


class TestBigQuery(PluginContract):
    plugin = plugin
    config: ClassVar[Mapping[str, JsonValue]] = {
        "engine": "bigquery",
        "project": "synthetic-project",
        "dataset": "erp_demo",
        "location": "US",
    }
    scope: ClassVar[Mapping[str, JsonValue]] = {"resources": ["erp_demo.invoice"]}
    read_query: ClassVar[Mapping[str, JsonValue]] = _read("erp_demo.invoice")
