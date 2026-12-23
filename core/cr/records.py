"""Where a simulation's records come from (ADR 0012 §3a): one ``RecordSource`` seam.

The frame always writes its own records (at most 40): each scenario's, or its fallback.
A **read source** replaces a scenario's record with a row it read: today the connected
database (``Connected``); the planning model's cells join later, as a second source.
Sources are read in the order given, the more relevant first (code ranks them; one
source today), against one ``Budget`` of ``MAX_READ`` rows in all. A scenario no source
returned a row for keeps its generated record, with why on it (``fallback``) and in the
simulation's log. Kept records (§4) are always in, never read, outside the budget.

Records are untrusted input either way, stored on the simulation as run (rows included,
for replay), never logged, and never written as ``example`` rows. Rows never reach a
model: the frame saw only the tables, and a Logic prompt drops read records.
"""

from collections.abc import Awaitable, Callable, Mapping, Sequence
from dataclasses import dataclass
from typing import Protocol

from core.agents.protolab import mapping
from core.agents.protolab.schemas import Frame, Record, Scenario, StoredRecord
from core.integrations.table_read import ReadRefused
from core.integrations.table_sync import StoredTable
from core.logging import get_logger
from inceptiq_sdk.tables import RowQuery, Rows

MAX_READ = 500
"""Rows read from every connected source together, for one simulation."""
GENERATED = "generated"
SOURCE_WIDE = frozenset({"timeout", "unreachable", "auth_refused", "not_in_scope"})
"""Refusals that hold for the whole source: it isn't asked for another scenario.
Note: reads run one after another; concurrent under a small semaphore if a healthy
source's 40 reads ever take too long."""
log = get_logger("core.cr.records")
type Reader = Callable[[RowQuery], Awaitable[Rows]]
"""One read: ``table_read.read_rows`` bound to the project (the job), or the eval's."""


class Budget:
    """The ``MAX_READ`` rows a simulation may read, across every source. Note: a
    read counts the rows it asked for, not the fewer it may get."""

    def __init__(self, limit: int = MAX_READ) -> None:
        self.left = limit

    def take(self, wanted: int) -> int:
        """How many of ``wanted`` rows may still be read; they're counted as read."""
        granted = max(min(wanted, self.left), 0)
        self.left -= granted
        return granted


class UnreadError(Exception):
    """A source returned no usable row for a scenario, with a fixed ``reason``."""

    def __init__(self, reason: str) -> None:
        super().__init__(reason)
        self.reason = reason


class RecordSource(Protocol):
    """A read source: ``connection:<id>``, its display label, whether the frame's map
    for it holds, and a scenario's record read from it."""

    @property
    def name(self) -> str: ...

    @property
    def label(self) -> str: ...

    def problems(self, frame: Frame) -> list[str]: ...

    async def read(
        self, frame: Frame, scenario: Scenario, base: Record, budget: Budget
    ) -> Record:
        """Raises ``UnreadError``."""
        ...


@dataclass(frozen=True)
class Connected:
    """A connected database (§3a): the frame's ``record_query`` as one ``RowQuery`` per
    scenario, checked against the tables the frame was sent, read through ``reader``,
    the first fitting row converted by code (``mapping``)."""

    name: str
    label: str
    tables: Mapping[str, StoredTable]
    reader: Reader

    def problems(self, frame: Frame) -> list[str]:
        return mapping.map_problems(frame, self.tables)

    async def read(
        self, frame: Frame, scenario: Scenario, base: Record, budget: Budget
    ) -> Record:
        query = frame.record_query
        assert query is not None  # noqa: S101 - gather reads a mapped frame only
        granted = budget.take(mapping.ROWS_PER_SCENARIO)
        if not granted:
            raise UnreadError("budget")
        filters = query.filters.get(scenario.id, [])
        built = mapping.row_query(query, filters, self.tables, granted)
        try:
            rows = await self.reader(built)
        except ReadRefused as refused:
            raise UnreadError(refused.reason) from None
        except Exception as error:  # noqa: BLE001 - never CancelledError; kind only
            # A message may quote a cell (a pydantic error on a row): never logged.
            log.warning("simulation.read_failed", error={"kind": type(error).__name__})
            raise UnreadError("unreachable") from None
        unfiltered = [s.id for s in frame.scenarios if not query.filters.get(s.id)]
        skip = 0 if filters else unfiltered.index(scenario.id)
        record = mapping.to_record(frame, scenario.id, rows, base, self.tables, skip)
        if record is None:
            raise UnreadError("no_rows")
        return record


