"""Kept records (ADR 0012 §4): a record a person typed into Try your own and kept as one
of the CR's scenarios. Stored as an ``example`` row for the CR (``kind = "kept"``),
beside a ``record_kept`` event that says who kept it and as which kind of scenario, so
the fingerprint moves through ``settle`` and every later simulation carries it. Pure:
no I/O, no model, no sandbox.

A kept record is untrusted input: validated against the current simulation's
``record_schema``, and sent to a later frame delimited as data. Its scenario is code's,
never a model's: its title is the person's words, it claims nothing (so check 5 never
drops it) and its record ID (``K-`` and 8 hex digits of the example's hash) is fixed.
"""

import hashlib
import json
import uuid
from collections.abc import Mapping, Sequence
from dataclasses import dataclass

from pydantic import TypeAdapter

from core.agents.protolab.checks import record_problems
from core.agents.protolab.schemas import (
    Frame,
    Record,
    Scalar,
    Scenario,
    ScenarioKind,
    StoredRecord,
)
from core.cr.bundle import KEPT, Bundle

KEPT_EVENT = "record_kept"
"""``data: {example_id, simulation_id, kind}``, by ``person:<id>``."""
REMOVED_EVENT = "record_removed"
"""``data: {example_id}``, by ``person:<id>``."""
SOURCE = "kept:"
MAX_TITLE = 80
_KIND = TypeAdapter(ScenarioKind)
_PERSON = "person:"


@dataclass(frozen=True)
class Kept:
    """One kept record, as a scenario of the CR."""

    id: str
    """The example's ID, ``kept:<cr id>:<sha256 of the record's canonical JSON>``."""
    values: Record
    """The record as typed, without an ``id``."""
    kind: ScenarioKind
    title: str
    person: uuid.UUID

    @property
    def record_id(self) -> str:
        """The record's and its scenario's ID in a frame."""
        return f"K-{self.id.rsplit(':', 1)[1][:8]}"

    @property
    def source(self) -> str:
        return f"{SOURCE}{self.person}"

    def record(self) -> Record:
        return {"id": self.record_id, **self.values}

    def stored(self) -> StoredRecord:
        return StoredRecord(
            id=self.record_id,
            source=self.source,
            values=self.record(),
            example_id=self.id,
        )

    def scenario(self) -> Scenario:
        return Scenario(
            id=self.record_id,
            kind=self.kind,
            title=self.title,
            record_id=self.record_id,
            exercises=[],
        )


def cleaned(record: Mapping[str, Scalar]) -> Record:
    """The record without an ``id``: a scenario's record as Simulate shows it carries
    its frame ID, which isn't the person's."""
    return {k: v for k, v in record.items() if k != "id"}


def example_id(cr_id: str, record: Mapping[str, Scalar]) -> str:
    """Stable for one record on one CR, so a second keep of it is the same row."""
    text = json.dumps(cleaned(record), sort_keys=True, separators=(",", ":"))
    return f"kept:{cr_id}:{hashlib.sha256(text.encode()).hexdigest()}"


def problems(frame: Frame, record: Mapping[str, Scalar]) -> list[str]:
    """Why ``record`` doesn't fit the frame's ``record_schema`` (check 2): every
    field it declares (a proposed one may be left out), each of its type, and no
    other."""
    one = frame.model_copy(update={"records": [{**cleaned(record), "id": "x"}]})
    return [p.removeprefix("record x: ") for p in record_problems(one)]


def from_bundle(bundle: Bundle) -> list[Kept]:
    """The CR's kept records, each with its newest ``record_kept`` event.

    Raises:
        LookupError: a kept row with no event: written outside ``keep``.
    """
    events = {
        eid: e
        for e in bundle.events
        if e.type == KEPT_EVENT and isinstance(eid := e.data.get("example_id"), str)
    }
    out: list[Kept] = []
    for x in bundle.examples:
        if x.kind != KEPT or x.cr_id != bundle.cr.id:
            continue
        event = events.get(x.id)
        if event is None or not event.actor.startswith(_PERSON):
            msg = f"kept record {x.id} has no {KEPT_EVENT} event by a person"
            raise LookupError(msg)
        values: Record = x.inputs  # pyright: ignore[reportAssignmentType] - a record, validated at keep
        out.append(
            Kept(
                id=x.id,
                values=values,
                kind=_KIND.validate_python(event.data.get("kind")),
                title=x.title,
                person=uuid.UUID(event.actor.removeprefix(_PERSON)),
            )
        )
    return out


def with_kept(frame: Frame, kept: Sequence[Kept], drop: Sequence[str] = ()) -> Frame:
    """``frame`` with the kept records and their scenarios at the end, replacing any
    of theirs it holds (a full run's model copies them in) and the records ``drop``
    names (an earlier keep's, on a re-run)."""
    gone = {*drop, *(k.record_id for k in kept)}
    records = [r for r in frame.records or [] if r.get("id") not in gone]
    scenarios = [s for s in frame.scenarios if s.record_id not in gone]
    return frame.model_copy(
        update={
            "records": [*records, *(k.record() for k in kept)],
            "scenarios": [*scenarios, *(k.scenario() for k in kept)],
        }
    )
