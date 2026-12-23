"""The connect flow, refresh and a project's scope (ADR 0002 §4 and §6, ADR 0003 §2 to
§4). With the agent tools, this is the only caller of plugins.

**One gate.** ``require_project`` stands before every route and every tool binding that
touches a project's connection, and connections are only loaded through their project.

**State before any code.** A callback is judged on its ``state`` before the plugin
exchanges anything: without it, an attacker's code would bind the attacker's account
to the victim's project. The nonce and the project live in a short-lived httpOnly
cookie, and ``state`` is
``HMAC-SHA256(key=server_key, msg="<stage>:<nonce>:<user>:<plugin_id>:<project_id>:<origin>")``.
The key is made of secrets only this deployment holds, so someone who plants a cookie,
and so knows its nonce, still can't compute a valid ``state``; one made for another
project doesn't match this cookie's. ``origin`` is where the browser reached the app:
a callback arriving on another origin than its connect started from fails, so the
exchange's ``redirect_uri`` is always the one authorize was given.

**Each stage earns at most one more redirect:** ``authorize`` may hop once to
``install`` when nothing is installed; an ``install`` return without our ``state``, or
without a code, may re-authorize once (``verify``); ``verify`` earns nothing. A plugin
whose connect starts at install starts at the ``install`` stage.

**No transaction across the network.** Refresh ends the caller's read transaction
before it calls the plugin, and writes in a fresh one. The token refresh is the one
exception (``tokens.py``).
"""

import hashlib
import hmac
import secrets
import time
import uuid
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from enum import StrEnum

from pydantic import JsonValue

from core.db import Session, new_session
from core.db.repos import connections as repo
from core.db.repos import profile
from core.db.rows import (
    ConnectionRow,
    HealthCheck,
    IntegrationScope,
    NewConnection,
    Project,
)
from core.integrations import netguard, tokens
from core.integrations.connect_flow import Stored
from core.integrations.netguard import AddressRefused
from core.integrations.registry import Registry
from core.logging import get_logger
from inceptiq_sdk import (
    Auth,
    AuthError,
    ConfigError,
    Connection,
    ConnectRefused,
    ConnectResult,
    DatabaseError,
    PluginContractError,
    PluginError,
    RateLimited,
    Resource,
    UploadSource,
    UpstreamError,
)

type Sessions = Callable[[], Session]

COOKIE = "iq_connect"
COOKIE_TTL_S = 600
COOKIE_PATH = "/api/integrations"

log = get_logger("core.integrations.service")


class Stage(StrEnum):
    """Which redirect the cookie's nonce was minted for."""

    AUTHORIZE = "authorize"
    INSTALL = "install"
    VERIFY = "verify"


class Verdict(StrEnum):
    """What a callback may do. Only ``EXCHANGE`` lets the plugin see the code."""

    EXCHANGE = "exchange"
    REVERIFY = "reverify"
    UPDATED = "updated"
    STATE = "state"
    DENIED = "denied"
    PENDING = "pending"
    UNVERIFIED = "unverified"


@dataclass(frozen=True)
class Cookie:
    stage: Stage
    project_id: uuid.UUID
    nonce: str


class ProjectAccessError(Exception):
    """The caller can't reach this project: it doesn't exist in their org."""


async def require_project(
    session: Session, org_id: uuid.UUID, project_id: uuid.UUID
) -> Project:
    """The one gate in front of a project's connections (ADR 0003 §2).

    Note: every signed-in user of the org has access, as there is no per-project
    membership yet (ADR 0002 §2). Membership, when it lands, is checked here only.

    Raises:
        ProjectAccessError: No such project in the org.
    """
    project = await profile.get_project(session, org_id, project_id)
    if project is None:
        msg = "no such project"
        raise ProjectAccessError(msg)
    return project


def new_nonce() -> str:
    return secrets.token_urlsafe(32)


def server_key(token_secret: str, plugin_digest: bytes) -> bytes:
    """The state's HMAC key, from the auth token secret and the plugin's credentials.
    Either alone may be guessable (vendor auth has no token secret of its own)."""
    return hashlib.sha256(token_secret.encode() + b"\0" + plugin_digest).digest()


def state_for(  # noqa: PLR0913 - every part the state binds, by name
    nonce: str,
    *,
    stage: Stage,
    key: bytes,
    user: str,
    plugin_id: str,
    project_id: uuid.UUID,
    origin: str,
) -> str:
    message = f"{stage}:{nonce}:{user}:{plugin_id}:{project_id}:{origin}".encode()
    return hmac.new(key, message, hashlib.sha256).hexdigest()


def cookie_value(stage: Stage, project_id: uuid.UUID, nonce: str) -> str:
    return f"{stage}.{project_id}.{nonce}"


def parse_cookie(value: str | None) -> Cookie | None:
    stage, _, rest = (value or "").partition(".")
    project, _, nonce = rest.partition(".")
    if stage not in Stage or not nonce:
        return None
    try:
        return Cookie(Stage(stage), uuid.UUID(project), nonce)
    except ValueError:
        return None


