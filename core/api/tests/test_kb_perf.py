"""The Knowledge base's reads against ADR 0017 §7's budget, 300 ms p95 per route, on a
synthetic project of the local data's size: 29k symbols, 4k files, 3.2k line items with
their chunks, 367 modules and about 120k links, one hub called 4k times. Each route is
read ``RUNS`` times over the app's HTTP stack; the p95s are printed with ``-s``.

Run (about 50 s, ``make up`` first): ``uv run pytest -m slow core/api/tests/test_kb_perf.py -s``."""

import statistics
import time
import uuid

import pytest

from core.api.tests.conftest import Api
from core.api.tests.test_kb_api import seed
from core.api.tests.test_sync_route import code_toy
from core.db.testing import Sessions
from core.db.tests.kb_seed import bulk_index, row_counts

__all__ = ["code_toy"]  # a fixture
pytestmark = [
    pytest.mark.anyio,
    pytest.mark.slow,  # needs Postgres too; slow alone keeps it out of `make test-int`
    pytest.mark.usefixtures("code_toy"),
]
RUNS = 40
BUDGET_MS = 300


async def test_every_read_meets_the_300_ms_p95(api: Api, db: Sessions) -> None:
    s = await seed(api, db)
    pid = uuid.UUID(s.pid)
    async with db() as session:
        hub = await bulk_index(session, pid, uuid.UUID(s.cid))
        await session.commit()
        counts = await row_counts(session, pid)
    print("seeded", counts)  # noqa: T201 - the run's evidence
    middle = await s.http.get(
        f"{s.kb}/nodes", params={"kind": "symbol", "limit": 200}, headers=s.ada
    )
    cursor = middle.json()["next_cursor"]
    routes: dict[str, tuple[str, dict[str, str | int]]] = {
        "sources": (f"{s.kb}/sources", {}),
        "nodes": (f"{s.kb}/nodes", {}),
        "nodes?q": (f"{s.kb}/nodes", {"q": "sum(x12"}),
        "nodes?cursor": (f"{s.kb}/nodes", {"kind": "symbol", "cursor": cursor}),
        "nodes?linked_to": (
            f"{s.kb}/nodes",
            {"linked_to": hub, "edge": "calls", "direction": "in"},
        ),
        "node": (f"{s.kb}/nodes/{hub}", {}),
        "neighbours": (f"{s.kb}/nodes/{hub}/neighbours", {}),
        "contracts": (f"{s.kb}/contracts", {}),
        "decisions": ("/api/kb/decisions", {}),
    }
    p95s: dict[str, float] = {}
    for name, (url, params) in routes.items():
        took: list[float] = []
        for _ in range(RUNS):
            start = time.perf_counter()
            got = await s.http.get(url, params=params, headers=s.ada)
            took.append((time.perf_counter() - start) * 1000)
            assert got.status_code == 200, (name, got.text)
        p95s[name] = round(statistics.quantiles(took, n=20)[18], 1)
        print(f"{name}: p50 {statistics.median(took):.1f} ms, p95 {p95s[name]} ms")  # noqa: T201 - the run's evidence
    assert all(p < BUDGET_MS for p in p95s.values()), p95s