@dataclass(frozen=True)
class Gathered:
    frame: Frame
    """The frame as run: each read scenario names its read record, which it holds."""
    records: list[StoredRecord]
    sources: list[str]
    """The sources used, the read ones first, for ``record_source``."""


def generated(
    frame: Frame, kept: Mapping[str, StoredRecord] | None = None
) -> list[StoredRecord]:
    """The frame's records, each labelled "Generated by PROTOLAB", or, when ``kept``
    names its ID, the kept record as stored (``kept:<person id>``, "Added by
    <person>", with its ``example_id``)."""
    mine = kept or {}
    return [
        mine.get(
            str(r["id"]),
            StoredRecord(id=str(r["id"]), source=GENERATED, values=dict(r)),
        )
        for r in frame.records
    ]


async def _read(
    frame: Frame, scenario: Scenario, base: Record, live: Sequence[RecordSource],
    budget: Budget, down: dict[str, str],
) -> StoredRecord | str:  # fmt: skip
    """The scenario's record from the first source with a usable row, or why none. A
    source refused for a source-wide reason is ``down``: not asked again, and every
    later scenario gets that reason."""
    why = "not_mapped"
    for source in live:
        if source.name in down:
            why = down[source.name]
            continue
        try:
            record = await source.read(frame, scenario, base, budget)
        except UnreadError as unread:
            why = unread.reason
            if why in SOURCE_WIDE:
                down[source.name] = why
            continue
        return StoredRecord(
            id=str(record["id"]), source=source.name, label=source.label, values=record
        )
    return why


async def gather(
    frame: Frame,
    kept: Mapping[str, StoredRecord] | None = None,
    sources: Sequence[RecordSource] = (),
) -> Gathered:
    """Every scenario's record: read from ``sources`` (ranked) where the frame mapped
    them and a row came back, else its generated one, with why on it. ``kept`` maps a
    kept record's ID to it as stored (§4): always in, never read, never counted."""
    mine = kept or {}
    made = {r.id: r for r in generated(frame, kept)}
    by_id = {str(r["id"]): r for r in frame.records}
    proposed = {f.name for f in frame.record_schema.fields if f.proposed}
    mapped = frame.record_query is not None
    live = [s for s in sources if mapped and not s.problems(frame)]
    refused = "map_refused" if mapped else "not_mapped"
    budget, read, scenarios = Budget(MAX_READ), list[StoredRecord](), list[Scenario]()
    down: dict[str, str] = {}
    for s in frame.scenarios:
        if not sources or s.record_id in mine:
            scenarios.append(s)
            continue
        own = by_id[s.record_id]
        base = {k: v for k, v in own.items() if k in proposed}
        got = await _read(frame, s, base, live, budget, down) if live else refused
        if isinstance(got, StoredRecord):
            read.append(got)
            scenarios.append(s.model_copy(update={"record_id": got.id}))
            continue
        scenarios.append(s)
        stored = made[s.record_id]
        if stored.fallback is None:  # the first scenario's reason names it
            made[s.record_id] = stored.model_copy(update={"fallback": got})
    ran = frame.model_copy(
        update={
            "records": [*frame.records, *(r.values for r in read)],
            "scenarios": scenarios,
        }
    )
    records = [*made.values(), *read]
    running = {s.record_id for s in scenarios}
    used = list(dict.fromkeys(r.source for r in read))
    if any(r.source == GENERATED and r.id in running for r in made.values()):
        used.append(GENERATED)
    return Gathered(frame=ran, records=records, sources=used)
