"""The connection's fields (ADR 0013 §2): every one comes from the stored connection, so
each is optional for the deployment's settings; ``required`` checks them per engine.
``address`` is core's alone: the IP its guard pinned the host to (§4)."""

import ipaddress
import ssl
from enum import StrEnum
from typing import Annotated

from pydantic import Field, SecretStr, StringConstraints, field_validator

from inceptiq_sdk import ConfigError, ConnectionConfig, Credentials

Name = Annotated[
    str,
    StringConstraints(min_length=1, max_length=128, pattern=r"^[^\x00-\x1f\x7f]+$"),
]
"""A database or user name: no control characters."""
Host = Annotated[
    str,
    StringConstraints(min_length=1, max_length=253, pattern=r"^[A-Za-z0-9._:\-]+$"),
]
"""A name or an address: no scheme, path, user or brackets."""


class Engine(StrEnum):
    POSTGRES = "postgres"
    MYSQL = "mysql"
    """MySQL and MariaDB (one protocol)."""
    SQLITE = "sqlite"
    BIGQUERY = "bigquery"


class Tls(StrEnum):
    VERIFY = "verify"
    """Encrypted, the certificate checked against the system CAs or ``ca_pem``."""
    REQUIRE = "require"
    """Encrypted, not verified."""
    OFF = "off"
    """Core allows it only inside an allow-listed network."""


class DatabaseConfig(ConnectionConfig):
    engine: Engine | None = None
    host: Host | None = None
    port: int | None = Field(default=None, ge=1, le=65535)
    database: Name | None = None
    user: Name | None = None
    tls: Tls = Tls.VERIFY
    ca_pem: Annotated[str, StringConstraints(max_length=20_000)] | None = None
    """A CA certificate (PEM), for ``verify``: config, not a secret."""
    address: str | None = None
    """Set by core on every open, never by a client."""
    project: Name | None = None
    """A BigQuery billing project, authenticated with application default credentials."""
    dataset: Name | None = None
    """The one BigQuery dataset this connection may expose."""
    location: Name | None = None
    """The BigQuery dataset location, such as ``US`` or ``asia-south1``."""

    @field_validator("address")
    @classmethod
    def _an_ip(cls, value: str | None) -> str | None:
        return None if value is None else str(ipaddress.ip_address(value))

    @field_validator("ca_pem")
    @classmethod
    def _a_pem(cls, value: str | None) -> str | None:
        """A certificate TLS can load, checked now: a bad one is the admin's field to
        fix, not a TLS failure at connect."""
        if not value:
            return None
        try:
            ssl.create_default_context().load_verify_locations(cadata=value)
        except ssl.SSLError, ValueError:
            msg = "a PEM certificate"
            raise ValueError(msg) from None
        return value


class DatabaseCredentials(Credentials):
    password: SecretStr | None = None
    """Only a stored connection supplies it (``connection_secrets``)."""


FIELDS = frozenset(set(DatabaseConfig.model_fields) - {"mode"})
SERVER = ("host", "port", "database", "user")
BIGQUERY = ("project", "dataset", "location")


def engine_of(config: DatabaseConfig) -> Engine:
    """The engine, checked with the fields it needs.

    Raises:
        ConfigError: The engine isn't set, or a server engine misses a field or core's
            pinned ``address``. Names the fields only.
    """
    if config.engine is None:
        raise ConfigError("engine: required", fields=("engine",))
    if config.engine is Engine.SQLITE:
        return config.engine
    if config.engine is Engine.BIGQUERY:
        missing = tuple(name for name in BIGQUERY if getattr(config, name) is None)
        if missing:
            raise ConfigError(f"{', '.join(missing)}: required", fields=missing)
        return config.engine
    missing = tuple(name for name in SERVER if getattr(config, name) is None)
    if missing:
        raise ConfigError(f"{', '.join(missing)}: required", fields=missing)
    if config.address is None:
        raise ConfigError("address: core pins it before any open", fields=("host",))
    return config.engine


def password(
    engine: Engine, credentials: DatabaseCredentials | None
) -> SecretStr | None:
    """The password; a server engine requires one (a file has none).

    Raises:
        ConfigError: A server engine without a password (``password``).
    """
    found = credentials.password if credentials else None
    if engine in {Engine.POSTGRES, Engine.MYSQL} and not (
        found and found.get_secret_value()
    ):
        raise ConfigError("password: required", fields=("password",))
    return found
