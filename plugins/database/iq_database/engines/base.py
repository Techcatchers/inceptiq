"""What each engine supplies (ADR 0013 §1, §3): how to open it read-only through
``inceptiq_sdk.sql``, its privilege check, its row estimates and its system schemas.
Everything here is the engine's own; reflection and reads are the facade's."""

from abc import ABC, abstractmethod
from collections.abc import Sequence
from dataclasses import dataclass, field

from pydantic import SecretStr

from inceptiq_sdk import ConnectRefused, DatabaseError
from inceptiq_sdk.sql import Database
from iq_database.config import DatabaseConfig

MAX_TABLES = 2_000
"""Tables listed at most. Note: a ceiling, not paging."""


@dataclass(frozen=True)
class Checked:
    """What the privilege check found: never an object's name."""

    user: str
    version: str
    """The product and version, for an admin: ``Postgres 17.2``."""
    refused: tuple[str, ...] = ()
    """Write privilege kinds found (``INSERT``): any one refuses the user."""
    warnings: list[str] = field(default_factory=list[str])
    """Codes the web words, such as ``create_on_schema``."""


AUTH_CODES: frozenset[str] = frozenset()


class EngineBase(ABC):
    """One engine, made per connection: it may hold what ``open`` made beside the
    database (a CA file), which ``close`` releases."""

    auth_codes: frozenset[str] = AUTH_CODES
    """The driver codes that mean the user or password was refused."""

    @abstractmethod
    async def open(
        self, config: DatabaseConfig, password: SecretStr | None, content: bytes | None
    ) -> Database:
        """A read-only database: every session read-only, with time limits."""

    @abstractmethod
    async def check(self, db: Database) -> Checked:
        """The user, the version, and any write privilege the user holds."""

    @abstractmethod
    async def estimates(
        self, db: Database, schema: str, names: Sequence[str] | None = None
    ) -> dict[str, int | None]:
        """Each table's row estimate in ``schema``, by name; ``None`` when unknown.
        ``names``: only those are needed (an engine may still return more)."""

    @abstractmethod
    def visible(self, schema: str, config: DatabaseConfig) -> bool:
        """Whether ``schema`` holds the business's tables, not the engine's."""

    async def schemas(self, db: Database, config: DatabaseConfig) -> list[str]:
        """The business schemas to list. Engines may avoid a global catalog listing."""
        return [schema for schema in await db.schemas() if self.visible(schema, config)]

    def tenant(self, config: DatabaseConfig) -> str:
        return f"{config.host}:{config.port}/{config.database}"

    def refusal(self, exc: DatabaseError) -> ConnectRefused:
        """A driver error at connect, as a fixed reason: never the driver's words."""
        if exc.auth or exc.code in self.auth_codes:
            return ConnectRefused("auth_refused")
        if exc.tls:
            return ConnectRefused("tls_failed")
        return ConnectRefused("unreachable")

    async def close(self) -> None:
        """Release anything ``open`` made beside the database (a CA file)."""
        return
