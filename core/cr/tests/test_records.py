"""Where a simulation's records come from (ADR 0012 §3a): generated only, or read from a
connected source per scenario, within one budget, falling back to the generated record
with why on it when a read is refused, finds nothing, or the map didn't hold."""

import json
import uuid

import pytest

from core.agents.protolab import mapping
from core.agents.protolab.schemas import MAX_READ_RECORDS, Frame, StoredRecord
from core.agents.protolab.tests.db_world import TABLES, mapped, ref, rows
from core.agents.protolab.tests.world import frame
from core.cr import records
from core.cr.records import Budget, Connected
from core.integrations.table_read import ReadRefused
from core.logging import captured
from inceptiq_sdk.tables import RowQuery, Rows

pytestmark = pytest.mark.anyio
SOURCE = f"connection:{uuid.UUID(int=7)}"


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


class Reader:
    """A read that gives one answer (rows, or an exception raised) to every query, and
    keeps every query asked."""

    def __init__(self, answer: Rows | Exception) -> None:
        self.answer = answer
        self.asked: list[RowQuery] = []

    async def __call__(self, query: RowQuery) -> Rows:
        self.asked.append(query)
        if isinstance(self.answer, Exception):
            raise self.answer
        return self.answer


def source(reader: Reader) -> Connected:
    return Connected(SOURCE, "Database · erp_demo", TABLES, reader)


def by_scenario(gathered: records.Gathered) -> dict[str, StoredRecord]:
    stored = {r.id: r for r in gathered.records}
    return {s.id: stored[s.record_id] for s in gathered.frame.scenarios}


def test_stored_read_records_fit_the_budget() -> None:
    assert MAX_READ_RECORDS == records.MAX_READ // mapping.ROWS_PER_SCENARIO


def test_the_budget_counts_rows_across_sources() -> None:
    budget = Budget()
    assert budget.take(300) == 300
    assert budget.take(300) == 200
    assert budget.take(1) == 0


async def test_with_no_source_every_record_is_generated() -> None:
    gathered = await records.gather(frame())
    assert gathered.sources == ["generated"]
    assert gathered.frame == frame()
    assert [(r.id, r.source, r.fallback) for r in gathered.records] == [
        ("DL-1", "generated", None),
        ("DL-3", "generated", None),
    ]


async def test_each_scenario_runs_on_a_row_read_with_its_filters() -> None:
    reader = Reader(rows(["2250.00", "0.00"]))
    gathered = await records.gather(mapped(), None, [source(reader)])
    assert len(reader.asked) == 3
    assert [len(q.where) for q in reader.asked] == [0, 1, 1]
    assert all(q.limit == 5 for q in reader.asked)
    got = by_scenario(gathered)
    assert {(r.id, r.source, r.label) for r in got.values()} == {
        ("row:S1", SOURCE, "Database · erp_demo"),
        ("row:S2", SOURCE, "Database · erp_demo"),
        ("row:S3", SOURCE, "Database · erp_demo"),
    }
    assert got["S1"].values == {
        "id": "row:S1",
        "amount_cents": 225000,
        "credits_cents": 0,
    }
    assert gathered.sources == [SOURCE]  # no scenario runs a generated record
    ran = {str(r["id"]) for r in gathered.frame.records}
    assert {"DL-1", "DL-3", "row:S1"} <= ran  # the generated ones stay, unread


