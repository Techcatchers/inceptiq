"""A world for act 6's tests (ADR 0012 §6): "the fix branch" is a second commit of the
protolab test world's repo, ``acme/comp``, whose ``compute`` now pays the request's
rate on the amount net of credits. Its ``text.db`` is built from a synthetic tree in a
temporary index cache, as the code index builds it (ADR 0018); a code connection holds the repo in
scope, and its sync state says which commit the index holds. No git, no network.

    connect(session, project_id, sha)  -> ConnectionRow
    index_fix(tmp, connection)          the fix commit's ``text.db`` (or a revert's), cached
    synced_at(session, connection, sha) the index now holds ``sha``
"""

import uuid
from datetime import UTC, datetime, timedelta
from pathlib import Path

from pydantic import JsonValue, SecretStr

from core.agents.protolab.tests.world import SLICE, SYSTEM
from core.db import Session
from core.db.repos import connections
from core.db.rows import ConnectionRow, IntegrationScope, NewConnection
from core.tests.conftest import ast_nodes
from core.tests.index_cache import seed

REPO = "acme/comp"
SYSTEM_ID = SYSTEM.ref.id
"""``code:acme/comp``: the system the simulation read at ``a`` * 40."""
FIX = "b" * 40
"""The fix branch's head."""
FIXED = (
    "def compute(deal):\n"
    "    # the request: the new rate on the amount net of customer credits\n"
    "    rate = 0.08\n"
    "    return round(max(deal.amount_cents - deal.credits_cents, 0) * rate)\n"
)
"""Lines 10 to 13 of ``comp/commission.py`` at ``FIX``, where the simulation read
today's ``compute`` (the 6% gross one)."""
TODAY = "\n".join(SLICE.lines) + "\n"
"""Today's ``compute``, byte for byte as the simulation read it."""


async def connect(session: Session, project_id: uuid.UUID, sha: str) -> ConnectionRow:
    """A switched-on code connection holding ``REPO``, synced at ``sha``, in the
    caller's transaction."""
    row = await connections.upsert_connection(
        session,
        project_id=project_id,
        plugin_id="toy",
        new=NewConnection(
            plugin_version="0.1.0",
            external_id="u",
            account="a",
            config={},
            scopes=[],
            manage_url=None,
            tenant=None,
            access_token=SecretStr("t"),
            refresh_token=SecretStr("r"),
            expires_at=datetime.now(UTC) + timedelta(hours=1),
            refresh_expires_at=None,
        ),
        created_by="ada",
    )
    found = await connections.put_scope(
        session,
        row.project_id,
        row.id,
        scope=IntegrationScope(resources=[REPO]),
        enabled=True,
    )
    assert found is not None
    await synced_at(session, found, sha)
    return found


def _synced(sha: str) -> dict[str, JsonValue]:
    return {"status": "ok", "sha": sha, "error": None}


def index_fix(
    tmp: Path, row: ConnectionRow, body: str = FIXED, *, sha: str = FIX
) -> None:
    """The ``text.db`` the sync leaves for commit ``sha`` whose ``compute`` (lines 10
    on) is ``body``: the fix commit's by default, ``TODAY`` for a revert. Needs
    ``core.tests.index_cache.use_cache``."""
    tree = tmp / f"tree-{abs(hash(body))}"
    (tree / "comp").mkdir(parents=True, exist_ok=True)
    head = "".join(f"# line {n}\n" for n in range(1, 10))
    (tree / "comp" / "commission.py").write_text(head + body)
    seed(tree, ast_nodes(tree), row.project_id, row.id, REPO, sha)


async def synced_at(session: Session, row: ConnectionRow, sha: str) -> None:
    """The index now holds ``sha``: the sync job's status, in the caller's
    transaction."""
    await connections.set_sync(session, row.project_id, row.id, REPO, _synced(sha))
