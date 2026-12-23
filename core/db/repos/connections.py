"""Connections (ADR 0003 §2, §3 and §6): one per (project, plugin), with its tokens,
or with a credentials connection's secrets and uploaded file (ADR 0013 §2, §5). The
per-resource sync state lives in ``sync_state`` and is re-exported here.

Writes flush; the caller commits. A connection is only ever loaded through its project
(``project_id``), so one project's row can't be reached through another's; the token
functions take the ID the caller has already loaded that way. Deleting a connection
deletes our row and its tokens, never anything in the system.
"""

import json
import uuid
from datetime import UTC, datetime

from pydantic import SecretStr
from sqlalchemy import case, delete, func, literal, null, select, text, update
from sqlalchemy.dialects.postgresql import JSONB, insert
from sqlalchemy.exc import DBAPIError, OperationalError
from sqlalchemy.ext.asyncio import AsyncSession

from core.db.models import ConnectionTable, DbFileTable, ProjectTable
from core.db.repos.sync_state import (
    drop_sync,
    pending_syncs,
    project_sync_state,
    set_sync,
)
from core.db.rows import (
    ConnectionRow,
    HealthCheck,
    IntegrationScope,
    LockTimeoutError,
    NewConnection,
    NewDbFile,
    NewTokens,
    StorageError,
    StoredTokens,
)

LOCK_TIMEOUT = "15s"
"""How long a refresh waits for another's row lock: longer than the holder's one
10-second request, so only a stuck holder makes it give up."""
_LOCK_NOT_AVAILABLE = "55P03"
_TOKEN_COLUMNS = (
    ConnectionTable.plugin_id,
    ConnectionTable.health,
    ConnectionTable.access_token,
    ConnectionTable.refresh_token,
    ConnectionTable.expires_at,
    ConnectionTable.refresh_expires_at,
)


async def list_connections(
    session: AsyncSession, project_id: uuid.UUID
) -> list[ConnectionRow]:
    rows = await session.scalars(
        select(ConnectionTable)
        .where(ConnectionTable.project_id == project_id)
        .order_by(ConnectionTable.plugin_id)
    )
    return [ConnectionRow.model_validate(row) for row in rows]


async def _row(
    session: AsyncSession, project_id: uuid.UUID, connection_id: uuid.UUID
) -> ConnectionTable | None:
    return await session.scalar(
        select(ConnectionTable).where(
            ConnectionTable.project_id == project_id,
            ConnectionTable.id == connection_id,
        )
    )


async def get_connection(
    session: AsyncSession, project_id: uuid.UUID, connection_id: uuid.UUID
) -> ConnectionRow | None:
    row = await _row(session, project_id, connection_id)
    return ConnectionRow.model_validate(row) if row else None


async def connection_by_id(
    session: AsyncSession, connection_id: uuid.UUID
) -> ConnectionRow | None:
    """A connection by its ID alone: for the worker, which has no project in hand."""
    row = await session.get(ConnectionTable, connection_id)
    return ConnectionRow.model_validate(row) if row else None


