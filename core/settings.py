"""App settings (PRD 06 §1): pydantic-settings, so a bad value fails at boot. Auth has its
own model (core.api.auth.config) because it reads unprefixed names.
"""

import os
import re
from pathlib import Path
from typing import Annotated, Literal
from urllib.parse import urlsplit

from pydantic import (
    AfterValidator,
    BeforeValidator,
    Field,
    ValidationInfo,
    field_validator,
)
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict

from core.integrations.netguard import (
    Guard,
    Network,
    check_allowed,
    parse_networks,
)

PLUGIN_ID = re.compile(r"^[a-z][a-z0-9_]*$")
PLUGINS_FORM = 'IQ_PLUGINS_ENABLED must be plugin IDs like crm or ["crm","erp"]'


def as_origin(value: str) -> str:
    """An origin and nothing else: OAuth redirect URIs and redirects are built on it."""
    msg = "must be an http(s) origin, such as http://localhost:3000"
    try:
        parts = urlsplit(value.removesuffix("/"))
        _ = parts.port  # parsing it is the check: a bad port raises
    except ValueError:
        raise ValueError(msg) from None
    extras = (parts.path, parts.query, parts.fragment, parts.username, parts.password)
    if parts.scheme not in {"http", "https"} or not parts.hostname or any(extras):
        raise ValueError(msg)
    return f"{parts.scheme}://{parts.netloc}"


def _writable_dir(value: Path) -> Path:
    """An absolute directory this process can write."""
    if (
        not value.is_absolute()
        or not value.is_dir()
        or not os.access(value, os.W_OK | os.X_OK)
    ):
        raise ValueError("must be an absolute, existing, writable directory")
    return value


