"""One repo's sync (ADR 0005 §5), split out of ``sync``: the plugin's ``checkout`` →
**unchanged** when the SHA and the indexer string match the index held and the bucket
holds its ``text.db`` (ADR 0018 §3) → a fresh clone in a scratch directory →
index → load (``indexing.index_repo``, ADR 0018 phase 2). The job, its status and its
locks are ``sync``'s."""

import uuid
from typing import Protocol

from pydantic import JsonValue

from core import index_store, indexer
from core.db.rows import ConnectionRow
from core.integrations import indexing, service
from core.integrations.registry import Registry
from core.integrations.tokens import ReconnectNeeded


class RepoEnv(Protocol):
    """What a repo's sync needs of the worker's settings."""

    @property
    def registry(self) -> Registry: ...
    @property
    def redis_url(self) -> str: ...
    @property
    def index_slots(self) -> int: ...


async def unchanged(prev: JsonValue, sha: str, row: ConnectionRow, ref: str) -> bool:
    """An object expired by the lifecycle rule or removed by Purge makes it a real
    sync (ADR 0005 §8)."""
    return (
        isinstance(prev, dict)
        and prev.get("sha") == sha
        and prev.get("indexer") == indexer.INDEXER
        and await index_store.stored(
            str(row.org_id), str(row.project_id), str(row.id), ref, sha
        )
    )


async def attempt(
    env: RepoEnv,
    row: ConnectionRow,
    org_id: uuid.UUID,
    ref: str,
    prev: JsonValue,
) -> dict[str, JsonValue]:
    if row.health == "needs_reconnect":
        raise ReconnectNeeded("the connection needs a reconnect")
    out = await (await service.open_connection(env.registry, row)).checkout(ref)
    status: dict[str, JsonValue] = {"status": "unchanged"}
    if not await unchanged(prev, out.sha, row, ref):
        # Note: one runner, in-process (IQ_INDEX_RUNNER=local); phase 3's job
        # launcher's facade goes here with the second (ADR 0018 P.4).
        status = await indexing.index_repo(
            row,
            org_id,
            ref,
            out,
            redis_url=env.redis_url,
            index_slots=env.index_slots,
        )
    return status | {"sha": out.sha, "indexer": indexer.INDEXER, "error": None}
