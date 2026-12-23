"""Recall@k and function matching."""

from hypothesis import given
from hypothesis import strategies as st

from evals.code_index.metrics import func_matches, func_recall_at_k, mean, recall_at_k


def test_recall_at_k() -> None:
    assert recall_at_k(["a", "b", "c"], ["c", "d"], 3) == 0.5
    assert recall_at_k(["a", "b", "c"], ["c"], 2) == 0.0
    assert recall_at_k(["a"], [], 10) is None


@given(
    st.lists(st.text(max_size=3)),
    st.lists(st.text(max_size=3), min_size=1),
    st.integers(0, 30),
)
def test_recall_is_a_share_and_grows_with_k(
    ranked: list[str], gold: list[str], k: int
) -> None:
    r = recall_at_k(ranked, gold, k)
    assert r is not None
    assert 0.0 <= r <= 1.0
    assert r <= (recall_at_k(ranked, gold, k + 1) or 0.0)


GOLD = {"path": "a.py", "name": "credit", "start": 10, "end": 20}


def test_func_matches_on_path_name_and_overlap() -> None:
    assert func_matches({"path": "a.py", "name": "credit", "start": 9, "end": 10}, GOLD)
    assert not func_matches(
        {"path": "a.py", "name": "credit", "start": 21, "end": 30}, GOLD
    )
    assert not func_matches(
        {"path": "b.py", "name": "credit", "start": 10, "end": 20}, GOLD
    )
    assert not func_matches(
        {"path": "a.py", "name": "debit", "start": 10, "end": 20}, GOLD
    )


def test_func_recall_at_k_counts_each_gold_once() -> None:
    pred = {"path": "a.py", "name": "credit", "start": 10, "end": 20}
    other = {"path": "a.py", "name": "x", "start": 1, "end": 2}
    assert func_recall_at_k([other, pred, pred], [GOLD], 1) == 0.0
    assert func_recall_at_k([other, pred, pred], [GOLD], 2) == 1.0
    assert func_recall_at_k([pred], [], 20) is None


def test_mean_skips_none() -> None:
    assert mean([1.0, None, 0.0]) == 0.5
    assert mean([None]) is None