def _plugin_ids(value: object) -> tuple[str, ...]:
    """``crm``, ``crm, erp``, ``["crm"]`` or ``['crm']``; empty or
    ``[]`` is none. Unknown IDs fail later, when the registry loads.

    Raises:
        ValueError: Not that form: a bracket left open, an empty item, or an item that
            isn't a plugin ID.
    """
    if value == ():  # the default
        return ()
    if not isinstance(value, str):  # env only ever gives a string
        raise ValueError(PLUGINS_FORM)
    text = value.strip()
    if text.startswith("["):
        if not text.endswith("]"):
            raise ValueError(PLUGINS_FORM)
        text = text[1:-1].strip()
    if not text:
        return ()
    ids = tuple(item.strip().strip("\"'").strip() for item in text.split(","))
    if not all(PLUGIN_ID.match(plugin_id) for plugin_id in ids):
        raise ValueError(PLUGINS_FORM)
    return ids


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="IQ_", extra="ignore", frozen=True, env_ignore_empty=True
    )

    log_format: Literal["json", "console"] = "console"
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR"] = "INFO"
    plugins_enabled: Annotated[
        tuple[str, ...], NoDecode, BeforeValidator(_plugin_ids)
    ] = ()
    """Plugin IDs to enable (ADR 0003 §1): ``crm,erp`` or a list such as
    ``["crm","erp"]``. A plugin not listed has no routes, actions or tools."""
    # Required, but given a default that fails validation, so a missing value fails at
    # boot with the field's name while type checkers still accept ``Settings()``.
    database_url: str = Field(
        default="", validation_alias="DATABASE_URL", min_length=1, validate_default=True
    )
    """``postgresql+psycopg://…``, shared by the app and Alembic (ADR 0002 §1)."""
    redis_url: str = Field(
        default="",
        validation_alias="REDIS_URL",
        pattern=r"^rediss?://",
        validate_default=True,
    )
    """``redis://…``: the queue (ADR 0004 §4). Required by the api and the worker; there
    is no in-process fallback."""
    worker_concurrency: int = Field(default=4, ge=1)
    """``IQ_WORKER_CONCURRENCY``: how many queue jobs the worker runs at once."""
    index_concurrency: int = Field(default=2, ge=1)
    """``IQ_INDEX_CONCURRENCY``: how many indexers run at once across every worker
    (ADR 0005 §7), about 1.2 GB each at 1M lines."""
    db_echo: bool = False
    """Echo SQL, for one debugging session (PRD 13 §9). **It logs every bound value,
    connection tokens included:** never with real tokens stored. Boot refuses it
    anywhere but ``ENVIRONMENT=development`` (the app's lifespan checks)."""
    public_url: Annotated[str, AfterValidator(as_origin)] | None = None
    """Where browsers reach the app; OAuth callbacks are built from it (ADR 0002 §4).
    Required except on a developer's machine (``ENVIRONMENT=development``; the app's
    lifespan checks). There it may be unset: each request's own origin is used
    (``core.api.deps.PublicOrigin``)."""
    plan_embeddings: bool = True
    """``IQ_PLAN_EMBEDDINGS``: embed planning line items at sync and split-rank them
    with the text in ``what_it_reads`` (ADR 0006 §6). On: on the held-out set the
    split ranking gained 0.17 recall@20 and lost no right-model@1, so §6's keep rule
    passed. On, a worker with a planning plugin enabled checks the ``embed``
    alias's variables at boot (``llm.check_alias``), so one unset stops it there."""
    sandbox_url: Annotated[str, AfterValidator(as_origin)] | None = None
    """``IQ_SANDBOX_URL``: the sandbox that runs PROTOLAB's code (ADR 0012 §2); compose
    gives the worker ``http://sandbox:8080``, on a network only the two share. A set
    value that isn't an http(s) origin fails at boot; unset, ``core.sandbox.Sandbox``
    refuses to start, so the worker that runs PROTOLAB stops at boot."""
    environment: str = Field(default="development", validation_alias="ENVIRONMENT")
    """``ENVIRONMENT``, as auth reads it (``core.api.auth.config``). Declared before
    ``db_allowed_networks``, whose check reads it."""
    db_allowed_networks: Annotated[
        tuple[Network, ...], NoDecode, BeforeValidator(parse_networks)
    ] = ()
    """``IQ_DB_ALLOWED_NETWORKS``: CIDRs, comma-separated, where a database an admin
    connects may be although it isn't globally routable (ADR 0013 §4); empty by
    default. Boot fails when it is malformed, overlaps link-local or a metadata
    address, or lists loopback outside ``ENVIRONMENT=development``. INCEPTIQ's own
    services stay refused inside it."""

    # A field validator, not a model one: a model error would print every input,
    # DATABASE_URL's password included.
    @field_validator("db_allowed_networks")
    @classmethod
    def _allowed_networks(
        cls, networks: tuple[Network, ...], info: ValidationInfo
    ) -> tuple[Network, ...]:
        development = info.data.get("environment") == "development"
        check_allowed(networks, development=development)
        return networks

    index_bucket: str | None = Field(default=None, min_length=1)
    """``IQ_INDEX_BUCKET``: the Cloud Storage bucket that holds each repo's ``text.db``
    per commit (ADR 0018 §2); locally ``iq-index`` on the ``fake-gcs`` emulator.
    Required by a worker with a code plugin enabled, which checks it at boot."""
    index_bundled_store: bool = False
    """``IQ_INDEX_BUNDLED_STORE``: outside development, keep the code index in the store
    that runs beside the app (``STORAGE_EMULATOR_HOST``) instead of Cloud Storage. For a
    one-server install (``docker-compose.prod.yml``): the index is rebuilt by the next
    sync if it is lost, so it needs no backup."""
    index_cache_dir: Annotated[Path, AfterValidator(_writable_dir)] | None = None
    """``IQ_INDEX_CACHE_DIR``: the worker's cache of the code index (ADR 0018 §4).
    Required with a code plugin enabled; a set value that isn't a writable directory
    fails at boot."""
    index_runner: Literal["local", "job"] | None = None
    """``IQ_INDEX_RUNNER``: where a sync clones and indexes source (ADR 0018 P.4).
    ``local`` is in-process on the worker, in a scratch directory removed after each
    sync. Unset means ``local`` in development only; a worker with a code plugin
    refuses to boot unset elsewhere, and refuses ``job`` (phase 3) everywhere."""

    @property
    def guard(self) -> Guard:
        """The network guard for a database host an admin types (ADR 0013 §4): the
        allow-list, and INCEPTIQ's own services (the database, Redis and the sandbox),
        always refused by address and port."""
        own = (self.database_url, self.redis_url, self.sandbox_url)
        return Guard(self.db_allowed_networks, tuple(url for url in own if url))
