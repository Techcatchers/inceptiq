"""A stored toy connection for the token tests: an org, a project, and a row holding
tokens the toy system (``iq_toy.TOKENS``) issued, committed as a connect would."""

import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any

from core.db.repos import connections, profile
from core.db.rows import NewConnection
from core.db.testing import Sessions
from core.integrations import Registry

ENV = {"IQ_PLUGIN_TOY_API_KEY": "k-test"}


def registry() -> Registry:
    """One registry is one connection pool's worth of callers: two stand for the api
    and the worker."""
    return Registry.load(["toy"], ENV)


@dataclass(frozen=True)
class Seeded:
    project_id: uuid.UUID
    connection_id: uuid.UUID
    access_token: str
    refresh_token: str


async def connection(
    sessions: Sessions,
    toy_tokens: Any,
    *,
    expires_in: timedelta = timedelta(hours=1),
    refresh_expires_in: timedelta | None = timedelta(days=30),
) -> Seeded:
    """``expires_in`` is how long the stored access token has left."""
    grant = toy_tokens.issue()
    now = datetime.now(UTC)
    async with sessions() as session:
        await profile.put_org(session, slug="kestrel", name="Kestrel Co")
        project = await profile.create_project(session, name="Comp")
        row = await connections.upsert_connection(
            session,
            project_id=project.id,
            plugin_id="toy",
            new=NewConnection(
                plugin_version="0.1.0",
                external_id="u-ada",
                account="ada@toy.example",
                config={},
                scopes=[],
                manage_url=None,
                tenant=None,
                access_token=grant.access_token,
                refresh_token=grant.refresh_token,
                expires_at=now + expires_in,
                refresh_expires_at=now + refresh_expires_in
                if refresh_expires_in
                else None,
            ),
            created_by="ada",
        )
        await session.commit()
    return Seeded(
        project.id,
        row.id,
        grant.access_token.get_secret_value(),
        grant.refresh_token.get_secret_value(),
    )
