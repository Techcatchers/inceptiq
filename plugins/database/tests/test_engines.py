"""The engines' pure parts, offline (ADR 0013 §3, §4): config checks, the MySQL grants
parser and TLS context, Postgres's TLS arguments, the refusal codes and the code
lists."""

import os
import ssl
import time
from pathlib import Path

import certifi
import pytest
from iq_database.config import DatabaseConfig, engine_of
from iq_database.engines.base import Checked
from iq_database.engines.bigquery import MAXIMUM_BYTES_BILLED, BigQuery
from iq_database.engines.mysql import privileges, product, ssl_context
from iq_database.engines.postgres import Postgres
from iq_database.engines.sqlite import Sqlite
from iq_database.types import code_values
from pydantic import SecretStr, ValidationError

from inceptiq_sdk import ConfigError, DatabaseError

SERVER = {
    "engine": "postgres",
    "host": "db.example",
    "port": 5432,
    "database": "erp",
    "user": "iq_reader",
    "address": "93.184.215.14",
}


def config(**fields: object) -> DatabaseConfig:
    return DatabaseConfig.model_validate(SERVER | fields)


def test_a_server_engine_needs_its_fields_and_cores_address() -> None:
    assert engine_of(config()) == "postgres"
    with pytest.raises(ConfigError) as caught:
        engine_of(config(host=None, user=None))
    assert caught.value.fields == ("host", "user")
    with pytest.raises(ConfigError) as caught:
        engine_of(config(address=None))
    assert caught.value.fields == ("host",)
    with pytest.raises(ConfigError) as caught:
        engine_of(DatabaseConfig())
    assert caught.value.fields == ("engine",)
    assert engine_of(DatabaseConfig.model_validate({"engine": "sqlite"})) == "sqlite"
    bigquery = DatabaseConfig.model_validate(
        {
            "engine": "bigquery",
            "project": "billing-project",
            "dataset": "erp_demo",
            "location": "US",
        }
    )
    assert engine_of(bigquery) == "bigquery"
    with pytest.raises(ConfigError) as caught:
        engine_of(DatabaseConfig.model_validate({"engine": "bigquery"}))
    assert caught.value.fields == ("project", "dataset", "location")


@pytest.mark.parametrize(
    "bad",
    [
        {"host": "mysql://db.example/erp"},
        {"port": 70000},
        {"address": "not an ip"},
        {"ca_pem": "just text"},
        {"tls": "prefer"},
        {"ca_pem": "-----BEGIN CERTIFICATE-----\nAAAA\n-----END CERTIFICATE-----\n"},
        {"user": "iq_reader\n"},  # no control characters
        {"database": "erp\x00"},
    ],
)
def test_bad_fields_never_validate(bad: dict[str, object]) -> None:
    with pytest.raises(ValidationError):
        config(**bad)


@pytest.mark.parametrize(
    ("grants", "writes", "roles"),
    [
        (["GRANT USAGE ON *.* TO `iq_reader`@`%`"], [], []),
        (["GRANT SELECT, SHOW VIEW ON `erp`.* TO `iq_reader`@`%`"], [], []),
        (
            ["GRANT SELECT, INSERT (`a`), UPDATE ON `erp`.* TO `w`@`%`"],
            ["INSERT", "UPDATE"],
            [],
        ),
        (
            ["GRANT ALL PRIVILEGES ON *.* TO `root`@`%` WITH GRANT OPTION"],
            ["ALL", "GRANT OPTION"],
            [],
        ),
        (["GRANT FILE ON *.* TO `x`@`%`"], ["FILE"], []),
        (  # a multi-column list never splits into privileges
            ["GRANT SELECT (`a`, `b`), UPDATE (`c`, `d`) ON `erp`.`t` TO `w`@`%`"],
            ["UPDATE"],
            [],
        ),
        (["GRANT ROLE_ADMIN ON *.* TO `x`@`%`"], ["ROLE_ADMIN"], []),
        (
            ["GRANT TRIGGER, CREATE ROUTINE, EXECUTE ON `erp`.* TO `x`@`%`"],
            ["CREATE ROUTINE", "EXECUTE", "TRIGGER"],
            [],
        ),
        (["GRANT SELECT, SHOW DATABASES ON *.* TO `x`@`%`"], [], []),
        (
            ["GRANT `writers`@`%`,`r2`@`%` TO `iq_reader`@`%`"],
            [],
            ["`writers`@`%`", "`r2`@`%`"],
        ),
        (  # a space in a role's name: found, so its own grants are read too
            ["GRANT `erp writers`@`%` TO `iq_reader`@`%`"],
            [],
            ["`erp writers`@`%`"],
        ),
        (  # a comma: two halves no one can read, which refuses the user
            ["GRANT `erp,writers`@`%` TO `iq_reader`@`%`"],
            [],
            ["`erp", "writers`@`%`"],
        ),
    ],
)
def test_the_grants_parser_finds_writes_and_roles(
    grants: list[str], writes: list[str], roles: list[str]
) -> None:
    assert privileges(grants) == (writes, roles)


def test_a_hostile_server_cant_stall_the_grants_parser() -> None:
    line = "GRANT " + "!," * 20_000
    started = time.perf_counter()
    assert privileges([line]) == ([], [])
    assert time.perf_counter() - started < 1


