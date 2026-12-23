"""The api and the worker refuse to start without Redis (ADR 0004 §4), and the worker
without the code index's tools (ADR 0005 §7), its runner (ADR 0018 P.4) or its
storage (ADR 0018 §5)."""

import asyncio
import sqlite3
import tempfile
from collections.abc import AsyncGenerator, Callable, Sequence
from contextlib import asynccontextmanager
from pathlib import Path

import pytest
from asgi_lifespan import LifespanManager
from pydantic import ValidationError

from core import index_store, llm, queue
from core.api.auth.tests.support import settings
from core.api.main import create_app
from core.blobs import BlobError, Bucket
from core.integrations import Registry, sync_queue
from core.integrations.conftest import edit_toy, toy_entry_point
from core.logging import captured
from core.redis import RedisUnavailableError
from core.settings import Settings
from core.worker import main
from core.worker.main import (
    INDEX_JOBS,
    JOBS,
    check_index,
    check_tools,
    enabled,
    run,
)

__all__ = ["edit_toy", "toy_entry_point"]  # fixtures
pytestmark = pytest.mark.anyio


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


@pytest.fixture(autouse=True)
def tools(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """git and codegraph on the PATH, unless a test says."""
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    for tool in ("git", "codegraph"):
        (bin_dir / tool).write_text("#!/bin/sh\n")
        (bin_dir / tool).chmod(0o755)
    monkeypatch.setenv("PATH", str(bin_dir))
    return tmp_path


def test_the_tools_pass() -> None:
    check_tools()
    assert INDEX_JOBS == sync_queue.INDEX_JOBS
    assert not set(INDEX_JOBS) & set(JOBS)


@pytest.mark.parametrize("tool", ["git", "codegraph"])
def test_a_missing_tool_stops_the_worker(tools: Path, tool: str) -> None:
    (tools / "bin" / tool).unlink()
    with pytest.raises(RuntimeError, match=f"{tool} is not on the PATH"):
        check_tools()


def test_no_fts5_stops_the_worker(monkeypatch: pytest.MonkeyPatch) -> None:
    class NoFts5:
        def __init__(self, _: str) -> None:
            pass

        def close(self) -> None:
            pass

        def execute(self, _: str) -> None:
            raise sqlite3.OperationalError("no such module: fts5")

    monkeypatch.setattr(main.sqlite3, "connect", NoFts5)
    with pytest.raises(RuntimeError, match="FTS5"):
        check_tools()


class _Bucket:
    """``blobs.Bucket`` at boot: ``check`` raises ``fails`` when set."""

    fails: BlobError | None = None
    bundled: bool | None = None

    def __init__(self, name: str, *, bundled: bool) -> None:
        del name
        type(self).bundled = bundled

    def check(self) -> None:
        if self.fails:
            raise self.fails


@pytest.fixture
def cache(
    tmp_path_factory: pytest.TempPathFactory, monkeypatch: pytest.MonkeyPatch
) -> Path:
    """ADR 0018 §5: a bucket and a cache, the bucket faked, and a temporary directory
    apart from the cache (pytest's own sits above both)."""
    held = tmp_path_factory.mktemp("index-cache")
    monkeypatch.setattr(tempfile, "tempdir", str(tmp_path_factory.mktemp("tmp")))
    monkeypatch.setenv("IQ_INDEX_BUCKET", "iq-index")
    monkeypatch.setenv("IQ_INDEX_CACHE_DIR", str(held))
    monkeypatch.setattr(main.blobs, "Bucket", _Bucket)
    monkeypatch.setattr(_Bucket, "fails", None)
    monkeypatch.setattr(_Bucket, "bundled", None)
    return held


def test_the_index_storage_passes_and_is_configured(cache: Path) -> None:
    check_index(Settings())
    assert index_store.cache_dir() == cache


@pytest.mark.parametrize(
    ("environment", "runner", "refused"),
    [
        ("production", None, "IQ_INDEX_RUNNER is required outside development"),
        (
            "production",
            "job",
            r"IQ_INDEX_RUNNER=job isn't built yet \(ADR 0018 phase 3\)",
        ),
        ("development", "job", "isn't built yet"),
        ("development", None, None),  # unset in development is local
        ("development", "local", None),
        ("production", "local", None),
    ],
)
def test_the_runner_is_local_or_the_worker_stops(
    cache: Path,
    monkeypatch: pytest.MonkeyPatch,
    environment: str,
    runner: str | None,
    refused: str | None,
) -> None:
    """ADR 0018 P.4: unset outside development, or ``job`` anywhere, stops the worker
    before the bucket is asked."""
    monkeypatch.setenv("ENVIRONMENT", environment)
    if runner:
        monkeypatch.setenv("IQ_INDEX_RUNNER", runner)
    if refused is None:
        check_index(Settings())
        assert index_store.cache_dir() == cache
        return
    monkeypatch.setattr(_Bucket, "fails", BlobError("unavailable"))  # never reached
    with pytest.raises(RuntimeError, match=refused):
        check_index(Settings())


def test_an_unknown_runner_fails_at_boot(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("IQ_INDEX_RUNNER", "remote")
    with pytest.raises(ValidationError, match="index_runner"):
        Settings()


@pytest.mark.parametrize("where", ["same", "cache_inside", "tmp_inside"])
def test_a_cache_overlapping_the_temporary_directory_stops_the_worker(
    cache: Path, monkeypatch: pytest.MonkeyPatch, where: str
) -> None:
    """ADR 0018 D3: the cache's sweeps must never reach a sync's scratch."""
    if where == "same":
        monkeypatch.setattr(tempfile, "tempdir", str(cache))
    elif where == "cache_inside":
        (cache / "tmp").mkdir()
        monkeypatch.setattr(tempfile, "tempdir", str(cache / "tmp"))
    else:
        inner = Path(tempfile.gettempdir()) / "index-cache"
        inner.mkdir()
        monkeypatch.setenv("IQ_INDEX_CACHE_DIR", str(inner))
    with pytest.raises(RuntimeError, match="apart from the temporary directory"):
        check_index(Settings())


@pytest.mark.parametrize("unset", ["IQ_INDEX_BUCKET", "IQ_INDEX_CACHE_DIR"])
def test_no_bucket_or_no_cache_stops_the_worker(
    cache: Path, monkeypatch: pytest.MonkeyPatch, unset: str
) -> None:
    del cache
    monkeypatch.delenv(unset)
    with pytest.raises(RuntimeError, match=f"{unset} is required"):
        check_index(Settings())


def test_a_bucket_that_cant_be_used_stops_the_worker(
    cache: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    del cache
    missing = BlobError("unavailable", "the bucket doesn't exist")
    monkeypatch.setattr(_Bucket, "fails", missing)
    with pytest.raises(RuntimeError, match="the bucket doesn't exist") as caught:
        check_index(Settings())
    assert "iq-index" not in str(caught.value)


def test_the_storage_emulator_outside_development_stops_the_worker(
    cache: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    del cache
    monkeypatch.setattr(main.blobs, "Bucket", Bucket)  # the real one refuses first
    monkeypatch.setenv("STORAGE_EMULATOR_HOST", "http://127.0.0.1:1")
    monkeypatch.setenv("ENVIRONMENT", "production")
    monkeypatch.setenv("IQ_INDEX_RUNNER", "local")  # past the runner's refusal
    with pytest.raises(RuntimeError, match="outside ENVIRONMENT=development"):
        check_index(Settings())


def test_a_one_server_install_may_keep_the_index_in_the_bundled_store(
    cache: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    del cache
    monkeypatch.setenv("ENVIRONMENT", "production")
    monkeypatch.setenv("IQ_INDEX_RUNNER", "local")
    check_index(Settings())
    assert _Bucket.bundled is False
    monkeypatch.setenv("IQ_INDEX_BUNDLED_STORE", "true")
    with pytest.raises(RuntimeError, match="needs STORAGE_EMULATOR_HOST"):
        check_index(Settings())
    monkeypatch.setenv("STORAGE_EMULATOR_HOST", "http://store:4443")
    check_index(Settings())
    assert _Bucket.bundled is True


@pytest.fixture
def no_redis_url(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("REDIS_URL")


@pytest.mark.usefixtures("no_redis_url")
async def test_the_api_does_not_start_without_redis_url() -> None:
    with pytest.raises(ValidationError, match="redis_url"):
        async with LifespanManager(create_app(settings())):
            pass


@pytest.mark.usefixtures("no_redis_url")
async def test_the_worker_does_not_start_without_redis_url() -> None:
    with pytest.raises(ValidationError, match="redis_url"):
        await run(asyncio.Event())


@pytest.mark.integration  # the real queue connect, which unit tests stub
async def test_the_worker_does_not_start_when_redis_is_unreachable(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("REDIS_URL", "redis://127.0.0.1:1/0")
    with pytest.raises(RedisUnavailableError):
        await run(asyncio.Event())


def test_worker_concurrency_defaults_to_4_and_is_at_least_1(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    assert Settings().worker_concurrency == 4
    monkeypatch.setenv("IQ_WORKER_CONCURRENCY", "2")
    assert Settings().worker_concurrency == 2
    monkeypatch.setenv("IQ_WORKER_CONCURRENCY", "0")
    with pytest.raises(ValidationError, match="worker_concurrency"):
        Settings()


async def test_the_worker_runs_every_queue_at_its_concurrency(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    seen: dict[str, tuple[int, object, object]] = {}

    @asynccontextmanager
    async def worker(
        jobs: Sequence[queue.Job],
        *,
        queue: queue.QueueName = "inceptiq",
        startup: queue.Startup | None = None,
        concurrency: int = 1,
        cron: Sequence[tuple[queue.Job, str]] = (),
    ) -> AsyncGenerator[None]:
        lists = {
            "index": INDEX_JOBS,
            "tickets": sync_queue.TICKET_JOBS,
            "trial": [main.prototype.try_job],
        }
        assert list(jobs) == lists.get(queue, JOBS)
        seen[queue] = (concurrency, startup, list(cron))
        yield

    monkeypatch.setenv("IQ_WORKER_CONCURRENCY", "3")
    monkeypatch.setenv("IQ_INDEX_CONCURRENCY", "1")
    monkeypatch.setattr(main.queue, "worker", worker)
    stop = asyncio.Event()
    stop.set()
    await run(stop)
    assert seen == {
        "inceptiq": (3, main.recover, [(main.recover, main.RECOVER_CRON)]),
        "index": (1, None, []),  # the re-enqueue and the cron run on one worker only
        "tickets": (2, None, [(sync_queue.tick, "* * * * * */30")]),
        "trial": (2, None, []),  # Try your own (ADR 0012 §9)
    }


def test_the_tools_are_checked_only_with_a_code_plugin_on(
    toy_entry_point: object, edit_toy: Callable[[str, str, str], None]
) -> None:
    del toy_entry_point
    env = {"IQ_PLUGIN_TOY_API_KEY": "k"}
    edit_toy("inceptiq-plugin.toml", 'category = "crm"', 'category = "code"')
    assert enabled(Registry.load(["toy"], env), "code")
    assert not enabled(Registry.load([], env), "code")  # installed, not enabled


async def test_embeddings_on_with_a_planning_plugin_check_the_models_at_boot(
    toy_entry_point: object,
    edit_toy: Callable[[str, str, str], None],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """IQ_PLAN_EMBEDDINGS (on by default): an unset variable of the ``embed`` alias
    stops the worker at boot rather than failing every model's sync later."""
    del toy_entry_point
    edit_toy("inceptiq-plugin.toml", 'category = "crm"', 'category = "planning"')
    monkeypatch.setenv("IQ_PLUGIN_TOY_API_KEY", "k")
    monkeypatch.setenv("IQ_PLUGINS_ENABLED", "toy")
    monkeypatch.setenv("GEMINI_API_KEY", "")
    with pytest.raises(llm.ModelConfigError, match=r"'embed'.*GEMINI_API_KEY"):
        await run(asyncio.Event())


async def test_a_code_plugin_checks_the_linkers_model_at_boot(
    toy_entry_point: object,
    edit_toy: Callable[[str, str, str], None],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """ADR 0016 §4: LOGIQ's Linker maps every CR's code, so an unset variable of its
    alias stops the worker at boot, not the first explore."""
    del toy_entry_point
    edit_toy("inceptiq-plugin.toml", 'category = "crm"', 'category = "code"')
    monkeypatch.setenv("IQ_PLUGIN_TOY_API_KEY", "k")
    monkeypatch.setenv("IQ_PLUGINS_ENABLED", "toy")
    monkeypatch.setenv("GEMINI_API_KEY", "")
    with pytest.raises(llm.ModelConfigError, match=r"'fast'.*GEMINI_API_KEY"):
        await run(asyncio.Event())


async def test_a_planning_plugin_alone_checks_the_linkers_model_at_boot(
    toy_entry_point: object,
    edit_toy: Callable[[str, str, str], None],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """ADR 0016 §7 P3: the Linker reads the planning models too, so a planning-only
    worker with the ``fast`` alias's variable unset stops at boot (embeddings off,
    so ``embed`` isn't what stops it)."""
    del toy_entry_point
    edit_toy("inceptiq-plugin.toml", 'category = "crm"', 'category = "planning"')
    monkeypatch.setenv("IQ_PLUGIN_TOY_API_KEY", "k")
    monkeypatch.setenv("IQ_PLUGINS_ENABLED", "toy")
    monkeypatch.setenv("IQ_PLAN_EMBEDDINGS", "false")
    monkeypatch.setenv("GEMINI_API_KEY", "")
    with pytest.raises(llm.ModelConfigError, match=r"'fast'.*GEMINI_API_KEY"):
        await run(asyncio.Event())


async def test_with_code_and_planning_off_the_linkers_model_is_not_checked(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    @asynccontextmanager
    async def worker(*args: object, **kwargs: object) -> AsyncGenerator[None]:
        yield

    checked: list[str] = []
    monkeypatch.setattr(main.llm, "check_alias", checked.append)
    monkeypatch.setattr(main.queue, "worker", worker)
    stop = asyncio.Event()
    stop.set()
    await run(stop)  # boots
    assert main.linker.LINKER.model not in checked


async def test_without_a_code_plugin_the_worker_boots_without_its_tools(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    @asynccontextmanager
    async def worker(*args: object, **kwargs: object) -> AsyncGenerator[None]:
        yield

    monkeypatch.setenv("PATH", "")  # no git, no codegraph
    monkeypatch.setattr(main.queue, "worker", worker)
    stop = asyncio.Event()
    stop.set()
    await run(stop)


async def test_recover_runs_every_half_and_raises_the_first_failure(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    order: list[str] = []

    async def simulations() -> None:
        order.append("simulations")

    async def runs() -> None:
        order.append("runs")
        msg = "postgres away"
        raise ConnectionError(msg)

    async def syncs() -> None:
        order.append("syncs")

    monkeypatch.setattr(main.intake, "recover", runs)
    monkeypatch.setattr(sync_queue, "recover", syncs)
    monkeypatch.setattr(main.prototype, "recover", simulations)
    with captured() as lines, pytest.raises(ConnectionError):
        await main.recover()
    assert order == ["runs", "syncs", "simulations"]
    assert [(x["event"], x["error"], x["attrs"]) for x in lines] == [
        ("worker.recover", {"kind": "ConnectionError"}, {"half": "cr"})
    ]


async def test_a_missing_model_variable_stops_the_worker_and_the_api_at_boot(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """An alias's variable unset (``GEMINI_API_KEY``) stops both processes at
    boot, named, rather than failing an agent's run later; a bad effort is
    ``test_llm``'s."""
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    llm.router.cache_clear()
    try:
        with pytest.raises(llm.ModelConfigError, match="GEMINI_API_KEY"):
            await run(asyncio.Event())
        with pytest.raises(llm.ModelConfigError, match="GEMINI_API_KEY"):
            async with LifespanManager(create_app(settings())):
                pass
    finally:
        llm.router.cache_clear()


async def test_a_code_plugin_without_a_sandbox_url_stops_the_worker(
    toy_entry_point: object,
    edit_toy: Callable[[str, str, str], None],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """ADR 0012 §2, rule 7: PROTOLAB could read a system's logic and run code for it,
    so no IQ_SANDBOX_URL stops the worker at boot, not on the first simulation."""
    del toy_entry_point
    edit_toy("inceptiq-plugin.toml", 'category = "crm"', 'category = "code"')
    monkeypatch.setenv("IQ_PLUGIN_TOY_API_KEY", "k")
    monkeypatch.setenv("IQ_PLUGINS_ENABLED", "toy")
    monkeypatch.delenv("IQ_SANDBOX_URL", raising=False)
    with pytest.raises(RuntimeError, match="IQ_SANDBOX_URL"):
        await run(asyncio.Event())
