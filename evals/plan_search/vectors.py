"""The recorded line items' and the cases' embeddings for the fused run, from the real
``embed`` alias once, then from a cache outside the repo (vectors are never committed).
The cosine ranking here is the in-memory twin of ``plan.nearest``'s pgvector query:
nearest first, ties by ref."""

import asyncio
import hashlib
import json
import math
from collections.abc import Sequence
from pathlib import Path

from core import llm
from core.db.repos.plan import chunk_text
from core.db.rows import PlanGraph, PlanItemRow

CACHE = Path("/tmp/iq-plan-search-embeddings.json")  # noqa: S108 - a local cache only


def item_text(it: PlanItemRow) -> str:
    """The line item's ``chunk.text``, as the sync builds it."""
    return chunk_text(it.module, it.name, it.notes, it.formula)


def _key(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()


def embedded(texts: Sequence[str], cache: Path) -> tuple[dict[str, list[float]], dict]:
    """``text → vector`` for ``texts``, embedding only what the cache lacks; and what
    those calls cost (``llm.Meter``'s fields)."""
    stored: dict[str, list[float]] = (
        json.loads(cache.read_text(encoding="utf-8")) if cache.is_file() else {}
    )
    todo = sorted({t for t in texts if _key(t) not in stored})
    with llm.metered() as meter:
        fresh = asyncio.run(llm.embed(todo)) if todo else []
    stored |= {_key(t): v for t, v in zip(todo, fresh, strict=True)}
    cache.write_text(json.dumps(stored), encoding="utf-8")
    return {t: stored[_key(t)] for t in texts}, vars(meter)


def _cos(a: Sequence[float], b: Sequence[float]) -> float:
    dot = sum(x * y for x, y in zip(a, b, strict=True))
    return dot / (math.hypot(*a) * math.hypot(*b))


def nearest(
    graph: PlanGraph, by_text: dict[str, list[float]], query: str
) -> list[tuple[int, float]]:
    """The line items as ``(node_id, cosine similarity)`` to ``query``, nearest first,
    ties by ref."""
    q = by_text[query]
    scored = [
        (-_cos(q, by_text[item_text(it)]), it.ref, it.node_id) for it in graph.items
    ]
    return [(nid, -neg) for neg, _, nid in sorted(scored)]
