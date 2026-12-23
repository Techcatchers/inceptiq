"""The plugin manifest, ``inceptiq-plugin.toml`` (PRD 04 §2.1, ADR 0001 §3).

The model is the schema: ``Manifest.model_json_schema()`` is its published form.
"""

import tomllib
from enum import StrEnum
from importlib.resources import files
from typing import Annotated, Self

from pydantic import (
    AnyHttpUrl,
    Field,
    JsonValue,
    StringConstraints,
    ValidationError,
    field_validator,
    model_validator,
)

from inceptiq_sdk.errors import PluginContractError, describe
from inceptiq_sdk.records import Record, Str1

MANIFEST_FILE = "inceptiq-plugin.toml"

PluginId = Annotated[str, StringConstraints(pattern=r"^[a-z][a-z0-9_]*$")]
Capability = Annotated[
    str,
    StringConstraints(
        pattern=r"^(export_config|export_transactions|probe|webhooks|writeback\.[a-z][a-z0-9_]*)$"
    ),
]
"""A verb the plugin offers: one of the three, ``webhooks``, or ``writeback.<kind>``."""


class Category(StrEnum):
    CRM = "crm"
    ERP = "erp"
    PLANNING = "planning"
    DOCS = "docs"
    CODE = "code"
    TICKETS = "tickets"
    DATABASE = "database"
    BROWSER = "browser"


class Auth(StrEnum):
    OAUTH2 = "oauth2"
    API_KEY = "api_key"
    DB_CREDENTIALS = "db_credentials"
    CUA_TENANT = "cua_tenant"
    CUSTOM = "custom"


class Freshness(StrEnum):
    WEBHOOK = "webhook"
    SCHEDULED = "scheduled"
    PER_CR = "per_cr"


class DataClass(StrEnum):
    PII = "pii"
    FINANCIAL = "financial"


class Scopes(Record):
    """The source system's permission scopes the plugin asks for."""

    required: tuple[Str1, ...] = ()
    optional: tuple[Str1, ...] = ()


class Manifest(Record):
    """Everything the store and core need to know about a plugin before connecting."""

    id: PluginId
    """Equals the entry-point name, and prefixes the plugin's tool names."""
    name: Str1
    version: Str1
    """Equals the installed distribution's version."""
    publisher: Str1
    description: Str1
    icon: Str1
    homepage: AnyHttpUrl
    category: Category
    capabilities: frozenset[Capability] = Field(min_length=1)
    auth: Auth
    fallback_auth: Auth | None = None
    """A second route beside ``auth`` (ADR 0019 §1): only ``api_key`` beside ``oauth2``,
    a token an admin pastes in the credentials form when sign-in isn't available."""
    scopes: Scopes
    config_schema: dict[str, JsonValue]
    """JSON Schema of an object; it drives the Connect form."""
    freshness: Freshness
    data_classes: frozenset[DataClass] = frozenset()
    min_core_version: Str1
    """Parsed but not enforced until third-party plugins exist (ADR 0001 §3)."""

    @field_validator("config_schema")
    @classmethod
    def _schema_of_an_object(cls, value: dict[str, JsonValue]) -> dict[str, JsonValue]:
        if value.get("type") != "object":
            msg = 'must be a JSON Schema with "type": "object"'
            raise ValueError(msg)
        return value

    @model_validator(mode="after")
    def _fallback_beside_oauth(self) -> Self:
        if self.fallback_auth is not None and (
            self.fallback_auth is not Auth.API_KEY or self.auth is not Auth.OAUTH2
        ):
            msg = "fallback_auth: only api_key, and only beside auth = oauth2"
            raise ValueError(msg)
        return self

    @property
    def takes_credentials(self) -> bool:
        """Whether the plugin connects by the credentials form: a database's
        credentials, or a fallback token beside OAuth (ADR 0013 §2, ADR 0019 §1)."""
        return self.auth is Auth.DB_CREDENTIALS or self.fallback_auth is Auth.API_KEY


def load_manifest(package: str) -> Manifest:
    """Read and validate ``inceptiq-plugin.toml`` at the root of ``package``.

    Raises:
        PluginContractError: The file is missing, isn't TOML, or doesn't validate.
    """
    try:
        text = (files(package) / MANIFEST_FILE).read_text(encoding="utf-8")
        return Manifest.model_validate(tomllib.loads(text))
    except ValidationError as exc:
        msg = f"{package}: invalid {MANIFEST_FILE}: {describe(exc)}"
        raise PluginContractError(msg) from exc
    except (OSError, tomllib.TOMLDecodeError) as exc:
        msg = f"{package}: cannot read {MANIFEST_FILE}: {exc}"
        raise PluginContractError(msg) from exc
