"""One repo's index run removes its scratch directory whichever step fails (ADR 0018
P.3), with no Postgres, Redis or git: each step is faked. The success path and a
cancellation are ``test_sync.py``'s and ``test_sync_reliability.py``'s."""

import tempfile
from collections.abc import AsyncGenerator, Callable
from contextlib import asynccontextmanager
from datetime import UTC, datetime
from pathlib import Path

import pytest
from pydantic import SecretStr

from core import codetext, index_store, indexer, queue, workspace
from core.blobs import BlobError
from core.indexer import Index
from core.integrations import indexing, sync_queue
from core.integrations.tests.test_sync_unit import ORG, anyio_backend, connection
from core.workspace import WorkspaceError
from inceptiq_sdk import Checkout, Provenance

__all__ = ["anyio_backend"]  # a fixture
pytestmark = pytest.mark.anyio


@pytest.mark.parametrize("step", ["clone", "index", "build", "store", "history"])
async def test_a_failed_step_leaves_no_scratch(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, step: str
) -> None:
    """ADR 0018 P.3: the sync's scratch directory goes whichever step fails."""
    scratch = tmp_path / "tmp"
    scratch.mkdir()
    monkeypatch.setattr(tempfile, "tempdir", str(scratch))

    def fake(at: str, result: object) -> Callable[..., object]:
        def run(*args: object, **kwargs: object) -> object:
            del args, kwargs
            if step == at:
                raise WorkspaceError(f"{at} failed")
            return result

        return run

    def clone(dest: Path, **kwargs: object) -> object:
        (dest / "tree" / ".git").mkdir(parents=True)  # what a clone leaves
        return fake("clone", dest / "tree")(**kwargs)

    async def store(*_: object) -> None:
        if step == "store":
            raise BlobError("unavailable")

    @asynccontextmanager
    async def slot(*_: object) -> AsyncGenerator[None]:
        yield

    for owner, name, faked in [
        (workspace, "clone", clone),
        (workspace, "history", fake("history", [])),
        (indexer, "index", fake("index", Index(nodes=[], edges=[]))),
        (indexer, "slot", slot),
        (codetext, "build", fake("build", {})),
        (index_store, "store", store),
    ]:
        monkeypatch.setattr(owner, name, faked)
    out = Checkout(
        clone_url="https://example.com/a/x.git",
        sha="1" * 40,
        auth_header=SecretStr("Authorization: x"),
        owners_paths=[],
        noreply_domain=None,
        provenance=Provenance(
            source_system="toy",
            source_ref="a/x",
            source_version="1" * 40,
            observed_at=datetime.now(UTC),
        ),
    )
    with pytest.raises((WorkspaceError, BlobError)):
        await indexing.index_repo(
            connection(), ORG, "a/x", out, redis_url="redis://unused", index_slots=1
        )
    assert list(scratch.iterdir()) == []


def test_the_index_queue_waits_longer_than_a_stop() -> None:
    """ADR 0018 D1: the queue mustn't give up on a cancelled sync while it still waits
    for git or the indexer, or the job ends before its scratch and status do."""
    assert queue.CANCEL_WAIT_S[sync_queue.QUEUE] > indexing.STOP_S
