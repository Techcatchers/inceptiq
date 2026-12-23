"""PROTOLAB's simulation rows (ADR 0012 §4, §7): a re-run adds a row for the same
fingerprint, so the earlier one stays. Writes flush; the caller commits."""

import uuid
from collections.abc import Collection
from datetime import UTC, datetime
from typing import Any, cast

from pydantic import JsonValue
from sqlalchemy import CursorResult, Exists, Integer, func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from core.db.cr_models import CrTable
from core.db.cr_rows import NewSimulation, SimulationRow, SimulationStep
from core.db.sim_models import SIMULATION_NUMBER, SimulationTable

NEWEST = func.substr(SimulationTable.id, 5).cast(Integer).desc()
"""By the sequence's number: ``SIM-10000`` is newer than ``SIM-9999``, and two rows
written in one transaction (one ``now()``) still order."""


async def create(
    session: AsyncSession, org_id: uuid.UUID, cr_id: str, new: NewSimulation
) -> SimulationRow:
    """Store a simulation under the next ``SIM-`` number."""
    number = await session.scalar(SIMULATION_NUMBER.next_value())
    row = SimulationTable(
        id=f"SIM-{number:04d}",
        org_id=org_id,
        cr_id=cr_id,
        started_at=datetime.now(UTC),
        **new.model_dump(),
    )
    session.add(row)
    await session.flush()
    await session.refresh(row)
    return SimulationRow.model_validate(row)


async def latest(
    session: AsyncSession, cr_id: str, fingerprint: str, *, ok_only: bool = False
) -> SimulationRow | None:
    """The newest simulation of the CR at this fingerprint, whatever its state (Simulate
    shows a run in progress or failed), or the newest ``ok`` one when ``ok_only``
    (what Approve pins, §8.2)."""
    query = select(SimulationTable).where(
        SimulationTable.cr_id == cr_id, SimulationTable.fingerprint == fingerprint
    )
    if ok_only:
        query = query.where(SimulationTable.outcome == "ok")
    row = await session.scalar(query.order_by(NEWEST).limit(1))
    return SimulationRow.model_validate(row) if row else None


async def latest_ok(session: AsyncSession, cr_id: str) -> SimulationRow | None:
    """The CR's newest ``ok`` simulation at any fingerprint: the one a keep's re-run
    may reuse when its ``basis`` is the CR's (ADR 0012 §4)."""
    row = await session.scalar(
        select(SimulationTable)
        .where(SimulationTable.cr_id == cr_id, SimulationTable.outcome == "ok")
        .order_by(NEWEST)
        .limit(1)
    )
    return SimulationRow.model_validate(row) if row else None


async def steps(session: AsyncSession, cr_id: str) -> list[SimulationStep]:
    """The CR's simulations, oldest first: only the columns the Timeline reads, not
    the frames and cells."""
    t = SimulationTable
    rows = await session.execute(
        select(t.id, t.started_at, t.ended_at, t.outcome, t.error_kind, t.agent_run_ids)
        .where(t.cr_id == cr_id)
        .order_by(t.started_at, t.id)
    )
    return [SimulationStep.model_validate(dict(r)) for r in rows.mappings()]


async def get(session: AsyncSession, simulation_id: str) -> SimulationRow | None:
    row = await session.get(SimulationTable, simulation_id)
    return SimulationRow.model_validate(row) if row else None


async def frame_records(
    session: AsyncSession, simulation_id: str
) -> tuple[dict[str, JsonValue] | None, list[JsonValue]] | None:
    """A simulation's frame and records only: what a baseline's inherited cases read
    (ADR 0015 §4). None when there is no such simulation."""
    row = (
        await session.execute(
            select(SimulationTable.frame, SimulationTable.records).where(
                SimulationTable.id == simulation_id
            )
        )
    ).one_or_none()
    return None if row is None else (row[0], list(row[1]))


