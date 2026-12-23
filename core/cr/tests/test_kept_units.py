"""Kept records and the basis (ADR 0012 §4), pure: the example ID is stable, a record
is checked against the record schema, a frame takes the kept records in place of
earlier ones, the basis ignores kept rows, and only a same-basis simulation at another
fingerprint is re-run with no model."""

import uuid

import pytest

from core.agents.protolab.schemas import Record
from core.agents.protolab.tests.world import frame
from core.cr import kept
from core.cr.bundle import KEPT
from core.cr.prototype.reuse import reusable
from core.cr.prototype.store import basis_of
from core.cr.tests.fixture import EXAMPLE, bundle, event
from core.cr.tests.simulation_factory import simulation_row
from core.db.cr_rows import ExampleRow

PERSON = uuid.UUID(int=7)
RECORD: Record = {"amount_cents": 5_000_000, "credits_cents": 1_000_000}


def _kept(record: Record | None = None) -> kept.Kept:
    return kept.Kept(
        id=kept.example_id("CR-1042", record or RECORD),
        values=record or RECORD,
        kind="boundary",
        title="Credits a fifth of the deal",
        person=PERSON,
    )


def test_the_example_id_is_the_record_whatever_its_order_or_id() -> None:
    a = kept.example_id("CR-1042", RECORD)
    b = kept.example_id("CR-1042", {"id": "DL-3", **dict(reversed(RECORD.items()))})
    assert a == b
    assert a.startswith("kept:CR-1042:")
    assert kept.example_id("CR-1043", RECORD) != a  # per CR


def test_a_record_is_checked_against_the_schema() -> None:
    f = frame()
    assert kept.problems(f, {"id": "x", **RECORD}) == []
    assert kept.problems(f, {"amount_cents": 1}) == ["credits_cents is missing"]
    assert kept.problems(f, {**RECORD, "amount_cents": "lots"}) == [
        "amount_cents isn't a valid int"
    ]
    assert kept.problems(f, {**RECORD, "rep": "x"}) == ["rep isn't in the schema"]


def test_with_kept_replaces_earlier_keeps_and_the_models_copies() -> None:
    k = _kept()
    f = kept.with_kept(frame(), [k], drop=["DL-3"])
    assert [r["id"] for r in f.records or []] == ["DL-1", k.record_id]
    assert [s.id for s in f.scenarios] == ["S1", "S3", k.record_id]  # S2 read DL-3
    added = f.scenarios[-1]
    assert (added.kind, added.title, added.exercises) == ("boundary", k.title, [])
    again = kept.with_kept(f, [k])
    assert [s.id for s in again.scenarios] == [s.id for s in f.scenarios]
    assert k.stored().source == f"kept:{PERSON}"


def test_from_bundle_reads_who_kept_it_and_as_what() -> None:
    k = _kept()
    row = ExampleRow(
        id=k.id,
        project_id=EXAMPLE.project_id,
        kind=KEPT,
        title=k.title,
        inputs=RECORD,  # pyright: ignore[reportArgumentType] - JSON
        readings=[],
        exercises=[],
        source="kept:SIM-0001",
        cr_id="CR-1042",
    )
    data = {"example_id": k.id, "simulation_id": "SIM-0001", "kind": "boundary"}
    keeps = event(90, kept.KEPT_EVENT, f"person:{PERSON}", data=data)
    assert kept.from_bundle(bundle(examples=[EXAMPLE, row], events=[keeps])) == [k]
    with pytest.raises(LookupError):
        kept.from_bundle(bundle(examples=[row], events=[]))


def test_the_basis_ignores_kept_rows() -> None:
    row = EXAMPLE.model_copy(update={"id": "kept:x", "kind": KEPT, "cr_id": "CR-1042"})
    assert basis_of(bundle(examples=[EXAMPLE, row])) == basis_of(bundle())


def test_only_a_same_basis_ok_run_at_another_fingerprint_is_reused() -> None:
    prior = simulation_row(fingerprint="a" * 64, basis="b" * 64)
    assert reusable(prior, "c" * 64, "b" * 64)
    assert not reusable(prior, "a" * 64, "b" * 64)  # Run again: a full run
    assert not reusable(prior, "c" * 64, "d" * 64)  # a decision changed
    assert not reusable(None, "c" * 64, "b" * 64)
    failed = simulation_row(fingerprint="a" * 64, basis="b" * 64, outcome="error")
    assert not reusable(failed, "c" * 64, "b" * 64)
