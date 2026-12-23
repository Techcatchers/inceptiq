"""MySQL and MariaDB through PyMySQL (ADR 0013 §3, §4): it connects to the pinned
address, so TLS checks the typed name through an ``SSLContext`` that hands it to the
handshake; ``local_infile`` off, so a hostile server can't ask for a local file; every
session read-only with a statement limit (MariaDB's has another name)."""

import re
import ssl
from collections.abc import Sequence
from typing import Any
from urllib.parse import quote

from pydantic import SecretStr

from inceptiq_sdk import DatabaseError, sql
from inceptiq_sdk.sql import Database
from iq_database.config import DatabaseConfig, Tls
from iq_database.engines.base import Checked, EngineBase

READ_ONLY = "SET SESSION TRANSACTION READ ONLY"
LIMIT_MYSQL = "SET SESSION MAX_EXECUTION_TIME = 5000"
LIMIT_MARIADB = "SET SESSION max_statement_time = 5"
READS = frozenset({"USAGE", "SELECT", "SHOW VIEW", "SHOW DATABASES"})
"""The only privileges a user may hold: any other (``INSERT``, ``ROLE_ADMIN``,
``TRIGGER``, ``CREATE ROUTINE``, a dynamic one…) refuses it. An allow-list, so a
privilege MySQL adds later is refused until it's known to read only."""
_GRANT = re.compile(r"^GRANT (?P<privs>.+?) ON .+? TO ", re.IGNORECASE)
_ROLE = re.compile(r"^GRANT (?P<roles>.+) TO ", re.IGNORECASE)
"""What is granted without an ``ON``: a role, by any name, so one we can't read
(``_ROLE_NAME``) refuses the user and is never skipped."""
_ROLE_NAME = re.compile(r"^`[^`]+`(@`[^`]*`)?$")
"""A role as the server prints it, quoted: the only text read back into a statement."""
ESTIMATES = """
SELECT TABLE_NAME, TABLE_ROWS, TABLE_TYPE FROM information_schema.TABLES
WHERE TABLE_SCHEMA = :schema
"""


class _NamedContext(ssl.SSLContext):
    """Verifies the name the admin typed: PyMySQL connects to the pinned IP and would
    otherwise check the certificate against it."""

    hostname: str = ""

    def wrap_socket(self, sock: Any, *args: Any, **kwargs: Any) -> Any:
        kwargs["server_hostname"] = self.hostname
        return super().wrap_socket(sock, *args, **kwargs)


def ssl_context(config: DatabaseConfig) -> ssl.SSLContext | None:
    """``None`` for ``off``; ``require`` encrypts without checking."""
    if config.tls is Tls.OFF:
        return None
    context = _NamedContext(ssl.PROTOCOL_TLS_CLIENT)
    context.hostname = config.host or ""
    if config.tls is Tls.REQUIRE:
        context.check_hostname = False
        context.verify_mode = ssl.CERT_NONE
    elif config.ca_pem:
        context.load_verify_locations(cadata=config.ca_pem)
    else:
        context.load_default_certs()
    return context


def privileges(grants: list[str]) -> tuple[list[str], list[str]]:
    """The privileges beyond reading in ``SHOW GRANTS`` lines, and the roles they
    grant.

    ``GRANT SELECT, INSERT (a, b) ON db.* TO …`` gives ``INSERT``; ``… WITH GRANT
    OPTION`` gives ``GRANT OPTION``; ``GRANT `r`@`%` TO …`` gives the role.
    """
    found: set[str] = set()
    roles: list[str] = []
    for line in grants:
        if match := _GRANT.match(line):
            listed = re.sub(r"\([^)]*\)", "", match["privs"])  # column lists first
            for raw in listed.split(","):
                name = " ".join(raw.split()).upper()
                name = "ALL" if name.startswith("ALL") else name
                if name and name not in READS:
                    found.add(name)
            if "WITH GRANT OPTION" in line.upper():
                found.add("GRANT OPTION")
        elif match := _ROLE.match(line):
            roles += [r.strip() for r in match["roles"].split(",")]
    return sorted(found), roles


def product(version: str) -> str:
    """``11.4.2-MariaDB-1`` → ``MariaDB 11.4.2``; ``8.4.0`` → ``MySQL 8.4.0``."""
    number = version.split("-", maxsplit=1)[0]
    return f"MariaDB {number}" if "mariadb" in version.lower() else f"MySQL {number}"


class MySql(EngineBase):
    auth_codes = frozenset({"28000", "1045", "1044", "1698"})

    async def open(
        self, config: DatabaseConfig, password: SecretStr | None, content: bytes | None
    ) -> Database:
        del content
        host = config.address or ""
        host = f"[{host}]" if ":" in host else host
        user, name = quote(config.user or "", safe=""), quote(config.database or "")
        url = f"mysql+pymysql://{user}@{host}:{config.port}/{name}?charset=utf8mb4"
        args: dict[str, object] = {
            "connect_timeout": 5,
            "read_timeout": 10,
            "write_timeout": 10,
            "local_infile": False,
        }
        if (context := ssl_context(config)) is not None:
            args["ssl"] = context
        probe = sql.open(url, password=password, connect_args=args)
        try:
            version = str(await probe.scalar("SELECT VERSION()"))
        finally:
            await probe.aclose()
        limit = LIMIT_MARIADB if "mariadb" in version.lower() else LIMIT_MYSQL
        setup = (READ_ONLY, limit)
        return sql.open(url, password=password, connect_args=args, setup=setup)

    async def _role_grants(self, db: Database, roles: list[str]) -> list[str]:
        """The grants of the user's roles. One we can't read refuses the user: a
        role we can't see might write."""
        lines: list[str] = []
        unreadable = "GRANT ALL ON *.* TO unknown"
        for role in roles:
            if not _ROLE_NAME.match(role):
                lines.append(unreadable)
                continue
            try:
                shown = await db.rows(f"SHOW GRANTS FOR {role}")
            except DatabaseError:
                lines.append(unreadable)
                continue
            lines += [str(row[0]) for row in shown]
        return lines

    async def check(self, db: Database) -> Checked:
        grants = [str(row[0]) for row in await db.rows("SHOW GRANTS")]
        writes, roles = privileges(grants)
        if roles:
            writes = sorted(
                set(writes) | set(privileges(await self._role_grants(db, roles))[0])
            )
        user = str(await db.scalar("SELECT CURRENT_USER()")).rsplit("@", 1)[0]
        version = product(str(await db.scalar("SELECT VERSION()")))
        return Checked(user=user, version=version, refused=tuple(writes))

    async def estimates(
        self, db: Database, schema: str, names: Sequence[str] | None = None
    ) -> dict[str, int | None]:
        del names  # the catalog's estimates come in one read
        found: dict[str, int | None] = {}
        for name, rows, kind in await db.rows(ESTIMATES, {"schema": schema}):
            view = str(kind).upper() == "VIEW"
            found[str(name)] = None if view or rows is None else int(str(rows))
        return found

    def visible(self, schema: str, config: DatabaseConfig) -> bool:
        return schema == config.database
