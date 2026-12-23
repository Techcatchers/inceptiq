"""One repo's index run for the sync job (ADR 0005 §2, §3 and §6): git, the indexer,
``text.db`` (stored in the bucket, ADR 0018 §3), the risk facts and the load. The clone
lives in a scratch directory for this run only, removed before the load (ADR 0018
phase 2). Authors are matched to people here, by the hash of their email or the login
in the plugin's no-reply address; the raw email stays in memory.
"""

import asyncio
import hashlib
import re
import shutil
import tempfile
import threading
import uuid
from collections.abc import Callable, Sequence
from datetime import UTC, datetime
from pathlib import Path

from pydantic import JsonValue

from core import codetext, facts, index_store, indexer, workspace
from core.db import session_scope
from core.db.repos import connections, graph, profile
from core.db.rows import ConnectionRow, NewAuthor, NewEdge, NewNode, Person
from core.integrations.service import in_scope
from core.workspace import Commit
from inceptiq_sdk import Checkout

STOP_S = 60
"""After a cancel, how long the run waits for a step's thread to end before it leaves
the clean-up to that thread: a cancel stops the await, never git or the indexer."""


class _Scratch:
    """One run's scratch directory and, until it is stored, its ``text.db`` build in
    the cache, removed only once no step's thread can write to them (ADR 0018 P.3):
    by the run when its last step has ended, else by that step's thread when it ends.

    Note: git and the indexer aren't killed on a cancel, only waited for; run them
    through ``Popen`` and kill them if a stop's wait ever matters."""

    def __init__(self) -> None:
        self.path = Path(tempfile.mkdtemp(prefix=workspace.SCRATCH_PREFIX))  # 0700
        self.build: Path | None = None
        self.stored = False
        self._gone, self._idle = threading.Event(), threading.Event()
        self._idle.set()

    def _clean(self) -> None:
        shutil.rmtree(self.path, ignore_errors=True)
        if self.build is not None and not self.stored:
            index_store.drop_build(self.build)

    async def step[T](self, fn: Callable[..., T], /, *args: object, **kw: object) -> T:
        """``fn`` in a thread; if the run is over by the time it ends, it cleans up."""

        def run() -> T:
            try:
                return fn(*args, **kw)
            finally:
                self._idle.set()
                if self._gone.is_set():
                    self._clean()

        self._idle.clear()
        return await asyncio.to_thread(run)

    async def remove(self) -> None:
        self._gone.set()
        if await asyncio.to_thread(self._idle.wait, STOP_S):
            await asyncio.to_thread(self._clean)


def _build(
    tree: Path, built: Path, nodes: Sequence[indexer.IndexedNode]
) -> dict[str, int]:
    # Note: the expire sweep may rmdir an emptied repo directory; made again here,
    # in the build's own thread, the window is the time to open the build's file.
    built.parent.mkdir(parents=True, exist_ok=True)
    return codetext.build(tree, built, nodes)


def noreply_login(email: str, domain: str | None) -> str | None:
    """The login in the host's no-reply address, ``<login>@<domain>`` or
    ``<digits>+<login>@<domain>``; ``None`` for any other address."""
    if domain is None:
        return None
    found = re.fullmatch(
        r"(?:\d+\+)?([^@+\s]+)@" + re.escape(domain.lower()), email.strip().lower()
    )
    return found.group(1) if found else None


def match_authors(
    org_id: uuid.UUID,
    log_: Sequence[Commit],
    wanted: dict[str, str],
    people: Sequence[Person],
    plugin_id: str,
    noreply_domain: str | None,
) -> list[NewAuthor]:
    """``wanted`` (identity key → display name) matched to people by the email's hash
    or a no-reply login. The raw email never leaves this function."""
    by_email = {p.identities["email"]: p.id for p in people if "email" in p.identities}
    by_login = {
        p.identities[plugin_id].lower(): p.id
        for p in people
        if plugin_id in p.identities
    }
    matched: dict[str, uuid.UUID] = {}
    for email in {c.author_email for c in log_}:
        ikey = facts.identity_key(str(org_id), email)
        if ikey not in wanted or ikey in matched:
            continue
        digest = hashlib.sha256(email.strip().lower().encode()).hexdigest()
        login = noreply_login(email, noreply_domain)
        person = by_email.get(digest) or (by_login.get(login) if login else None)
        if person is not None:
            matched[ikey] = person
    return [
        NewAuthor(identity_key=k, display_name=name, person_id=matched.get(k))
        for k, name in sorted(wanted.items())
    ]