async def test_past_the_budget_a_scenario_keeps_its_generated_record(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(records, "MAX_READ", 7)  # 5 for S1, 2 for S2, none for S3
    reader = Reader(rows(["10.00", "0.00"]))
    got = by_scenario(await records.gather(mapped(), None, [source(reader)]))
    assert [q.limit for q in reader.asked] == [5, 2]
    assert (got["S3"].source, got["S3"].fallback) == ("generated", "budget")


@pytest.mark.parametrize(
    ("reason", "asked"),
    [("timeout", 1), ("unreachable", 1), ("auth_refused", 1), ("schema_changed", 3)],
)
async def test_a_refused_read_falls_back_with_its_reason(
    reason: str, asked: int
) -> None:
    reader = Reader(ReadRefused(reason))
    gathered = await records.gather(mapped(), None, [source(reader)])
    got = by_scenario(gathered)
    assert {(r.source, r.fallback) for r in got.values()} == {("generated", reason)}
    assert gathered.sources == ["generated"]
    assert len(reader.asked) == asked  # a source-wide refusal isn't asked again


async def test_an_unexpected_failure_is_unreachable_and_logs_its_kind_only() -> None:
    reader = Reader(ValueError("cell 4321.09 doesn't fit"))
    with captured() as logs:
        got = by_scenario(await records.gather(mapped(), None, [source(reader)]))
    assert {r.fallback for r in got.values()} == {"unreachable"}
    assert len(reader.asked) == 1
    assert [line["event"] for line in logs] == ["simulation.read_failed"]
    assert logs[0]["error"] == {"kind": "ValueError"}
    assert "4321.09" not in json.dumps(logs, default=str)


async def test_scenarios_with_no_filter_run_on_different_rows() -> None:
    reader = Reader(rows(["1.00", "0.00"], ["2.00", "0.00"]))
    unfiltered = mapped(filters={})
    got = by_scenario(await records.gather(unfiltered, None, [source(reader)]))
    assert [got[s].values["amount_cents"] for s in ("S1", "S2", "S3")] == [
        100,
        200,
        100,
    ]


async def test_generated_counts_as_a_source_only_when_a_scenario_runs_one() -> None:
    gathered = await records.gather(
        mapped(), None, [source(Reader(rows(["1.00", "0"])))]
    )
    assert gathered.sources == [SOURCE]


async def test_no_rows_or_none_that_fit_fall_back() -> None:
    empty = by_scenario(await records.gather(mapped(), None, [source(Reader(rows()))]))
    assert empty["S1"].fallback == "no_rows"
    unfit = Reader(rows(["10.001", "0"]))  # not whole cents
    assert (
        by_scenario(await records.gather(mapped(), None, [source(unfit)]))[
            "S2"
        ].fallback
        == "no_rows"
    )


async def test_a_map_that_doesnt_hold_reads_nothing() -> None:
    reader = Reader(rows(["1.00", "0.00"]))
    wrong = mapped(table_map={"amount_cents": ref("gross"), "credits_cents": ref("x")})
    got = by_scenario(await records.gather(wrong, None, [source(reader)]))
    assert reader.asked == []
    assert {r.fallback for r in got.values()} == {"map_refused"}
    unmapped = by_scenario(await records.gather(frame(), None, [source(reader)]))
    assert {r.fallback for r in unmapped.values()} == {"not_mapped"}


async def test_kept_records_are_never_read() -> None:
    kept = StoredRecord(
        id="DL-3",
        source=f"kept:{uuid.UUID(int=1)}",
        values={"id": "DL-3", "amount_cents": 1, "credits_cents": 0},
    )
    reader = Reader(rows(["1.00", "0.00"]))
    got = by_scenario(await records.gather(mapped(), {"DL-3": kept}, [source(reader)]))
    assert len(reader.asked) == 2  # S2 runs the kept record
    assert got["S2"] == kept


async def test_a_read_record_keeps_its_fallbacks_proposed_fields() -> None:
    base = mapped().model_dump(mode="json")
    base["record_schema"]["fields"].append(
        {"name": "region", "type": "str", "proposed": "invoice.region"}
    )
    base["records"][0]["region"] = "North"
    with_proposed = Frame.model_validate(base)
    reader = Reader(rows(["1.00", "0.00"]))
    got = by_scenario(await records.gather(with_proposed, None, [source(reader)]))
    assert got["S1"].values["region"] == "North"
    assert "region" not in got["S2"].values  # DL-3 gave none