def judge(
    params: Mapping[str, str],
    cookie: Cookie | None,
    *,
    key: bytes,
    user: str,
    plugin_id: str,
    origin: str,
) -> Verdict:
    """Decide what a callback may do, before anything is exchanged.

    A return from the install page (``setup_action`` ``install``, or ``update`` when
    the app was already there) with the ``install`` cookie still there earns one
    re-authorization, which comes back with our ``state`` and a code, when ``state``
    is missing or wrong, or when it carries no code (a Setup URL return). An access
    change made on the system with no connect of ours (``setup_action=update``)
    exchanges nothing, and the page refreshes.
    """
    setup_action = params.get("setup_action")
    if error := params.get("error"):
        return Verdict.DENIED if error == "access_denied" else Verdict.UNVERIFIED
    if setup_action == "request":
        return Verdict.PENDING
    installed = (
        cookie is not None
        and cookie.stage is Stage.INSTALL
        and setup_action in {"install", "update"}
    )
    given = params.get("state", "")
    if cookie and given:
        expected = state_for(
            cookie.nonce,
            stage=cookie.stage,
            key=key,
            user=user,
            plugin_id=plugin_id,
            project_id=cookie.project_id,
            origin=origin,
        )
        if hmac.compare_digest(expected.encode(), given.encode()):
            no_code = installed and not params.get("code")
            return Verdict.REVERIFY if no_code else Verdict.EXCHANGE
    if installed:
        return Verdict.REVERIFY
    return Verdict.UPDATED if setup_action == "update" else Verdict.STATE


async def store(
    session: Session,
    registry: Registry,
    project: Project,
    result: ConnectResult,
    *,
    plugin_id: str,
    created_by: str,
) -> ConnectionRow:
    """Store a connect or a reconnect, tokens and all, and commit. The scope stays."""
    granted = result.tokens
    if granted is None:  # ConnectFlow.finish_connect refuses it first
        msg = f"{plugin_id}: an OAuth connect stores tokens"
        raise PluginContractError(msg)
    manifest = {m.id: m for m in registry.manifests()}[plugin_id]
    new = NewConnection(
        plugin_version=manifest.version,
        **result.model_dump(
            include={
                "external_id",
                "account",
                "config",
                "scopes",
                "manage_url",
                "tenant",
            }
        ),
        access_token=granted.access_token,
        refresh_token=granted.refresh_token,
        expires_at=tokens.later(granted.expires_in),
        refresh_expires_at=tokens.later(granted.refresh_expires_in),
    )
    row = await repo.upsert_connection(
        session,
        project_id=project.id,
        plugin_id=plugin_id,
        new=new,
        created_by=created_by,
    )
    await session.commit()
    await registry.drop(plugin_id, str(row.id))
    log.info("plugin.connected", plugin_id=plugin_id, outcome="ok")
    return row


_FAILURES: tuple[tuple[type[PluginError], str], ...] = (
    (AddressRefused, "the database's address is refused: check its host"),
    (ConnectRefused, "the database refused the connection"),
    (AuthError, "the system refused our credentials"),
    (RateLimited, "rate limited: try again in a few minutes"),
    (UpstreamError, "the system answered with an error"),
    (ConfigError, "the connection's config is invalid"),
)


def refusal(exc: Exception) -> tuple[str, tuple[str, ...]]:
    """A credentials connection's failure as a code and any privileges: never the
    system's words (ADR 0013 §9)."""
    if isinstance(exc, ConnectRefused):
        return exc.reason, exc.privileges
    if isinstance(exc, AddressRefused):
        return "address_refused", ()
    if isinstance(exc, AuthError) or (isinstance(exc, DatabaseError) and exc.auth):
        return "auth_refused", ()
    if isinstance(exc, DatabaseError) and exc.tls:
        return "tls_failed", ()
    return "unreachable", ()


def failure(exc: PluginError) -> str:
    """A fixed description by kind: a plugin's message may quote the system's data."""
    for kind, detail in _FAILURES:
        if isinstance(exc, kind):
            return detail
    return f"the check failed ({type(exc).__name__})"


async def _check(connection: Connection) -> HealthCheck:
    now = datetime.now(UTC)
    health = await connection.health()
    if not health.ok:
        return HealthCheck(health="failed", detail=health.detail, checked_at=now)
    resources: list[Resource] | None = None
    if type(connection).resources is not Connection.resources:
        resources = await connection.resources()
    return HealthCheck(
        health="ok", detail=health.detail, checked_at=now, resources=resources
    )


def auth(registry: Registry, plugin_id: str) -> Auth | None:
    """The plugin's manifest auth; ``None`` when it isn't installed."""
    return next((m.auth for m in registry.manifests() if m.id == plugin_id), None)


def address_refused(plugin_id: str, exc: AddressRefused) -> None:
    """Log a refusal by its code alone: never the host or the address (ADR 0013 §4)."""
    log.warning(
        "plugin.address_refused",
        plugin_id=plugin_id,
        outcome="denied",
        attrs={"code": exc.code.value},
    )