async def lock_connection(
    session: AsyncSession, project_id: uuid.UUID, connection_id: uuid.UUID
) -> ConnectionRow | None:
    """The row, locked ``FOR UPDATE`` until the caller's transaction ends: a scope
    change or a disconnect waits for it, and it for them."""
    row = await session.scalar(
        select(ConnectionTable)
        .where(
            ConnectionTable.project_id == project_id,
            ConnectionTable.id == connection_id,
        )
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    return ConnectionRow.model_validate(row) if row else None


async def all_connections(session: AsyncSession) -> list[ConnectionRow]:
    """Every project's connections: for the orphan sweep of the index cache only."""
    rows = await session.scalars(select(ConnectionTable))
    return [ConnectionRow.model_validate(row) for row in rows]


async def find_connection(
    session: AsyncSession, project_id: uuid.UUID, plugin_id: str
) -> ConnectionRow | None:
    """The project's connection to one plugin, if it has one."""
    row = await session.scalar(
        select(ConnectionTable).where(
            ConnectionTable.project_id == project_id,
            ConnectionTable.plugin_id == plugin_id,
        )
    )
    return ConnectionRow.model_validate(row) if row else None


def _plain(secret: SecretStr | None) -> str | None:
    return secret.get_secret_value() if secret is not None else None


def _sealed(secrets: dict[str, SecretStr] | None) -> str | None:
    """The secrets as the column holds them: a JSON object, plaintext like the tokens.
    Note: sealing at rest is parked with the production layer (ADR 0003)."""
    if secrets is None:
        return None
    return json.dumps(
        {name: value.get_secret_value() for name, value in secrets.items()}
    )


async def upsert_connection(
    session: AsyncSession,
    *,
    project_id: uuid.UUID,
    plugin_id: str,
    new: NewConnection,
    created_by: str,
) -> ConnectionRow:
    """Store a connect, or a reconnect: the grant, its tokens and its user replace the
    stored ones, health is ``ok`` and any reconnect request is cleared; the scope,
    ``enabled``, the sync status, the last resources and ``created_at`` stay.

    Raises:
        StorageError: The database refused it (the project is gone, say). It names
            the constraint only, never the row.
    """
    values = new.model_dump(exclude={"secrets", "details"}) | {
        "details": new.details.model_dump(mode="json") if new.details else null(),
        "access_token": _plain(new.access_token),
        "refresh_token": _plain(new.refresh_token),
        "secrets": _sealed(new.secrets),
        "created_by": created_by,
        "health": "ok",
        "health_detail": "",
        "checked_at": datetime.now(UTC),
        "reconnect_requested_by": None,
        "reconnect_requested_at": None,
    }
    statement = (
        insert(ConnectionTable)
        .values(
            id=uuid.uuid7(),
            org_id=select(ProjectTable.org_id)
            .where(ProjectTable.id == project_id)
            .scalar_subquery(),
            project_id=project_id,
            plugin_id=plugin_id,
            **values,
        )
        .on_conflict_do_update(
            index_elements=[ConnectionTable.project_id, ConnectionTable.plugin_id],
            set_=values,
        )
        .returning(ConnectionTable)
    )
    try:
        row = await session.scalar(
            statement, execution_options={"populate_existing": True}
        )
    except DBAPIError as exc:
        refused = _refused(exc, "storing the connection")
    else:
        return ConnectionRow.model_validate(row)
    raise refused  # outside the except: the original isn't even its __context__


async def record_health(
    session: AsyncSession,
    project_id: uuid.UUID,
    connection_id: uuid.UUID,
    check: HealthCheck,
) -> ConnectionRow | None:
    """Store a check. Resources are replaced only when the check read them. A
    ``needs_reconnect`` row is never overwritten: only a reconnect clears it."""
    values: dict[str, object] = {
        "health": check.health,
        "health_detail": check.detail,
        "checked_at": check.checked_at,
    }
    if check.resources is not None:
        values["resources"] = [resource.model_dump() for resource in check.resources]
        values["resources_at"] = check.checked_at
    reason = {"health_code": check.code, "privileges": check.privileges}
    details = ConnectionTable.details
    # Only a credentials row's details (an object) take the reason; an OAuth row's
    # stay null.
    values["details"] = case(
        (
            func.jsonb_typeof(details) == "object",
            details.op("||")(literal(reason, JSONB)),
        ),
        else_=details,
    )
    await session.execute(
        update(ConnectionTable)
        .where(
            ConnectionTable.project_id == project_id,
            ConnectionTable.id == connection_id,
            ConnectionTable.health.is_distinct_from("needs_reconnect"),
        )
        .values(**values)
        .execution_options(synchronize_session=False)
    )
    session.expire_all()
    return await get_connection(session, project_id, connection_id)


async def request_reconnect(
    session: AsyncSession, project_id: uuid.UUID, connection_id: uuid.UUID, by: str
) -> bool:
    """Record who asked an admin to reconnect, now; only while ``needs_reconnect``.
    Asking again overwrites who and when. False when the row isn't waiting."""
    result = await session.execute(
        update(ConnectionTable)
        .where(
            ConnectionTable.project_id == project_id,
            ConnectionTable.id == connection_id,
            ConnectionTable.health == "needs_reconnect",
        )
        .values(reconnect_requested_by=by, reconnect_requested_at=datetime.now(UTC))
        .returning(ConnectionTable.id)
    )
    return result.first() is not None


async def put_scope(
    session: AsyncSession,
    project_id: uuid.UUID,
    connection_id: uuid.UUID,
    *,
    scope: IntegrationScope,
    enabled: bool,
) -> ConnectionRow | None:
    """Set the project's scope and switch the connection on or off. ``sync`` is the
    sync job's, so it is never written here."""
    row = await _row(session, project_id, connection_id)
    if row is None:
        return None
    row.scope, row.enabled = scope.model_dump(mode="json"), enabled
    await session.flush()
    return ConnectionRow.model_validate(row)


async def delete_connection(
    session: AsyncSession, project_id: uuid.UUID, connection_id: uuid.UUID
) -> bool:
    result = await session.execute(
        delete(ConnectionTable)
        .where(
            ConnectionTable.project_id == project_id,
            ConnectionTable.id == connection_id,
        )
        .returning(ConnectionTable.id)
    )
    return result.first() is not None


def _refused(exc: DBAPIError, what: str) -> StorageError:
    """A clean error for a refused write: the constraint or column only. psycopg's
    message, and its ``DETAIL: Failing row contains (…)``, quote the row's tokens."""
    diag = getattr(exc.orig, "diag", None)
    name = getattr(diag, "constraint_name", None) or getattr(diag, "column_name", None)
    code = getattr(exc.orig, "sqlstate", None) or "unknown"
    return StorageError(f"{what} was refused: {name or 'a constraint'} ({code})")


def _tokens(connection_id: uuid.UUID):  # the Select[...] type is long; inferred
    return select(*_TOKEN_COLUMNS).where(ConnectionTable.id == connection_id)


async def read_tokens(
    session: AsyncSession, connection_id: uuid.UUID
) -> StoredTokens | None:
    """The tokens, without a lock: the fast path of every use."""
    found = (await session.execute(_tokens(connection_id))).mappings().one_or_none()
    return StoredTokens.model_validate(found) if found else None


async def lock_tokens(
    session: AsyncSession, connection_id: uuid.UUID
) -> StoredTokens | None:
    """The tokens under ``SELECT … FOR UPDATE``: whoever waits for the lock reads what
    the holder stored (ADR 0003 §3). It waits ``LOCK_TIMEOUT`` at most.

    Raises:
        LockTimeoutError: The lock wasn't granted in time. The transaction is aborted.
    """
    await session.execute(text(f"SET LOCAL lock_timeout = '{LOCK_TIMEOUT}'"))
    try:
        result = await session.execute(_tokens(connection_id).with_for_update())
    except OperationalError as exc:
        if getattr(exc.orig, "sqlstate", None) != _LOCK_NOT_AVAILABLE:
            raise
        msg = f"the connection's row lock wasn't granted in {LOCK_TIMEOUT}"
        raise LockTimeoutError(msg) from None
    found = result.mappings().one_or_none()
    return StoredTokens.model_validate(found) if found else None


async def store_tokens(
    session: AsyncSession, connection_id: uuid.UUID, tokens: NewTokens
) -> None:
    """Replace the access token; the refresh token and its expiry only when given."""
    values: dict[str, object] = {
        "access_token": tokens.access_token.get_secret_value(),
        "expires_at": tokens.expires_at,
    }
    if tokens.refresh_token is not None:
        values["refresh_token"] = tokens.refresh_token.get_secret_value()
        values["refresh_expires_at"] = tokens.refresh_expires_at
    try:
        await session.execute(
            update(ConnectionTable)
            .where(ConnectionTable.id == connection_id)
            .values(**values)
        )
    except DBAPIError as exc:
        refused = _refused(exc, "storing the tokens")
    else:
        return
    raise refused  # outside the except: the original isn't even its __context__


async def mark_needs_reconnect(
    session: AsyncSession, connection_id: uuid.UUID, detail: str
) -> None:
    """The stored authorization is dead: only a reconnect clears this."""
    await session.execute(
        update(ConnectionTable)
        .where(ConnectionTable.id == connection_id)
        .values(
            health="needs_reconnect", health_detail=detail, checked_at=datetime.now(UTC)
        )
    )


async def read_secrets(
    session: AsyncSession, connection_id: uuid.UUID
) -> dict[str, SecretStr]:
    """A credentials connection's secrets, for ``service.open_connection`` and the
    credentials flow's edit alone (ADR 0013 §2); empty when it has none."""
    stored = await session.scalar(
        select(ConnectionTable.secrets).where(ConnectionTable.id == connection_id)
    )
    if not stored:
        return {}
    raw: dict[str, str] = json.loads(stored)
    return {name: SecretStr(value) for name, value in raw.items()}


async def put_db_file(
    session: AsyncSession, connection_id: uuid.UUID, file: NewDbFile, *, by: str
) -> None:
    """Store, or replace, the connection's uploaded file."""
    values = file.model_dump() | {"uploaded_by": by, "uploaded_at": datetime.now(UTC)}
    await session.execute(
        insert(DbFileTable)
        .values(
            connection_id=connection_id,
            org_id=select(ConnectionTable.org_id)
            .where(ConnectionTable.id == connection_id)
            .scalar_subquery(),
            **values,
        )
        .on_conflict_do_update(index_elements=[DbFileTable.connection_id], set_=values)
    )


async def drop_db_file(session: AsyncSession, connection_id: uuid.UUID) -> None:
    """Delete the connection's uploaded file, if it has one."""
    await session.execute(
        delete(DbFileTable).where(DbFileTable.connection_id == connection_id)
    )


async def db_file_sha(session: AsyncSession, connection_id: uuid.UUID) -> str | None:
    """The uploaded file's sha256, without reading its content; ``None``: no file."""
    return await session.scalar(
        select(DbFileTable.sha256).where(DbFileTable.connection_id == connection_id)
    )


async def read_db_file(session: AsyncSession, connection_id: uuid.UUID) -> bytes | None:
    """The uploaded file's bytes; ``None``: no file."""
    return await session.scalar(
        select(DbFileTable.content).where(DbFileTable.connection_id == connection_id)
    )


__all__ = [
    "all_connections",
    "db_file_sha",
    "delete_connection",
    "drop_db_file",
    "drop_sync",
    "find_connection",
    "get_connection",
    "list_connections",
    "lock_connection",
    "lock_tokens",
    "mark_needs_reconnect",
    "pending_syncs",
    "project_sync_state",
    "put_db_file",
    "put_scope",
    "read_db_file",
    "read_secrets",
    "read_tokens",
    "record_health",
    "request_reconnect",
    "set_sync",
    "store_tokens",
    "upsert_connection",
]
