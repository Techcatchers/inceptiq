"""Run 2's own cases (ADR 0012 §12.4): one strict ``Cases`` call on generator 2, written
against Run 1's skeleton. Records and scenarios only: no field, param, output, proposed
object or query. ``cases_check`` (step 2) reconciles them by code; ``StoredCases`` is the
``simulation.cases`` column (migration 0018).
"""

from typing import Annotated, Literal

from pydantic import Field

from core.agents.protolab.schemas import MAX_CASE_RECORDS, Record, ScenarioKind
from core.agents.protolab.structure import Out, Prose, Scalar

MAX_CASE_SCENARIOS = MAX_CASE_RECORDS
"""Run 2's caps (§12.4): with Run 1's 40 and 10 kept, at most 70 scenarios."""
RUN2_PREFIX = "R2-"
"""Code renames the cases' records and scenarios ``R2-01`` to ``R2-20``: a model never
picks an ID that collides with ``row:`` or ``K-``. Only a name: who wrote a case is
``StoredCases.run``."""


class CaseScenario(Out):
    """One of Run 2's scenarios: the shape of a frame's, over Run 1's skeleton."""

    id: str
    kind: ScenarioKind
    title: Prose
    record_id: str
    exercises: list[str]
    """The skeleton's param names or decision labels only (§12.4 rule 2)."""
    sets: dict[str, Scalar] = Field(default_factory=dict[str, Scalar])
    """Proposed fields' values (§3b, check 9)."""


class Cases(Out):
    """Generator 2's reply."""

    records: Annotated[list[Record], Field(max_length=MAX_CASE_RECORDS)]
    """Each with an ``id``; validated against Run 1's ``record_schema`` by code."""
    scenarios: Annotated[list[CaseScenario], Field(max_length=MAX_CASE_SCENARIOS)]


class StoredCases(Out):
    """The ``simulation.cases`` column: what code accepted of ``Cases``, renamed, and
    what it dropped."""

    run: Literal[1, 2] = 2
    """The run that wrote these cases: Run 2, or Run 1 when it fell to generator 1
    after Run 1's frame was refused twice (§12.4's swap). The frame's own scenarios
    are the other run's."""
    accepted: Cases | None
    """Renamed to ``R2-`` IDs; null when the reply was refused after its retry
    (``cases_refused``)."""
    duplicate_records: list[str] = Field(default_factory=list[str])
    """Run 2's record IDs (renamed) dropped as equal to a record already in the
    union; their scenarios point at the twin."""
    duplicate_scenarios: list[str] = Field(default_factory=list[str])
    """Run 2's scenario IDs (renamed) dropped as repeating one already there (the
    same record and ``sets``)."""
    problems: list[str] = Field(default_factory=list[str])
    """The last refusal's problems, code's lines; empty when accepted."""