async def pin(
    registry: Registry, plugin_id: str, config: Mapping[str, JsonValue]
) -> dict[str, JsonValue]:
    """``config`` with ``address`` set to the address its ``host`` resolves to, once
    the guard passes it (ADR 0013 §4); unchanged without a host (a file). ``tls``
    ``off`` passes only inside an allow-listed network.

    Raises:
        AddressRefused: The guard refused the host, or ``tls`` ``off`` outside the
            allow-list; logged as ``plugin.address_refused``.
        ConfigError: No guard (boot never gave one), or no usable ``port``.
    """
    host = config.get("host")
    if not host:
        return dict(config)
    if registry.guard is None:
        msg = "no network guard: boot must give the registry one"
        raise ConfigError(msg)
    port = config.get("port")
    if not isinstance(host, str):
        raise ConfigError("host: a name or an address", fields=("host",))
    if not str(port).isdigit() or not 0 < int(str(port)) < 65536:
        raise ConfigError("port: a number from 1 to 65535", fields=("port",))
    try:
        address = await registry.guard.pin(host, int(str(port)))
        if config.get("tls") == "off" and not registry.guard.allow_listed(address):
            raise AddressRefused(netguard.Refusal.TLS_OFF)
    except AddressRefused as exc:
        address_refused(plugin_id, exc)
        raise
    return {**config, "address": address}


def _file(connection_id: uuid.UUID, sessions: Sessions) -> UploadSource:
    async def read() -> bytes:
        async with sessions() as session:
            content = await repo.read_db_file(session, connection_id)
        if content is None:
            msg = "the connection's file is gone"
            raise ConfigError(msg)
        return content

    return read


async def _credentialed(
    registry: Registry, row: ConnectionRow, sessions: Sessions
) -> Connection:
    """A credentials connection: its secrets and file read, its host pinned."""
    async with sessions() as session:
        secrets = await repo.read_secrets(session, row.id)
        sha = await repo.db_file_sha(session, row.id)
    stored = Stored(secrets, sha, _file(row.id, sessions) if sha else None)
    return await registry.connection(
        row.plugin_id,
        key=str(row.id),
        config=await pin(registry, row.plugin_id, row.config),
        stored=stored,
    )


async def open_connection(
    registry: Registry, row: ConnectionRow, *, sessions: Sessions | None = None
) -> Connection:
    """A stored connection, with core's token source for its row, or, for a
    credentials row, its secrets, its file and its pinned address (ADR 0013 §2).
    Decided per row (ADR 0019 §1): a ``db_credentials`` plugin's row, or a row with
    ``details`` (a credentials connect always writes them, an OAuth one never) of a
    plugin that takes credentials, opens with its stored secrets. Load ``row`` through ``require_project`` first.

    Args:
        sessions: Opens the short sessions a credentials connection reads its
            secrets in; the app's engine by default.

    Raises:
        AddressRefused: A credentials connection's host is refused.
    """
    found = next((m for m in registry.manifests() if m.id == row.plugin_id), None)
    if (
        found is not None
        and found.takes_credentials
        and (row.details is not None or found.auth is Auth.DB_CREDENTIALS)
    ):
        return await _credentialed(registry, row, sessions or new_session)
    return await registry.connection(
        row.plugin_id,
        key=str(row.id),
        config=row.config,
        tokens=tokens.source(registry, row.id),
    )


async def refresh(
    session: Session, registry: Registry, row: ConnectionRow
) -> ConnectionRow:
    """Check health, re-read the resources if healthy, store both and commit. A
    failure is stored as ``failed`` with its reason, and blocks sync.

    Raises:
        ReconnectNeeded: The authorization is dead; ``needs_reconnect`` is stored.
    """
    await session.commit()  # end the caller's reads before the network calls
    started = time.perf_counter()
    try:
        check = await _check(await open_connection(registry, row))
        error: dict[str, str] | None = None
    except PluginError as exc:
        code, privileges = refusal(exc)
        check = HealthCheck(
            health="failed",
            detail=failure(exc),
            checked_at=datetime.now(UTC),
            code=code,
            privileges=list(privileges),
        )
        error = {"kind": type(exc).__name__}
    stored = await repo.record_health(session, row.project_id, row.id, check)
    await session.commit()
    log.info(
        "plugin.health",
        plugin_id=row.plugin_id,
        outcome="ok" if check.health == "ok" else "error",
        duration_ms=round((time.perf_counter() - started) * 1000),
        **({"error": error} if error else {}),
    )
    return stored or row


def category(registry: Registry, plugin_id: str) -> str | None:
    """The plugin's manifest category; ``None`` when it isn't installed."""
    return next((m.category for m in registry.manifests() if m.id == plugin_id), None)


def in_scope(row: ConnectionRow) -> list[str]:
    """The refs the project's scope holds: every granted one when ``all``."""
    if row.scope.all:
        return [r.ref for r in row.resources or ()]
    return list(row.scope.resources)


def missing(scope: IntegrationScope, granted: Sequence[Resource] | None) -> list[str]:
    """Refs in the scope the connection can no longer read. Never narrowed silently:
    the project shows them until an admin restores access or removes them."""
    if scope.all:
        return []
    refs = {resource.ref for resource in granted or ()}
    return [ref for ref in scope.resources if ref not in refs]