def records(
    ix: indexer.Index,
    file_attrs: dict[str, facts.FileAttrs],
    author_ids: dict[str, int],
    sha: str,
) -> tuple[list[NewNode], list[NewEdge]]:
    """The index as rows to load, with §6's attrs; ``top_authors`` as ``code_author``
    IDs. JSON never enters the graph (§3): ``text.db`` searches its data models."""
    symbol_attrs = facts.symbol_attrs(ix)
    measured = datetime.now(UTC).isoformat()
    nodes: list[NewNode] = []
    for n in ix.nodes:
        if n.path.endswith(".json"):
            continue
        if n.kind == "file":
            attrs: dict[str, object] = {**file_attrs.get(n.path, {})}
            attrs["top_authors"] = [
                {"author_id": author_ids[a["identity_key"]], "commits": a["commits"]}
                for a in file_attrs.get(n.path, {}).get("top_authors", [])
            ]
            attrs |= {"measured_at": measured, "commit": sha}
        else:
            attrs = {**symbol_attrs.get(n.ref, {}), "commit": sha}
        fields = {f: getattr(n, f) for f in NewNode.model_fields if f != "attrs"}
        nodes.append(NewNode.model_validate(fields | {"attrs": attrs}))
    edges = [
        NewEdge(src=e.src, dst=e.dst, kind=e.kind, heuristic=e.heuristic)  # pyright: ignore[reportArgumentType] - the indexer maps kinds to these four
        for e in ix.edges
    ]
    return nodes, edges


async def index_repo(
    row: ConnectionRow,
    org_id: uuid.UUID,
    ref: str,
    out: Checkout,
    *,
    redis_url: str,
    index_slots: int,
) -> dict[str, JsonValue]:
    """Clone into a scratch directory, index, build and store ``text.db``, read §6's
    history, remove the scratch, then load in one transaction holding the connection's
    row lock. Returns the ``ok`` status with its stats, or ``skipped`` when the repo
    left the scope (or the connection went) first."""
    header = out.auth_header.get_secret_value()
    pid, cid = str(row.project_id), str(row.id)
    scratch = _Scratch()
    try:
        tree = await scratch.step(
            workspace.clone,
            scratch.path,
            clone_url=out.clone_url,
            sha=out.sha,
            auth_header=header,
        )
        async with indexer.slot(redis_url, index_slots):
            ix = await scratch.step(indexer.index, tree)
        # ADR 0018 §3: stored before the load, so the graph never moves to a commit
        # whose text isn't in the bucket; a failed upload fails the sync. Built in the
        # cache, outside the scratch, so the store's rename never crosses a volume.
        scratch.build = built = index_store.build_path(pid, cid, ref)
        text_files = await scratch.step(_build, tree, built, ix.nodes)
        await index_store.store(built, str(row.org_id), pid, cid, ref, out.sha)
        scratch.stored = True
        history = await scratch.step(workspace.history, tree)
        owners = workspace.codeowners(tree, out.owners_paths)
    finally:  # success, failure or cancellation; a second cancel can't skip it
        await asyncio.shield(scratch.remove())
    file_attrs = facts.file_attrs(ix, history, owners, org_id=str(org_id))
    wanted = {
        a["identity_key"]: a["display_name"]
        for attrs in file_attrs.values()
        for a in attrs.get("top_authors", [])
    }
    files = [n for n in ix.nodes if n.kind == "file"]
    async with session_scope() as session:
        # A scope change or a disconnect since the job began wins: it waits on this
        # lock, and the load is skipped if it already ran.
        current = await connections.lock_connection(session, row.project_id, row.id)
        if current is None or not current.enabled or ref not in in_scope(current):
            return {"status": "skipped"}
        people = await profile.list_people(session, org_id)
        authors = match_authors(
            org_id, history, wanted, people, row.plugin_id, out.noreply_domain
        )
        author_ids = await graph.upsert_authors(session, org_id, authors)
        nodes, edges = records(ix, file_attrs, author_ids, out.sha)
        loaded = await graph.load(
            session,
            org_id=org_id,
            project_id=row.project_id,
            connection_id=row.id,
            system=row.plugin_id,
            object_=ref,
            sha=out.sha,
            observed_at=datetime.now(UTC),
            nodes=nodes,
            edges=edges,
        )
    return {
        "status": "ok",
        "files": len(files),
        "lines": sum(n.end_line for n in files),
        "nodes": loaded.nodes,
        "edges": loaded.edges,
        "text_files": dict(text_files),
    }
