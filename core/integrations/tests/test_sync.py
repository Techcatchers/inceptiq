"""The sync job (ADR 0005 §5) on Postgres and Redis, over a synthetic ``file://`` repo:
a full sync, unchanged, one run per key, re-enqueue on restart, failures, purge and
project isolation. The indexer is faked from the repo's AST (``core/tests`` runs
CodeGraph itself); git, ``text.db`` in the storage emulator's bucket (ADR 0018), the
facts and the load are real. The temporary directory is the test's own (``scratch``),
so a sync's clone is seen to go (ADR 0018 phase 2)."""

import hashlib
import json
import os
import tempfile
import uuid
from collections.abc import AsyncIterator
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any, TypedDict

import pytest
from pydantic import JsonValue, SecretStr

from core import index_store, indexer, queue, workspace
from core.blobs import Bucket
from core.db import new_session, session_scope
from core.db.repos import connections, graph, profile
from core.db.rows import IntegrationScope, NewConnection
from core.indexer import Index, IndexedEdge
from core.integrations import Registry, service, sync, sync_queue
from core.integrations.tokens import ReconnectNeeded
from core.logging import captured
from core.tests.conftest import FILES, ast_nodes, commit, git
from core.tests.jobs import wait
from core.tests.storage import EMULATOR, new_bucket
from inceptiq_sdk import AuthError, Checkout, Provenance

pytestmark = [pytest.mark.integration, pytest.mark.anyio]
REPO = "acme/billing"
HEADER = "Authorization: Basic c2VjcmV0LXRva2Vu"
EXT = "Ext Dev <123+ext-dev@users.noreply.example.com>"
CODEOWNERS = {"docs/CODEOWNERS": "app/commission/ @acme/comp\n"}


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


class SyncArgs(TypedDict):
    """``sync_resource``'s identifying arguments."""

    project_id: str
    connection_id: str
    ref: str


@dataclass
class World:
    org_id: uuid.UUID
    project_id: uuid.UUID
    connection_id: uuid.UUID
    scratch: Path
    """The temporary directory a sync clones in: empty after every run."""
    cache: Path
    remote: Path
    head: str
    other_project_id: uuid.UUID
    checkouts: list[str]
    errors: list[Exception]
    bucket: Bucket

    @property
    def args(self) -> SyncArgs:
        return {
            "project_id": str(self.project_id),
            "connection_id": str(self.connection_id),
            "ref": REPO,
        }

    @property
    def key(self) -> str:
        return sync_queue.key(str(self.connection_id), REPO)

    @property
    def repo(self) -> Path:
        """The repo's directory in the index cache."""
        pid, cid = str(self.project_id), str(self.connection_id)
        return workspace.repo_dir(self.cache, pid, cid, REPO)

    @property
    def ids(self) -> tuple[str, str, str]:
        """The org, project and connection, as ``index_store`` takes them."""
        return str(self.org_id), str(self.project_id), str(self.connection_id)

    def left(self) -> list[Path]:
        """What a sync left in the temporary directory: nothing, always."""
        return list(self.scratch.iterdir())


class FakeConnection:
    def __init__(self, world: World, error: Exception | None) -> None:
        self.world, self.error = world, error

    async def checkout(self, resource: str) -> Checkout:
        self.world.checkouts.append(resource)
        if self.error is not None:
            raise self.error
        return Checkout(
            clone_url=self.world.remote.as_uri(),
            sha=self.world.head,
            auth_header=SecretStr(HEADER),
            owners_paths=["docs/CODEOWNERS"],
            noreply_domain="users.noreply.example.com",
            provenance=Provenance(
                source_system="toy",
                source_ref=REPO,
                source_version=self.world.head,
                observed_at=datetime.now(UTC),
            ),
        )


def fake_index(tree: Path) -> Index:
    """The AST's nodes, plus the edges CodeGraph would find in the synthetic repo."""
    calls = [
        (
            "app/commission/payout.py#Payout::compute",
            "app/commission/rates.py#net_of_credits",
        ),
        (
            "app/commission/payout.py#Payout::compute",
            "app/commission/rates.py#commission_rate",
        ),
        ("tests/test_net_of_credits.py", "app/commission/rates.py"),
    ]
    edges = [
        IndexedEdge(s, d, "imports" if "#" not in s else "calls", False)
        for s, d in calls
    ]
    return Index(nodes=ast_nodes(tree), edges=edges)


