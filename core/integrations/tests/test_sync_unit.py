"""The sync job's logic without Postgres or Redis (ADR 0005 §5 and §6): scope, the
unchanged rule, failures stored by kind, author matching and the rows to load. The
integration tests in ``test_sync.py`` run it end to end."""

import ast
import hashlib
import uuid
from collections.abc import Sequence
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest
from pydantic import JsonValue

from core import index_store, indexer, queue, workspace
from core.blobs import BlobError
from core.db.rows import ConnectionRow, Person
from core.facts import identity_key
from core.indexer import Index, IndexedEdge, IndexedNode
from core.integrations import (
    Registry,
    indexing,
    repo_sync,
    service,
    sync,
    sync_queue,
    sync_status,
)
from core.integrations.tokens import ReconnectNeeded
from core.logging import captured
from core.workspace import Commit, WorkspaceError
from inceptiq_sdk import AuthError, Resource

pytestmark = pytest.mark.anyio
ORG = uuid.uuid4()


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


def connection(**changes: object) -> ConnectionRow:
    now = datetime.now(UTC)
    fields: dict[str, object] = {
        "id": uuid.uuid4(),
        "org_id": ORG,
        "project_id": uuid.uuid4(),
        "plugin_id": "toy",
        "plugin_version": "0.1.0",
        "external_id": "u",
        "account": "a",
        "config": {},
        "scopes": [],
        "manage_url": None,
        "health": "ok",
        "health_detail": "",
        "checked_at": now,
        "resources": [Resource(ref="a/x", name="x"), Resource(ref="a/y", name="y")],
        "resources_at": now,
        "created_by": "ada",
        "created_at": now,
        "tenant": None,
        "reconnect_requested_by": None,
        "reconnect_requested_at": None,
        "scope": {"all": False, "resources": ["a/x"]},
        "enabled": True,
        "sync": {},
    }
    return ConnectionRow.model_validate(fields | changes)


def person(identities: dict[str, str]) -> Person:
    return Person(
        id=uuid.uuid4(),
        login="dev",
        display_name="Dev",
        app_role="editor",
        identities=identities,
        last_seen_at=None,
    )


def test_the_scope_is_its_list_or_every_granted_repo() -> None:
    assert service.in_scope(connection()) == ["a/x"]
    assert service.in_scope(connection(scope={"all": True, "resources": []})) == [
        "a/x",
        "a/y",
    ]
    assert sync_queue.key("c1", "a/x") == "sync:c1:a/x"


async def test_unchanged_needs_the_sha_the_indexer_and_the_stored_index() -> None:
    """ADR 0018 §3: the bucket holding this commit's index, not a file on the disk."""
    row, s1, s2 = connection(), "1" * 40, "2" * 40
    pid, cid = str(row.project_id), str(row.id)
    held: JsonValue = {"sha": s1, "indexer": indexer.INDEXER, "status": "queued"}
    assert not await repo_sync.unchanged(held, s1, row, "a/x")
    built = index_store.build_path(pid, cid, "a/x")
    built.write_text("")
    await index_store.store(built, str(ORG), pid, cid, "a/x", s1)  # recorded
    assert await repo_sync.unchanged(held, s1, row, "a/x")
    assert not await repo_sync.unchanged(held, s2, row, "a/x")
    assert not await repo_sync.unchanged({"sha": s1, "indexer": "x@0"}, s1, row, "a/x")
    assert not await repo_sync.unchanged(None, s1, row, "a/x")


@pytest.mark.parametrize(
    ("error", "shown"),
    [
        (AuthError("401 ghu_secret"), "the system refused our credentials"),
        (ReconnectNeeded("ghu_secret refused"), "the connection needs a reconnect"),
        (
            WorkspaceError("git fetch failed (128): ghu_secret"),
            "git fetch failed (128)",
        ),
        (KeyError("ghu_secret"), "the sync failed (KeyError)"),
        (BlobError("denied"), "the code index couldn't be stored or checked (denied)"),
    ],
)
def test_a_failure_is_shown_by_kind_never_with_a_plugins_message(
    error: Exception, shown: str
) -> None:
    got = sync_status.error_text(error)
    assert got == shown


