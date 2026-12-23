"""INCEPTIQ's database plugin (ADR 0013): Postgres, MySQL, SQLite or BigQuery
database, through ``inceptiq_sdk.sql`` alone."""

from iq_database.plugin import DatabasePlugin

plugin = DatabasePlugin()

__all__ = ["DatabasePlugin", "plugin"]
