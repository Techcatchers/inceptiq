"""The lifecycle (PRD 02 §2, ADR 0004 §3): the table is accepted exactly as written, the
status is the fold of its events, and the fingerprint ignores order."""

import random
from typing import get_args

import pytest
from hypothesis import given
from hypothesis import strategies as st

from core.lifecycle.machine import (
    MAIN,
    SIDE,
    STATUSES,
    TERMINAL,
    Status,
    TransitionError,
    allowed,
    check,
    fingerprint,
    fold,
)

statuses = st.sampled_from(STATUSES)
type Event = tuple[Status | None, Status, str | None]


def test_the_statuses_are_the_prds() -> None:
    assert get_args(Status.__value__) == STATUSES
    assert len(STATUSES) == len(set(STATUSES)) == 21
    assert set(MAIN) == set(STATUSES)


def test_this_slice_drives_its_path() -> None:
    path: list[Status] = [
        "received",
        "understanding",
        "needs_clarification",
        "awaiting_answers",
        "ready_to_explore",
    ]
    starts: list[Status | None] = [None, *path[:-1]]
    events: list[Event] = [(a, b, None) for a, b in zip(starts, path, strict=True)]
    assert fold(events) == "ready_to_explore"
    assert allowed("understanding", "ready_to_explore")
    assert allowed("ready_to_explore", "awaiting_answers")  # a dispute reopens the wait
    assert not allowed("received", "ready_to_explore")


@given(current=statuses, target=statuses)
def test_a_transition_is_allowed_exactly_when_the_table_says(
    current: Status, target: Status
) -> None:
    expected = target in MAIN[current] or (
        target in SIDE and current not in TERMINAL and target != current
    )
    assert allowed(current, target) == expected


@given(steps=st.lists(statuses, min_size=1, max_size=12))
def test_a_random_sequence_folds_exactly_when_every_step_is_allowed(
    steps: list[Status],
) -> None:
    sequence: list[Status] = ["received", *steps]
    starts: list[Status | None] = [None, *sequence[:-1]]
    events: list[Event] = [
        (start, target, "because")
        for start, target in zip(starts, sequence, strict=True)
    ]
    valid = all(allowed(start, target) for start, target, _ in events)
    if valid:
        assert fold(events) == sequence[-1]
    else:
        with pytest.raises(TransitionError):
            fold(events)


def test_a_side_status_needs_a_reason() -> None:
    with pytest.raises(TransitionError, match="needs a reason"):
        check("awaiting_answers", "on_hold", " ")
    check("awaiting_answers", "on_hold", "Waiting on Finance's year end")
    with pytest.raises(TransitionError, match="isn't allowed"):
        check("learned", "reopened", "too late")


def test_a_fold_refuses_a_gap_or_nothing() -> None:
    with pytest.raises(TransitionError, match="starts at"):
        fold([(None, "received", None), ("understanding", "ready_to_explore", None)])
    with pytest.raises(TransitionError, match="no status events"):
        fold([])
    with pytest.raises(TransitionError):
        check(None, "understanding")


@given(
    decisions=st.lists(
        st.tuples(
            st.text(max_size=8),
            st.dictionaries(st.text(max_size=4), st.text(max_size=4), max_size=2),
            st.text(max_size=8),
        ),
        max_size=5,
    ),
    examples=st.lists(
        st.tuples(
            st.text(max_size=8),
            st.dictionaries(st.text(max_size=4), st.integers(), max_size=2),
        ),
        max_size=4,
    ),
    data=st.randoms(),
)
def test_the_fingerprint_ignores_order(
    decisions: list[tuple[str, dict[str, str], str]],
    examples: list[tuple[str, dict[str, int]]],
    data: random.Random,
) -> None:
    shuffled_d, shuffled_e = decisions[:], examples[:]
    data.shuffle(shuffled_d)
    data.shuffle(shuffled_e)
    first = fingerprint(decisions, examples)
    assert first == fingerprint(shuffled_d, shuffled_e)
    assert len(first) == 64


def test_a_changed_decision_changes_the_fingerprint() -> None:
    examples = [("DL-4471", {"amount_cents": 30_000_000})]
    before = fingerprint([("comp.policy.by", {}, "close")], examples)
    after = fingerprint([("comp.policy.by", {}, "booking")], examples)
    assert before != after