async def test_jobs_refuse_to_run_unconfigured(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(sync, "_state", {})
    with pytest.raises(RuntimeError, match="configure"):
        await sync.sync_resource(project_id="p", connection_id="c", ref="a/x")
    monkeypatch.setattr(index_store, "_state", {})  # no code plugin: no cache
    with pytest.raises(RuntimeError, match="configure"):
        await sync.purge(org_id=str(ORG), project_id="p", connection_id="c")
    assert await sync.sweep_orphans() == 0  # nothing to sweep, and no database read


class Recorded:
    def __init__(self) -> None:
        self.statuses: list[dict[str, JsonValue]] = []


@pytest.fixture
def finished(monkeypatch: pytest.MonkeyPatch) -> Recorded:
    out = Recorded()

    async def settle(row: Any, ref: str, prev: Any, outcome: Any, s: float) -> None:
        del row, ref, prev, s
        out.statuses.append(outcome.status)

    monkeypatch.setattr(sync, "_settle", settle)
    sync.configure(
        Registry.load(
            (), {}
        ),  # no toy: a repo; never opened (open_connection is patched)
        redis_url="redis://unused",
        index_slots=1,
        plan_embeddings=False,
    )
    return out


def begun(monkeypatch: pytest.MonkeyPatch, row: ConnectionRow | None) -> None:
    async def begin(
        *args: object, tick: bool = False
    ) -> tuple[ConnectionRow, uuid.UUID, None] | None:
        del args, tick
        return None if row is None else (row, ORG, None)

    monkeypatch.setattr(sync, "_begin", begin)


async def test_a_gone_connection_is_skipped(
    monkeypatch: pytest.MonkeyPatch, finished: Recorded
) -> None:
    begun(monkeypatch, None)
    with captured() as lines:
        await sync.sync_resource(
            project_id=str(uuid.uuid4()), connection_id=str(uuid.uuid4()), ref="a/x"
        )
    assert finished.statuses == []
    assert [(x["event"], x["outcome"]) for x in lines] == [("plugin.sync", "skipped")]


async def test_a_connection_needing_a_reconnect_fails_before_any_call(
    monkeypatch: pytest.MonkeyPatch, finished: Recorded
) -> None:
    row, error = connection(health="needs_reconnect"), "needs a reconnect"
    begun(monkeypatch, row)

    async def never(*args: object) -> None:
        raise AssertionError("the plugin was called")

    monkeypatch.setattr(service, "open_connection", never)
    with captured() as lines:
        await sync.sync_resource(
            project_id=str(row.project_id),
            connection_id=str(row.id),
            ref="a/x",
            traceparent="00-" + "a" * 32 + "-" + "b" * 16 + "-01",
        )
    (status,) = finished.statuses
    assert (status["status"], status["sha"], status["indexer"]) == (
        "failed",
        None,
        None,
    )
    assert error in str(status["error"])
    (line,) = lines
    assert (line["outcome"], line["trace_id"]) == ("error", "a" * 32)


async def test_enqueue_marks_then_queues_and_reports_already(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    marks: list[tuple[str, tuple[str, ...]]] = []
    keys: list[str] = []

    async def set_sync(*args: Any, unless: tuple[str, ...] = ()) -> bool:
        marks.append((args[3], unless))
        return True

    async def enqueue(job: queue.Job, *, key: str, **kwargs: object) -> bool:
        del job, kwargs
        keys.append(key)
        return key.endswith("a/x")

    class Session:
        async def commit(self) -> None:
            marks.append(("commit", ()))

    monkeypatch.setattr(sync_queue.connections, "set_sync", set_sync)
    monkeypatch.setattr(queue, "enqueue", enqueue)
    row = connection()
    got = await sync_queue.enqueue_syncs(Session(), row, ["a/x", "a/y"])  # type: ignore[arg-type]
    assert got == (["a/x"], ["a/y"])
    busy = sync_queue.BUSY
    assert marks == [("a/x", busy), ("a/y", busy), ("commit", ())]
    assert keys == [f"sync:{row.id}:a/x", f"sync:{row.id}:a/y"]


async def test_purging_a_connection_removes_its_cached_indexes(
    finished: Recorded,
) -> None:
    del finished
    pid, cid = str(uuid.uuid4()), str(uuid.uuid4())
    held = index_store.cached_path(pid, cid, "a/x", "1" * 40)
    held.parent.mkdir(parents=True)
    held.write_bytes(b"x")
    await sync.purge(org_id=str(ORG), project_id=pid, connection_id=cid)
    assert not held.parents[3].exists()  # <cache>/<project>/<connection>


async def test_a_scope_change_drops_the_removed_and_queues_the_new(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    calls: list[tuple[str, object]] = []

    async def delete_object(s: object, p: object, system: str, ref: str) -> int:
        calls.append(("delete", ref))
        return 1

    async def drop_sync(s: object, p: object, c: object, refs: Sequence[str]) -> None:
        calls.append(("drop", list(refs)))

    async def mark(s: object, row: object, refs: Sequence[str]) -> None:
        calls.append(("mark", list(refs)))

    async def purge(o: object, p: object, c: object, ref: str | None = None) -> None:
        calls.append(("purge", ref))

    async def syncs(row: object, refs: Sequence[str], **_: object) -> Any:
        calls.append(("sync", list(refs)))

    monkeypatch.setattr(sync_queue.graph, "delete_object", delete_object)
    monkeypatch.setattr(sync_queue.connections, "drop_sync", drop_sync)
    monkeypatch.setattr(sync_queue, "mark_queued", mark)
    monkeypatch.setattr(sync_queue, "enqueue_purge", purge)
    monkeypatch.setattr(sync_queue, "queue_syncs", syncs)
    before = connection(scope={"all": False, "resources": ["a/x"]})
    after = connection(**(before.model_dump() | {"scope": {"resources": ["a/y"]}}))
    change = await sync_queue.scope_changed(object(), before, after)  # type: ignore[arg-type]
    assert calls == [("delete", "a/x"), ("drop", ["a/x"]), ("mark", ["a/y"])]
    await sync_queue.queue_scope_change(after, change)
    assert calls[3:] == [("purge", "a/x"), ("sync", ["a/y"])]


def test_a_codeowners_symlink_or_missing_file_is_skipped(tmp_path: Path) -> None:
    (tmp_path / "docs").mkdir()
    (tmp_path / "docs" / "CODEOWNERS").write_text("* @acme/all\n")
    (tmp_path / "CODEOWNERS").symlink_to(tmp_path / "docs" / "CODEOWNERS")
    paths = ["CODEOWNERS", "none/CODEOWNERS", "docs/CODEOWNERS"]
    assert workspace.codeowners(tmp_path, paths) == "* @acme/all\n"
    assert workspace.codeowners(tmp_path, ["none"]) is None


def test_authors_match_people_by_email_hash_or_no_reply_login() -> None:
    dev = person({"email": hashlib.sha256(b"dev@example.com").hexdigest()})
    bot = person({"toy": "Octo"})
    log = [
        Commit("feat: a", "Dev", " Dev@Example.com ", ("a.py",)),
        Commit("fix: b", "Octo", "9+octo@users.noreply.example.com", ("a.py",)),
        Commit("fix: c", "Stranger", "octo@noreply.elsewhere.example", ("a.py",)),
    ]
    keys = {c.author_name: identity_key(str(ORG), c.author_email) for c in log}
    wanted = {k: name for name, k in keys.items()}
    got = {
        a.display_name: a.person_id
        for a in indexing.match_authors(
            ORG, log, wanted, [dev, bot], "toy", "users.noreply.example.com"
        )
    }
    assert got == {"Dev": dev.id, "Octo": bot.id, "Stranger": None}  # only its domain
    domain = "users.noreply.example.com"
    assert indexing.noreply_login("octo@users.noreply.example.com", domain) == "octo"
    assert indexing.noreply_login("a@b.example", domain) is None
    assert indexing.noreply_login("1+octo@users.noreply.example.com", None) is None


def test_the_rows_to_load_carry_author_ids_and_never_json() -> None:
    def node(ref: str, kind: str = "file") -> IndexedNode:
        path = ref.partition("#")[0]
        sym = None if kind == "file" else "function"
        return IndexedNode(ref, kind, ref, sym, path, 1, 5, None, None, "python", False)

    ix = Index(
        nodes=[node("a.py"), node("a.py#f", "symbol"), node("m/schema.json")],
        edges=[IndexedEdge("a.py#f", "a.py#f~2", "calls", True)],
    )
    attrs = {
        "a.py": {
            "churn_365d": 1,
            "top_authors": [{"identity_key": "k", "display_name": "D", "commits": 1}],
        }
    }
    nodes, edges = indexing.records(ix, attrs, {"k": 7}, "s1")  # type: ignore[arg-type]
    assert [n.ref for n in nodes] == ["a.py", "a.py#f"]
    assert nodes[0].attrs["top_authors"] == [{"author_id": 7, "commits": 1}]
    assert (nodes[0].attrs["commit"], nodes[1].attrs) == (
        "s1",
        {"call_sites": 0, "commit": "s1"},
    )
    assert edges[0].heuristic is True


@pytest.mark.parametrize(
    ("org", "project"), [(str(ORG), "../../etc"), ("../..", str(uuid.uuid4()))]
)
async def test_purge_a_hostile_part_raises_before_any_path_is_built(
    finished: Recorded, tmp_path: Path, org: str, project: str
) -> None:
    """A project or org ID containing ``/`` (like ``../../etc``) must raise
    WorkspaceError before the bucket or the filesystem is touched (``ref=None`` path,
    no DB required)."""
    del finished
    # Put something at the path that a path-traversal would reach.
    victim = tmp_path / "etc" / "passwd"
    victim.parent.mkdir(parents=True)
    victim.write_text("secret")
    with pytest.raises(WorkspaceError, match="safe path"):
        await sync.purge(org_id=org, project_id=project, connection_id="passwd")
    assert victim.exists(), "a hostile part must not delete outside the cache"


def test_every_index_job_is_queued_on_the_index_queue() -> None:
    """Every ``enqueue`` of an index job, anywhere in core, names the index queue, or
    ``on``, which ``queue_for`` picks (``tickets`` for a ticket project, ADR 0011 §3):
    on the CR loop's queue no worker would run it (ADR 0005 §5)."""
    names = {job.__name__ for job in sync_queue.INDEX_JOBS}
    calls = 0
    for source in Path(sync_queue.__file__).parents[1].rglob("*.py"):
        for call in ast.walk(ast.parse(source.read_text(encoding="utf-8"))):
            if not (isinstance(call, ast.Call) and call.args):
                continue
            func, first = call.func, call.args[0]
            called = func.attr if isinstance(func, ast.Attribute) else ""
            job = first.attr if isinstance(first, ast.Attribute) else ""
            if called == "enqueue" and job in names:
                calls += 1
                queued_on = {k.arg: k.value for k in call.keywords}.get("queue")
                assert isinstance(queued_on, ast.Name), f"{source}:{call.lineno}"
                assert queued_on.id in {"QUEUE", "on"}, f"{source}:{call.lineno}"
    assert sync_queue.QUEUE == "index"
    assert set(sync_queue.TICKET_JOBS) <= set(sync_queue.INDEX_JOBS)
    assert calls >= len(names)


@pytest.mark.parametrize(
    ("status", "calls", "fails"),
    [("ok", 1, False), ("unchanged", 0, False), ("ok", 1, True)],
)
async def test_on_synced_runs_after_an_ok_settle_only(
    monkeypatch: pytest.MonkeyPatch,
    finished: Recorded,
    status: str,
    calls: int,
    fails: bool,
) -> None:
    """ADR 0009 §1: the injected hook gets the project and the sync's request and
    trace once its resource settled ``ok``; ``unchanged`` never calls it. A failing
    hook is logged on ``plugin.sync`` and never fails the settled sync."""
    row = connection()
    begun(monkeypatch, row)
    seen: list[tuple[uuid.UUID, str | None, str | None]] = []

    async def attempt(*args: object) -> dict[str, JsonValue]:
        del args
        return {"status": status, "sha": "s", "indexer": "i", "error": None}

    async def hook(
        project_id: uuid.UUID, request_id: str | None, traceparent: str | None
    ) -> None:
        seen.append((project_id, request_id, traceparent))
        if fails:
            raise ConnectionError

    monkeypatch.setattr(repo_sync, "attempt", attempt)
    sync.configure(
        Registry.load((), {}),
        redis_url="redis://unused",
        index_slots=1,
        plan_embeddings=False,
        on_synced=hook,
    )
    parent = "00-" + "a" * 32 + "-" + "b" * 16 + "-01"
    with captured() as lines:
        await sync.sync_resource(
            project_id=str(row.project_id),
            connection_id=str(row.id),
            ref="a/x",
            request_id="req-1",
            traceparent=parent,
        )
    assert seen == [(row.project_id, "req-1", parent)] * calls
    assert finished.statuses == [
        {"status": status, "sha": "s", "indexer": "i", "error": None}
    ]
    (line,) = lines
    assert line["outcome"] == "ok"
    if fails:
        assert line["attrs"] == {"status": "ok", "on_synced": "ConnectionError"}