def test_the_product_names_mariadb() -> None:
    assert product("11.4.2-MariaDB-ubu2404") == "MariaDB 11.4.2"
    assert product("8.4.3") == "MySQL 8.4.3"


def test_the_mysql_context_checks_the_typed_name() -> None:
    assert ssl_context(config(tls="off")) is None
    loose = ssl_context(config(tls="require"))
    assert loose is not None
    assert loose.verify_mode is ssl.CERT_NONE
    strict = ssl_context(config())
    assert strict is not None
    assert (strict.verify_mode, strict.check_hostname) == (ssl.CERT_REQUIRED, True)
    assert getattr(strict, "hostname", None) == "db.example"


def test_postgres_verifies_the_name_and_cleans_up_its_ca() -> None:
    engine = Postgres()
    assert engine._tls(config(tls="off")) == {"sslmode": "disable"}
    assert engine._tls(config()) == {"sslmode": "verify-full", "sslrootcert": "system"}
    bundle = Path(certifi.where()).read_text(encoding="utf-8")
    pem = bundle[bundle.index("-----BEGIN CERTIFICATE-----") :]
    pem = pem[: pem.index("-----END CERTIFICATE-----") + 25] + "\n"
    args = engine._tls(config(ca_pem=pem))
    path = Path(str(args["sslrootcert"]))
    assert path.read_text(encoding="utf-8") == pem
    import asyncio  # noqa: PLC0415 - only this test closes

    asyncio.run(engine.close())
    assert not path.exists()


@pytest.mark.parametrize(
    ("error", "reason"),
    [
        (DatabaseError("28P01"), "auth_refused"),
        (DatabaseError(None, tls=True), "tls_failed"),
        (DatabaseError(None), "unreachable"),
        (DatabaseError("08006"), "unreachable"),
    ],
)
def test_driver_errors_become_fixed_reasons(error: DatabaseError, reason: str) -> None:
    assert Postgres().refusal(error).reason == reason


def test_sqlite_has_one_schema_and_no_user() -> None:
    engine = Sqlite()
    assert engine.visible("main", DatabaseConfig())
    assert not engine.visible("temp", DatabaseConfig())
    assert engine.tenant(DatabaseConfig()) == "an uploaded file"
    assert Checked(user="file", version="SQLite 3").refused == ()


@pytest.mark.parametrize(
    ("cells", "values"),
    [
        (["a", "b"] * 25, ["a", "b"]),
        (["a", "b"] * 24, None),  # under 50 non-null
        ([*["a"] * 50, None, None], ["a"]),
        ([f"v{n}" for n in range(21)] * 3, None),  # over 20 distinct
        (["x" * 65] * 50, None),  # a value too long to be a code
    ],
)
def test_a_code_list_needs_enough_rows_and_few_short_values(
    cells: list[str | None], values: list[str] | None
) -> None:
    assert code_values(cells) == values


def test_postgres_never_reads_a_client_file(monkeypatch: pytest.MonkeyPatch) -> None:
    seen: dict[str, object] = {}

    def opened(url: str, **kwargs: object) -> object:
        seen.update(kwargs)
        return object()

    monkeypatch.setattr("iq_database.engines.postgres.sql.open", opened)
    import asyncio  # noqa: PLC0415 - one open, offline

    asyncio.run(Postgres().open(config(tls="off"), SecretStr("pw"), None))
    args = seen["connect_args"]
    assert isinstance(args, dict)
    assert (args["passfile"], args["sslcert"], args["sslkey"]) == (os.devnull,) * 3


def test_a_server_needs_a_password_and_a_file_none() -> None:
    from iq_database.config import DatabaseCredentials, Engine, password  # noqa: PLC0415

    with pytest.raises(ConfigError) as caught:
        password(Engine.POSTGRES, DatabaseCredentials())
    assert caught.value.fields == ("password",)
    with pytest.raises(ConfigError):
        password(Engine.MYSQL, DatabaseCredentials(password=SecretStr("")))
    assert password(Engine.SQLITE, None) is None
    assert password(Engine.BIGQUERY, None) is None


def test_bigquery_uses_adc_one_dataset_location_and_a_cost_cap(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    seen: dict[str, object] = {}

    def opened(url: str, **kwargs: object) -> object:
        seen.update(url=url, **kwargs)
        return object()

    monkeypatch.setattr("iq_database.engines.bigquery.sql.open", opened)
    config = DatabaseConfig.model_validate(
        {
            "engine": "bigquery",
            "project": "billing-project",
            "dataset": "erp_demo",
            "location": "asia-south1",
        }
    )
    import asyncio  # noqa: PLC0415 - one open, offline

    asyncio.run(BigQuery().open(config, None, None))
    url = str(seen["url"])
    assert url.startswith("bigquery://billing-project/erp_demo?")
    assert "location=asia-south1" in url
    assert f"maximum_bytes_billed={MAXIMUM_BYTES_BILLED}" in url
    assert "credentials" not in url
    assert seen["connect_args"] == {"prefer_bqstorage_client": False}
    assert BigQuery().visible("erp_demo", config)
    assert BigQuery().visible("billing-project.erp_demo", config)
    assert BigQuery().tenant(config) == "billing-project/erp_demo (asia-south1)"