async def finish(  # noqa: PLR0913 - one column each
    session: AsyncSession,
    simulation_id: str,
    *,
    outcome: str,
    ended_at: datetime,
    error_kind: str | None = None,
    frame: dict[str, JsonValue] | None = None,
    records: list[JsonValue] | None = None,
    record_source: str = "generated",
    runs: list[JsonValue] | None = None,
    cells: dict[str, JsonValue] | None = None,
    canonical: int | None = None,
    agent_run_ids: list[uuid.UUID] | None = None,
    guessed: list[JsonValue] | None = None,
    refusals: list[str] | None = None,
    cases: dict[str, JsonValue] | None = None,
    evaluation: dict[str, JsonValue] | None = None,
    picks: list[JsonValue] | None = None,
    baselines: list[JsonValue] | None = None,
) -> SimulationRow:
    """End a running simulation with its outcome (ADR 0012 §7). Written once, by the
    job that opened it.

    Raises:
        KeyError: no such simulation.
    """
    row = await session.get(SimulationTable, simulation_id)
    if row is None:
        raise KeyError(simulation_id)
    row.outcome, row.error_kind, row.ended_at = outcome, error_kind, ended_at
    row.frame, row.cells, row.canonical = frame, cells, canonical
    row.records, row.runs = records or [], runs or []
    row.record_source = record_source
    if agent_run_ids is not None:  # None keeps what the interim recorded (§12.15)
        row.agent_run_ids = agent_run_ids
    row.guessed = guessed or []
    row.refusals = refusals
    row.cases, row.evaluation, row.picks = cases, evaluation, picks
    row.baselines = baselines or []
    row.interim = None  # §12.15: never kept past the finish, whatever the outcome
    await session.flush()
    await session.refresh(row)
    return SimulationRow.model_validate(row)


async def evaluating(
    session: AsyncSession,
    simulation_id: str,
    *,
    interim: dict[str, JsonValue],
    agent_run_ids: list[uuid.UUID],
) -> bool:
    """Store the provisional view and the calls so far on a running simulation (ADR
    0012 §12.15); false, writing nothing, once it has an outcome."""
    result = await session.execute(
        update(SimulationTable)
        .where(SimulationTable.id == simulation_id, SimulationTable.outcome.is_(None))
        .values(interim=interim, agent_run_ids=agent_run_ids)
    )
    return cast("CursorResult[Any]", result).rowcount == 1


async def open_on(session: AsyncSession, cr_id: str) -> SimulationRow | None:
    """The CR's newest simulation still open (running or evaluating), any fingerprint:
    Approve waits while one is (§12.15 f)."""
    row = await session.scalar(
        select(SimulationTable)
        .where(SimulationTable.cr_id == cr_id, SimulationTable.outcome.is_(None))
        .order_by(NEWEST)
        .limit(1)
    )
    return SimulationRow.model_validate(row) if row else None


ABANDONED = "abandoned"
"""The ``error_kind`` of a run whose worker died: closed by ``abandon``, and counted as
never run."""


async def abandon(session: AsyncSession, before: datetime) -> int:
    """Close every simulation still running that started before ``before`` (its job's
    timeout ago) as ``error``/``abandoned``; returns how many."""
    result = await session.execute(
        update(SimulationTable)
        .where(SimulationTable.outcome.is_(None), SimulationTable.started_at < before)
        .values(
            outcome="error",
            error_kind=ABANDONED,
            ended_at=datetime.now(UTC),
            interim=None,  # its provisional view, read rows and all, goes too
        )
    )
    return cast("CursorResult[Any]", result).rowcount


def _counted(fingerprint: object) -> Exists:
    """A simulation of the CR at ``fingerprint`` that wasn't abandoned."""
    return (
        select(SimulationTable.id)
        .where(
            SimulationTable.cr_id == CrTable.id,
            SimulationTable.fingerprint == fingerprint,
            SimulationTable.error_kind.is_distinct_from(ABANDONED),
        )
        .exists()
    )


async def never_run(
    session: AsyncSession, statuses: Collection[str]
) -> list[tuple[str, str | None]]:
    """``(cr_id, fingerprint)`` of each CR in ``statuses`` with no simulation at its
    stored fingerprint, an abandoned one aside: the worker's backstop for a queue that
    lost the job. A CR with no stored fingerprint comes back with None, for the caller
    to compute it and ask ``ran_at``. A failed run isn't retried here, nor an archived
    CR."""
    rows = await session.execute(
        select(CrTable.id, CrTable.fingerprint).where(
            CrTable.status.in_(statuses),
            CrTable.archived_at.is_(None),  # an archived CR simulates nothing
            CrTable.fingerprint.is_(None) | ~_counted(CrTable.fingerprint),
        )
    )
    return [(cr_id, fp) for cr_id, fp in rows]


async def ran_at(session: AsyncSession, cr_id: str, fingerprint: str) -> bool:
    """Whether the CR has a simulation at ``fingerprint`` that wasn't abandoned."""
    found = await session.scalar(
        select(CrTable.id).where(CrTable.id == cr_id, _counted(fingerprint))
    )
    return found is not None