@pytest.fixture
async def world(
    engine_on: None, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> AsyncIterator[World]:
    del engine_on
    remote = tmp_path / "remote"
    remote.mkdir()
    git(remote, "init", "-q", "-b", "main")
    commit(remote, FILES | CODEOWNERS, "feat: commission rates")
    (remote / "app/commission/rates.py").write_text(
        FILES["app/commission/rates.py"] + "\n"
    )
    git(remote, "add", "-A")
    git(remote, "commit", "-q", f"--author={EXT}", "-m", "fix: credits")
    head = git(remote, "rev-parse", "HEAD")
    async with session_scope() as s:
        org, _ = await profile.put_org(s, slug="kestrel", name="K")
        project = await profile.create_project(s, name="Comp")
        other = await profile.create_project(s, name="Other")
        dev = await profile.ensure_person(s, login="dev", app_role="editor", seen=False)
        assert dev is not None
        digest = hashlib.sha256(b"dev@example.com").hexdigest()
        await profile.patch_person(s, org.id, dev.id, {"identities": {"email": digest}})
        row = await connections.upsert_connection(
            s,
            project_id=project.id,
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
        scope = IntegrationScope(resources=[REPO])
        await connections.put_scope(s, project.id, row.id, scope=scope, enabled=True)
    bucket = await new_bucket(monkeypatch)
    built = World(
        org.id,
        project.id,
        row.id,
        tmp_path / "tmp",
        tmp_path / "cache",
        remote,
        head,
        other.id,
        [],
        [],
        bucket,
    )
    built.scratch.mkdir()
    monkeypatch.setattr(tempfile, "tempdir", str(built.scratch))
    index_store.configure(bucket, built.cache)

    async def opened(registry: Registry, stored: Any) -> FakeConnection:
        del registry, stored
        return FakeConnection(built, built.errors.pop() if built.errors else None)

    monkeypatch.setattr(service, "open_connection", opened)
    monkeypatch.setattr(workspace, "PROTOCOLS", ("https", "file"))
    monkeypatch.setattr(indexer, "index", fake_index)
    sync.configure(
        Registry.load((), {}),
        redis_url=os.environ["REDIS_URL"],
        index_slots=2,
        plan_embeddings=False,
    )
    await queue.connect(os.environ["REDIS_URL"])
    yield built
    await queue.disconnect()


async def status(w: World) -> dict[str, JsonValue]:
    async with session_scope() as s:
        row = await connections.get_connection(s, w.project_id, w.connection_id)
    assert row is not None
    resources = row.sync["resources"]
    assert isinstance(resources, dict)
    found = resources[REPO]
    assert isinstance(found, dict)
    return found


async def test_a_full_sync_then_unchanged_then_a_new_indexer(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    with captured() as lines:
        await sync.sync_resource(**world.args)
    got = await status(world)
    assert (got["status"], got["sha"], got["indexer"]) == (
        "ok",
        world.head,
        indexer.INDEXER,
    )
    assert (got["files"], got["edges"], got["error"]) == (4, 3, None)
    assert got["text_files"] == {
        "code": 3,
        "test": 1,
        "data_model": 1,
        "excluded": 2,
        "too_large": 1,
    }
    oid, pid, cid = world.ids
    assert await index_store.stored(oid, pid, cid, REPO, world.head)  # in the bucket
    assert index_store.cached_path(pid, cid, REPO, world.head).is_file()  # and warm
    assert world.left() == []  # ADR 0018 phase 2: no clone kept
    event = next(line for line in lines if line["event"] == "plugin.sync")
    assert (event["outcome"], event["attrs"]) == ("ok", {"status": "ok"})

    async with session_scope() as s:
        (rates,) = await graph.impact_facts(
            s, world.project_id, paths=["app/commission/rates.py"]
        )
        assert (rates.churn_365d, rates.fix_commits_365d) == (2, 1)
        assert rates.owner_teams == ["acme/comp"]
        assert rates.test_files == ["tests/test_net_of_credits.py"]
        assert rates.commit == world.head
        assert sorted((a.display_name, a.status) for a in rates.authors) == [
            ("Dev", "member"),  # by the email's hash
            ("Ext Dev", "unknown"),  # a no-reply login nobody holds
        ]
        net = f"{REPO}:app/commission/rates.py#net_of_credits"
        touches = await graph.neighbours(s, world.project_id, [net])
        other = world.other_project_id
        assert await graph.impact_facts(s, other, paths=list(FILES)) == []
        assert await graph.neighbours(s, other, [net]) == []
        dump = json.dumps(
            [
                f.model_dump(mode="json")
                for f in await graph.impact_facts(
                    s, world.project_id, paths=list(FILES)
                )
            ]
        )
    assert [(t.name, t.why, t.via) for t in touches] == [("compute", "called_by", net)]
    assert "example.com" not in dump + json.dumps(got)
    assert "c2VjcmV0" not in json.dumps(got) + repr(lines)

    def no_git(*args: object, **kwargs: object) -> Path:
        raise AssertionError("an unchanged SHA ran git")

    def no_put(*args: object) -> bool:
        raise AssertionError("an unchanged SHA uploaded again")

    with monkeypatch.context() as m:
        m.setattr(workspace, "clone", no_git)
        m.setattr(world.bucket, "put_file", no_put)
        await sync.sync_resource(**world.args)
    assert (await status(world))["status"] == "unchanged"
    monkeypatch.setattr(indexer, "INDEXER", "codegraph@9.9.9")
    await sync.sync_resource(**world.args)
    assert (await status(world))["status"] == "ok"
    assert len(world.checkouts) == 3
    assert world.left() == []


@pytest.mark.parametrize(
    ("error", "shown"),
    [
        (AuthError("401: token ghu_secret"), "the system refused our credentials"),
        (ReconnectNeeded("the stored authorization has ended: reconnect"), "reconnect"),
    ],
)
async def test_a_refused_checkout_fails_without_a_retry(
    world: World, error: Exception, shown: str
) -> None:
    world.errors.append(error)
    with captured() as lines:
        await sync.sync_resource(**world.args)
    got = await status(world)
    assert got["status"] == "failed"
    assert shown in str(got["error"])
    assert (got["sha"], world.checkouts) == (None, [REPO])
    assert "ghu_secret" not in json.dumps(got) + repr(lines)
    (event,) = [line for line in lines if line["event"] == "plugin.sync"]
    assert event["outcome"] == "error"


async def test_a_failed_upload_fails_the_sync_and_leaves_no_cache(
    world: World, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """ADR 0018 §3: a bucket gone after boot fails the sync with the fixed text and
    ``sha`` cleared, and the cache holds nothing the bucket doesn't."""
    monkeypatch.setenv("STORAGE_EMULATOR_HOST", EMULATOR)
    gone = Bucket(f"iq-absent-{uuid.uuid4().hex[:8]}", bundled=True)
    index_store.configure(gone, tmp_path / "cache")
    with captured() as lines:
        await sync.sync_resource(**world.args)
    got = await status(world)
    assert (got["status"], got["sha"], got["indexer"]) == ("failed", None, None)
    assert got["error"] == "the code index couldn't be stored or checked (unavailable)"
    assert list((tmp_path / "cache").rglob("text.db*")) == []
    assert world.left() == []  # the scratch went too
    (event,) = [line for line in lines if line["event"] == "plugin.sync"]
    assert event["error"] == {"kind": "BlobError"}
    async with session_scope() as s:
        assert await graph.impact_facts(s, world.project_id, paths=list(FILES)) == []


async def test_the_same_repo_queued_twice_runs_once(world: World) -> None:
    async with new_session() as s:
        row = await connections.get_connection(s, world.project_id, world.connection_id)
        assert row is not None
        first = await sync_queue.enqueue_syncs(s, row, [REPO])
        second = await sync_queue.enqueue_syncs(s, row, [REPO])
    assert (first, second) == (([REPO], []), ([], [REPO]))
    assert (await status(world))["status"] == "queued"
    async with queue.worker(sync_queue.INDEX_JOBS, queue="index"):
        assert await wait(world.key, timeout_s=60, queue_name="index") == "complete"
    assert world.checkouts == [REPO]
    assert (await status(world))["status"] == "ok"


async def test_a_restart_requeues_a_repo_left_running(world: World) -> None:
    async with session_scope() as s:
        await connections.set_sync(
            s, world.project_id, world.connection_id, REPO, {"status": "running"}
        )
    async with queue.worker(
        sync_queue.INDEX_JOBS, queue="index", startup=sync_queue.recover
    ):
        assert await wait(world.key, timeout_s=60, queue_name="index") == "complete"
    assert (await status(world))["status"] == "ok"


async def test_purge_removes_a_repo_out_of_scope_and_a_disconnected_connection(
    world: World,
) -> None:
    await sync.sync_resource(**world.args)
    oid, pid, cid = world.ids
    await sync.purge(org_id=oid, **world.args)
    assert world.repo.is_dir(), "a repo still in the scope is kept"
    assert await index_store.stored(oid, pid, cid, REPO, world.head)
    async with session_scope() as s:
        await connections.delete_connection(s, world.project_id, world.connection_id)
    await sync.purge(org_id=oid, **world.args)
    assert not world.repo.exists()
    assert not await index_store.stored(oid, pid, cid, REPO, world.head)  # §4
    assert not index_store.cached_path(pid, cid, REPO, world.head).exists()
    await sync.purge(org_id=oid, project_id=pid, connection_id=cid)
    assert not world.repo.parent.exists()
    async with session_scope() as s:
        assert await graph.impact_facts(s, world.project_id, paths=list(FILES)) == []


async def test_a_failed_sync_after_ok_clears_sha_and_indexer(
    world: World,
) -> None:
    """A second sync that fails must clear sha and indexer so the next run re-indexes.
    Without this the unchanged check would falsely skip indexing."""
    await sync.sync_resource(**world.args)
    first = await status(world)
    assert first["status"] == "ok"
    assert first["sha"] is not None
    assert first["indexer"] is not None

    world.errors.append(AuthError("401: token ghu_secret"))
    await sync.sync_resource(**world.args)
    second = await status(world)
    assert second["status"] == "failed"
    assert second["sha"] is None, "sha must be cleared after failure"
    assert second["indexer"] is None, "indexer must be cleared after failure"


async def test_purge_on_a_repo_that_is_already_gone_is_a_noop(
    world: World,
) -> None:
    """Purging a directory that doesn't exist must not raise."""
    async with session_scope() as s:
        await connections.delete_connection(s, world.project_id, world.connection_id)
    # Nothing was ever stored or cached; purge must complete without error.
    assert not world.repo.exists()
    await sync.purge(org_id=str(world.org_id), **world.args)  # no exception
