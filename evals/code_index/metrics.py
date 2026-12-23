"""Scoring: file recall@10 and function recall@20 (PRD 08 §2, E4)."""

from collections.abc import Sequence


def recall_at_k(ranked: Sequence[str], gold: Sequence[str], k: int) -> float | None:
    """Share of `gold` in the first `k` of `ranked`; None when there is no gold."""
    want = set(gold)
    if not want:
        return None
    return len(want & set(ranked[:k])) / len(want)


def func_matches(pred: dict, gold: dict) -> bool:
    """Same file, same bare name, overlapping lines: robust to each indexer's qualname style."""
    return (
        pred["path"] == gold["path"]
        and pred["name"] == gold["name"]
        and pred["start"] <= gold["end"]
        and gold["start"] <= pred["end"]
    )


def func_recall_at_k(
    ranked: Sequence[dict], gold: Sequence[dict], k: int
) -> float | None:
    if not gold:
        return None
    top = ranked[:k]
    return sum(any(func_matches(p, g) for p in top) for g in gold) / len(gold)


def mean(values: Sequence[float | None]) -> float | None:
    vals = [v for v in values if v is not None]
    return sum(vals) / len(vals) if vals else None
