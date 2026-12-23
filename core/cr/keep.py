"""Keep and Remove (ADR 0012 §4, design gap G6): a person's record from Try your own
joins the CR's scenarios, or leaves them. Any editor may (the gate makes every write
editor or above); in business review or awaiting approvals only; refused once the
contract is signed.

Each runs in the route's transaction, with the CR locked: the ``example`` row, a
``record_kept`` or ``record_removed`` event, then ``loop.settle``, which recomputes the
fingerprint (kept rows count), supersedes a contract in sign-off (its signatures reset)
and sends an ``awaiting_approvals`` CR back to business review. After the commit the
route queues PROTOLAB (``prototype.enqueue_if_needed``), which re-runs the code on the
new record set with no model call (``prototype/reuse.py``).
"""

import uuid

from pydantic import TypeAdapter

from core.agents.protolab.checks import same
from core.agents.protolab.schemas import (
    MAX_KEPT,
    READ_ID,
    Frame,
    Record,
    ScenarioKind,
    StoredRecord,
)
from core.cr import kept, loop, prototype
from core.cr.answers import Refused
from core.cr.bundle import ARCHIVED, KEPT, as_person, load
from core.cr.question_states import DONE
from core.db import Session
from core.db.cr_rows import CrRow, ExampleRow, NewEvent, SimulationRow
from core.db.repos import crs, examples, simulations

KEEPS = frozenset({"in_business_review", "awaiting_approvals"})
SIGNED = "The contract is signed; open a new request to change it"
CLOSED = frozenset({"rejected", "withdrawn", "superseded"})
"""Closed without a signed contract."""
STALE = "That simulation isn't the current one: try the record again"
READ_ROW = "That record came from the connected database; type your own"
INHERITED = "That record is a signed contract's case; type your own"
CONTRACT = "contract:"
"""An inherited case's record source (ADR 0015 §4)."""
_RECORDS = TypeAdapter(list[StoredRecord])


async def current(session: Session, cr: CrRow) -> SimulationRow | None:
    """The newest ``ok`` simulation at the CR's fingerprint: what Try runs and what a
    keep must name."""
    fingerprint = await prototype.fingerprint_of(session, cr)
    return await simulations.latest(session, cr.id, fingerprint, ok_only=True)


def check_record(simulation: SimulationRow, record: Record) -> None:
    """The record against the simulation's ``record_schema``: untrusted input.

    Raises:
        Refused: 422 with what doesn't fit.
    """
    frame = Frame.model_validate(simulation.frame)
    problems = kept.problems(frame, record)
    if problems:
        raise Refused(422, "; ".join(problems))


def check_not_read(simulation: SimulationRow, record: Record) -> None:
    """A kept record reaches the next frame's model, and a row read from a connected
    source never may (ADR 0012 §3a), nor a signed contract's inherited case, which may
    be such a row and is a regression case, not an example to edit (ADR 0015 §4):
    refuse one whose every non-proposed field equals a ``row:`` or ``contract:``
    record's on ``simulation``, compared as check 2 compares values (figures by value,
    text by its words). Typed values stay the person's own.

    Raises:
        Refused: 422 ``READ_ROW`` or ``INHERITED``.
    """
    frame = Frame.model_validate(simulation.frame)
    proposed = {f.name for f in frame.record_schema.fields if f.proposed}
    mine = kept.cleaned(record)
    for row in _RECORDS.validate_python(simulation.records):
        signed = row.source.startswith(CONTRACT)
        if not (signed or row.id.startswith(READ_ID)):
            continue
        fields = {
            k: v for k, v in kept.cleaned(row.values).items() if k not in proposed
        }
        if all(same(mine.get(k), v) for k, v in fields.items()):
            raise Refused(422, INHERITED if signed else READ_ROW)


async def _locked(session: Session, cr: CrRow, verb: str) -> CrRow:
    locked = await crs.get_cr(session, cr.id, for_update=True)
    assert locked is not None  # noqa: S101 - the route just loaded it
    if locked.archived_at is not None:
        raise Refused(409, ARCHIVED)
    if locked.status in CLOSED:
        raise Refused(409, "This request is closed")
    if locked.status in DONE:
        raise Refused(409, SIGNED)
    if locked.status not in KEEPS:
        raise Refused(409, f"{verb} a record once PROTOLAB has simulated the request")
    return locked


async def keep(  # noqa: PLR0913 - the body's fields, by name
    session: Session,
    cr: CrRow,
    person_id: uuid.UUID,
    *,
    record: Record,
    kind: ScenarioKind,
    title: str,
    simulation_id: str,
) -> tuple[CrRow, str]:
    """Keep ``record``; returns the CR as settled and the example's ID. A record this
    CR already keeps is a no-op (a double click).

    Raises:
        Refused: 409 for the state, a stale ``simulation_id`` or the cap; 422 when
            the record doesn't fit the schema or is a row read from a database.
    """
    locked = await _locked(session, cr, "Keep")
    example_id = kept.example_id(locked.id, record)
    mine = [e for e in (await load(session, locked)).examples if e.cr_id == locked.id]
    if any(e.id == example_id for e in mine):
        return locked, example_id
    simulation = await current(session, locked)
    if simulation is None or simulation.id != simulation_id:
        raise Refused(409, STALE)
    check_record(simulation, record)
    check_not_read(simulation, record)
    if sum(e.kind == KEPT for e in mine) >= MAX_KEPT:
        raise Refused(409, f"A request keeps at most {MAX_KEPT} records")
    await examples.put_example(
        session,
        locked.org_id,
        ExampleRow(
            id=example_id,
            project_id=locked.project_id,
            kind=KEPT,
            title=title,
            inputs=kept.cleaned(record),  # pyright: ignore[reportArgumentType] - JSON
            readings=[],
            exercises=[],
            source=f"{kept.SOURCE}{simulation_id}",
            cr_id=locked.id,
        ),
    )
    actor = as_person(person_id)
    data = {"example_id": example_id, "simulation_id": simulation_id, "kind": kind}
    await crs.add_event(
        session,
        locked.org_id,
        locked.id,
        NewEvent(type=kept.KEPT_EVENT, actor=actor, data=data),  # pyright: ignore[reportArgumentType] - JSON
    )
    return await loop.settle(session, locked, actor=actor), example_id


async def remove(
    session: Session, cr: CrRow, person_id: uuid.UUID, example_id: str
) -> CrRow:
    """Remove one of the CR's kept records; returns the CR as settled.

    Raises:
        Refused: 409 for the state; 404 when the CR keeps no such record.
    """
    locked = await _locked(session, cr, "Remove")
    if not await examples.delete_for_cr(
        session, locked.project_id, locked.id, example_id
    ):
        raise Refused(404, "This request keeps no such record")
    actor = as_person(person_id)
    await crs.add_event(
        session,
        locked.org_id,
        locked.id,
        NewEvent(type=kept.REMOVED_EVENT, actor=actor, data={"example_id": example_id}),
    )
    return await loop.settle(session, locked, actor=actor)
