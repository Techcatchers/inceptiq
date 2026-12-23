import hashlib
from datetime import UTC, datetime

import pytest
from hypothesis import given
from hypothesis import strategies as st
from pydantic import ValidationError

from inceptiq_sdk import (
    Batch,
    EdgeKind,
    Fact,
    Node,
    NodeRef,
    ProbeResult,
    Provenance,
    Snapshot,
    Value,
)

SEEN = Provenance(
    source_system="toy",
    source_ref="DL-4471",
    source_version="v7",
    observed_at=datetime(2026, 11, 10, 9, tzinfo=UTC),
)


def test_provenance_needs_an_aware_time_and_non_empty_fields() -> None:
    with pytest.raises(ValidationError, match="timezone"):
        Provenance.model_validate(
            SEEN.model_dump() | {"observed_at": datetime(2026, 11, 10, 9)}  # noqa: DTZ001
        )
    with pytest.raises(ValidationError):
        Provenance.model_validate(SEEN.model_dump() | {"source_version": ""})


def test_records_are_frozen_and_reject_unknown_fields() -> None:
    node = Node(kind="deal", ref="DL-4471", name="DL-4471", provenance=SEEN)
    with pytest.raises(ValidationError, match="frozen"):
        node.ref = "DL-1"
    with pytest.raises(ValidationError, match="Extra inputs"):
        Node.model_validate(node.model_dump() | {"project_id": "comp-fy27"})


def test_edge_kinds_are_a_closed_set() -> None:
    assert EdgeKind("imports_into") is EdgeKind.IMPORTS_INTO
    with pytest.raises(ValueError, match="mentions"):
        EdgeKind("mentions")


def test_an_empty_batch_is_valid() -> None:
    assert Batch() == Batch(nodes=[], edges=[], facts=[], snapshots=[])


@given(st.binary())
def test_snapshot_content_survives_json_and_is_hashed(content: bytes) -> None:
    snapshot = Snapshot(
        object="export", media_type="text/csv", content=content, provenance=SEEN
    )
    assert snapshot.sha256 == hashlib.sha256(content).hexdigest()
    assert Snapshot.model_validate_json(snapshot.model_dump_json()) == snapshot
    assert Snapshot.model_validate(snapshot.model_dump()) == snapshot


def test_a_snapshot_whose_content_changed_fails_its_checksum() -> None:
    snapshot = Snapshot(
        object="export", media_type="text/csv", content=b"a,b\n", provenance=SEEN
    )
    tampered = snapshot.model_dump() | {"content": b"a,c\n"}
    with pytest.raises(ValidationError, match="sha256 doesn't match content"):
        Snapshot.model_validate(tampered)
    batch = Batch(snapshots=[snapshot]).model_dump_json()
    with pytest.raises(ValidationError, match="sha256 doesn't match content"):
        Batch.model_validate_json(batch.replace(snapshot.sha256, "0" * 64))


def no_floats() -> st.SearchStrategy[Value]:
    leaves = st.one_of(st.integers(), st.text(), st.booleans(), st.none())
    return st.recursive(
        leaves,
        lambda inner: st.lists(inner) | st.dictionaries(st.text(), inner),
        max_leaves=10,
    )


def with_a_float() -> st.SearchStrategy[object]:
    """JSON with at least one float leaf, at any depth."""
    return st.recursive(
        st.floats(),
        lambda inner: (
            st.lists(inner, min_size=1) | st.dictionaries(st.text(), inner, min_size=1)
        ),
        max_leaves=10,
    )


@given(no_floats())
def test_fact_values_keep_json_without_floats(value: Value) -> None:
    deal = NodeRef(system="toy", ref="DL-4471")
    fact = Fact(node=deal, predicate="amount_cents", value=value, provenance=SEEN)
    assert fact.value == value
    assert Fact.model_validate_json(fact.model_dump_json()) == fact


@given(with_a_float())
def test_fact_values_reject_a_float_at_any_depth(value: object) -> None:
    with pytest.raises(ValidationError):
        Fact.model_validate(
            {
                "node": {"system": "toy", "ref": "DL-4471"},
                "predicate": "rate",
                "value": value,
                "provenance": SEEN,
            }
        )


@given(st.floats())
def test_probe_outputs_reject_floats_so_money_stays_in_cents(value: float) -> None:
    with pytest.raises(ValidationError):
        ProbeResult.model_validate(
            {"input": {}, "output": {"payout_cents": value}, "provenance": SEEN}
        )


@given(st.one_of(st.integers(), st.text(), st.booleans(), st.none()))
def test_probe_outputs_keep_ints_strings_and_bools_exactly(
    value: int | str | bool | None,
) -> None:
    result = ProbeResult(input={}, output={"v": value}, provenance=SEEN)
    assert result.output["v"] == value
    assert type(result.output["v"]) is type(value)
