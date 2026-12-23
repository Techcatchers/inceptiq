"""A connection's per-resource sync state (ADR 0005 §5): ``connection.sync.resources``,
one status per in-scope repo, model or ticket project. Only the sync jobs write it.
Split from ``connections`` (rule 4), which re-exports these names. Writes flush; the
caller commits.
"""

import json
import uuid
from collections.abc import Sequence

from pydantic import JsonValue
from sqlalchemy import bindparam, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from core.db.models import ConnectionTable
from core.db.rows import ConnectionRow, RepoSync

_STATUS = "coalesce(sync -> 'resources' -> :ref ->> 'status', '')"
_SET_SYNC = """
UPDATE connection SET sync = jsonb_set(
  jsonb_set(sync, '{resources}', coalesce(sync -> 'resources', '{}'::jsonb)),
  ARRAY['resources', :ref],
  coalesce(sync -> 'resources' -> :ref, '{}'::jsonb) || CAST(:patch AS jsonb))
WHERE project_id = :project AND id = :connection
"""


async def set_sync(
    session: AsyncSession,
    project_id: uuid.UUID,
    connection_id: uuid.UUID,
    ref: str,
    patch: dict[str, JsonValue],
    *,
    unless: tuple[str, ...] = (),
) -> bool:
    """Merge ``patch`` into ``sync.resources[ref]`` (ADR 0005 §5), one ``jsonb_set``.
    Skipped (False) while that repo's status is one of ``unless``."""
    params: dict[str, object] = {
        "project": project_id,
        "connection": connection_id,
        "ref": ref,
        "patch": json.dumps(patch),
    }
    guard = f" AND {_STATUS} NOT IN :unless" if unless else ""
    stmt = text(_SET_SYNC + guard + " RETURNING id")
    if unless:
        stmt = stmt.bindparams(bindparam("unless", expanding=True))
        params["unless"] = list(unless)
    return (await session.execute(stmt, params)).first() is not None


async def drop_sync(
    session: AsyncSession,
    project_id: uuid.UUID,
    connection_id: uuid.UUID,
    refs: Sequence[str],
) -> None:
    """Forget the status of the resources that left the scope, all of them in one
    expression: an ``UPDATE … FROM unnest(…)`` joining several rows to one connection
    applies only one of them."""
    if refs:
        await session.execute(
            text(
                "UPDATE connection SET sync = jsonb_set(sync, '{resources}',"
                " coalesce(sync->'resources', '{}'::jsonb) - CAST(:refs AS text[]))"
                " WHERE project_id = :project AND id = :connection"
            ),
            {"project": project_id, "connection": connection_id, "refs": list(refs)},
        )


async def pending_syncs(
    session: AsyncSession,
) -> list[tuple[uuid.UUID, uuid.UUID, str]]:
    """``(project_id, connection_id, ref)`` of every repo left queued or running on a
    connection that is switched on."""
    rows = await session.execute(
        text(
            "SELECT c.project_id, c.id, r.key FROM connection c,"
            " jsonb_each(coalesce(c.sync -> 'resources', '{}'::jsonb)) AS r"
            " WHERE c.enabled AND r.value ->> 'status' IN ('queued', 'running')"
            " ORDER BY c.project_id, c.id, r.key"
        )
    )
    return [(p, c, ref) for p, c, ref in rows]


def _text(status: dict[str, JsonValue], name: str) -> str | None:
    value = status.get(name)
    return value if isinstance(value, str) and value else None


async def project_sync_state(
    session: AsyncSession, project_id: uuid.UUID
) -> list[RepoSync]:
    """Every in-scope repo of each of the project's connections, with its sync status:
    a read only. Every plugin is listed; the caller keeps the categories it wants."""
    out: list[RepoSync] = []
    found = await session.scalars(
        select(ConnectionTable)
        .where(ConnectionTable.project_id == project_id)
        .order_by(ConnectionTable.plugin_id)
    )
    for row in (ConnectionRow.model_validate(r) for r in found):
        refs = (
            [r.ref for r in row.resources or ()]
            if row.scope.all
            else list(row.scope.resources)
        )
        resources = row.sync.get("resources")
        held = resources if isinstance(resources, dict) else {}
        for ref in refs:
            raw = held.get(ref)
            status = raw if isinstance(raw, dict) else {}
            out.append(
                RepoSync(
                    connection_id=row.id,
                    plugin_id=row.plugin_id,
                    enabled=row.enabled,
                    health=row.health,
                    ref=ref,
                    status=_text(status, "status"),
                    sha=_text(status, "sha"),
                    error=_text(status, "error"),
                    finished_at=_text(status, "finished_at"),  # pyright: ignore[reportArgumentType] - ISO text, parsed by the model
                )
            )
    return out
