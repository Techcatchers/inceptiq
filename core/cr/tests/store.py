"""An in-memory stand-in for the CR repositories, so ``core.cr``'s decisions are unit
tested without Postgres. It keeps rows in dicts and answers the repository calls the
loop makes; the real repositories are covered against Postgres (``-m integration``).

``**values: Any`` on the write methods: they take whatever columns the real repository
call passes, so this fake doesn't restate each signature. The ceiling: a renamed
keyword type-checks here, and only the integration run catches it.
"""

import uuid
from collections.abc import Sequence
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from pydantic import JsonValue

from core.cr.tests import store_install
from core.cr.tests.fixture import dept
from core.cr.tests.store_explore import ExplorationRows
from core.cr.tests.store_people import PeopleRows
from core.db import ConflictError
from core.db.cr_rows import (
    AgentRunRow,
    AnswerRow,
    ClosedContract,
    CrRow,
    DecisionRow,
    EventRow,
    ExampleRow,
    ExplorationRow,
    NewDecision,
    NewEvent,
    NewQuestion,
    NewRisk,
    QuestionRow,
    RiskRow,
    RunResult,
    SimulationRow,
    SlotRow,
)
from core.db.repos import (
    crs,
)
from core.db.repos.questions import OPEN, question_id
from core.db.rows import Member
from core.db.testing import DEFAULT_PICKS
from core.risk.routing import Dept


class Store(ExplorationRows, PeopleRows):
    """Rows by table. ``tick`` gives every write a later time than the last."""

    def __init__(self, org_id: uuid.UUID, people: Sequence[Member]) -> None:
        self.org_id = org_id
        self.people = list(people)
        self.settings: dict[str, JsonValue] = {}
        self.project_config: dict[str, JsonValue] = {}
        """``project.settings``: the glossary the Clarifier reads."""
        self.crs: dict[str, CrRow] = {}
        self.events: list[EventRow] = []
        self.slots: dict[str, list[SlotRow]] = {}
        self.questions: dict[str, QuestionRow] = {}
        self.answers: list[AnswerRow] = []
        self.decisions: dict[str, DecisionRow] = {}
        self.risks: list[RiskRow] = []
        self.runs: list[AgentRunRow] = []
        self.examples: list[ExampleRow] = []
        self.simulations: dict[tuple[str, str], SimulationRow] = {}
        self.explorations: list[ExplorationRow] = []
        self.closed_contracts: list[ClosedContract] = []
        self.clock = datetime(2026, 11, 13, 9, 0, tzinfo=UTC)
        self.next_cr, self.next_decision = 1044, 143
        self.queued: list[str] = []
        """The keys a test's fake ``queue.enqueue`` received."""
        self.areas: dict[str, Dept | None] = {  # the Matcher's picks: the default
            a: dept(n) for a, n in DEFAULT_PICKS.items()
        }
        self.floors: dict[str, Dept | None] = {}
        """The floors' areas' picks; a miss reads as matching none."""

    def tick(self) -> datetime:
        self.clock += timedelta(seconds=1)
        return self.clock

    # -- crs ------------------------------------------------------------------------

    async def create_cr(
        self, _s: object, **values: Any
    ) -> CrRow:  # Any: the repo's kwargs
        key = values["idempotency_key"]
        project = values["project_id"]
        system, ext, url = values.pop("external", None) or (None, None, None)
        follows_id, follows_version = values.pop("follows", None) or (None, None)
        if any(
            c.project_id == project
            and (
                (key and c.idempotency_key == key)
                or (ext and (c.external_system, c.external_key) == (system, ext))
            )
            for c in self.crs.values()
        ):
            raise ConflictError(key or ext or "")
        cr_id = values.pop("cr_id", None) or f"CR-{self.next_cr}"
        self.next_cr += 1
        row = CrRow(
            id=cr_id,
            follows_id=follows_id,
            follows_version=follows_version,
            change_type=None,
            status_at=self.tick(),
            card_version=0,
            fingerprint=None,
            facts={},
            created_at=self.clock,
            external_system=system,
            external_key=ext,
            external_url=url,
            **values,
        )
        self.crs[cr_id] = row
        return row

    async def get_cr(
        self, _s: object, cr_id: str, *, for_update: bool = False
    ) -> CrRow | None:
        del for_update
        return self.crs.get(cr_id)

    async def find_cr(
        self, _s: object, project_id: uuid.UUID, key: str
    ) -> CrRow | None:
        return next(
            (
                c
                for c in self.crs.values()
                if c.project_id == project_id and c.idempotency_key == key
            ),
            None,
        )

    async def find_external(
        self, _s: object, project_id: uuid.UUID, system: str, key: str
    ) -> CrRow | None:
        return next(
            (
                c
                for c in self.crs.values()
                if (c.project_id, c.external_system, c.external_key)
                == (project_id, system, key)
            ),
            None,
        )

    async def update_cr(self, _s: object, cr_id: str, **changes: Any) -> CrRow:
        self.crs[cr_id] = self.crs[cr_id].model_copy(update=changes)
        return self.crs[cr_id]

    async def add_event(
        self, _s: object, _org: uuid.UUID, cr_id: str, event: NewEvent
    ) -> EventRow:
        row = EventRow(
            id=len(self.events) + 1, cr_id=cr_id, at=self.tick(), **event.model_dump()
        )
        self.events.append(row)
        return row

    async def list_events(self, _s: object, cr_id: str) -> list[EventRow]:
        return [e for e in self.events if e.cr_id == cr_id]

    async def put_slots(
        self, _s: object, _org: uuid.UUID, cr_id: str, slots: Sequence[SlotRow]
    ) -> None:
        self.slots[cr_id] = list(slots)

    async def add_risk(
        self, _s: object, _org: uuid.UUID, cr_id: str, risk: NewRisk
    ) -> RiskRow:
        row = RiskRow(cr_id=cr_id, at=self.tick(), **risk.model_dump())
        self.risks.append(row)
        return row

    async def latest_risk(self, _s: object, cr_id: str) -> RiskRow | None:
        return next((r for r in reversed(self.risks) if r.cr_id == cr_id), None)

    async def open_run(self, _s: object, **values: Any) -> AgentRunRow:
        values.pop("org_id")
        row = AgentRunRow(
            id=uuid.uuid4(),
            prompt_hash=None,
            tokens_in=0,
            tokens_out=0,
            cost_microusd=0,
            trace_id=None,
            started_at=self.tick(),
            ended_at=None,
            outcome=None,
            error_kind=None,
            **values,
        )
        self.runs.append(row)
        return row

    async def latest_run(self, _s: object, cr_id: str) -> AgentRunRow | None:
        return next(
            (
                r
                for r in reversed(self.runs)
                if r.cr_id == cr_id and r.agent in crs.STAGE_AGENTS
            ),
            None,
        )

    async def finish_run(
        self, _s: object, run_id: uuid.UUID, result: RunResult
    ) -> None:
        self.runs = [
            r.model_copy(
                update={
                    "ended_at": result.ended_at or self.tick(),
                    **result.model_dump(exclude={"ended_at"}),
                }
            )
            if r.id == run_id
            else r
            for r in self.runs
        ]

    async def unfinished_runs(self, _s: object) -> list[str]:
        stage = crs.STAGE_AGENTS
        live = (r for r in self.runs if r.ended_at is None and r.agent in stage)
        return sorted({r.cr_id for r in live if r.cr_id})

    # -- questions and answers --------------------------------------------------------

    async def add_question(
        self, _s: object, _org: uuid.UUID, cr_id: str, new: NewQuestion
    ) -> QuestionRow:
        row = QuestionRow(
            id=question_id(cr_id, new.seq), cr_id=cr_id, **new.model_dump()
        )
        self.questions[row.id] = row
        return row

    async def list_questions(
        self, _s: object, cr_id: str, *, superseded: bool = False
    ) -> list[QuestionRow]:
        return sorted(
            (
                q
                for q in self.questions.values()
                if q.cr_id == cr_id and (superseded or q.status != "superseded")
            ),
            key=lambda q: q.seq,
        )

    async def get_question(
        self, _s: object, qid: str, *, for_update: bool = False
    ) -> QuestionRow | None:
        del for_update
        return self.questions.get(qid)

    async def update_question(
        self, _s: object, qid: str, **changes: Any
    ) -> QuestionRow:
        self.questions[qid] = self.questions[qid].model_copy(update=changes)
        return self.questions[qid]

    async def open_for(self, _s: object, person_id: uuid.UUID) -> list[QuestionRow]:
        return [
            q
            for q in self.questions.values()
            if person_id in q.routed_to and q.status in OPEN
        ]

    async def add_answer(self, _s: object, **values: Any) -> AnswerRow:
        values.pop("org_id")
        row = AnswerRow(
            id=uuid.uuid4(), question_id=values.pop("qid"), at=self.tick(), **values
        )
        self.answers.append(row)
        return row

    async def list_answers(self, _s: object, ids: Sequence[str]) -> list[AnswerRow]:
        return [a for a in self.answers if a.question_id in ids]

    # -- decisions, examples, the org ---------------------------------------------------

    async def add_decision(
        self,
        _s: object,
        _org: uuid.UUID,
        new: NewDecision,
        *,
        decision_id: str | None = None,
    ) -> DecisionRow:
        did = decision_id or f"D-{self.next_decision:04d}"
        self.next_decision += 1
        row = DecisionRow(
            id=did,
            decided_at=self.tick(),
            valid_from=None,
            superseded_by=None,
            **new.model_dump(),
        )
        self.decisions[did] = row
        return row

    async def get_decisions(
        self, _s: object, ids: Sequence[str]
    ) -> dict[str, DecisionRow]:
        return {i: self.decisions[i] for i in ids if i in self.decisions}

    async def by_key(self, _s: object, _org: uuid.UUID, key: str) -> list[DecisionRow]:
        return [d for d in reversed(self.decisions.values()) if d.key == key]

    async def set_status(self, _s: object, did: str, status: str) -> None:
        self.decisions[did] = self.decisions[did].model_copy(update={"status": status})

    async def supersede(self, _s: object, old: str, new: str) -> None:
        self.decisions[old] = self.decisions[old].model_copy(
            update={"status": "superseded", "superseded_by": new}
        )

    async def keys(self, _s: object, _org: uuid.UUID) -> list[str]:
        return sorted(
            {d.key for d in self.decisions.values() if d.status == "confirmed"}
        )

    async def list_examples(
        self, _s: object, project_id: uuid.UUID, _cr: str | None = None
    ) -> list[ExampleRow]:  # Note: no kept records in these tests
        return [e for e in self.examples if e.project_id == project_id]

    async def latest(
        self, _s: object, cr_id: str, fp: str, *, ok_only: bool = False
    ) -> SimulationRow | None:
        found = self.simulations.get((cr_id, fp))
        return found if found and (found.outcome == "ok" or not ok_only) else None

    async def open_on(self, _s: object, cr_id: str) -> SimulationRow | None:
        """The CR's open simulation at any fingerprint (ADR 0012 §12.15 f)."""
        found = [
            r
            for (cr, _), r in self.simulations.items()
            if cr == cr_id and not r.outcome
        ]
        return found[-1] if found else None

    async def current(self, _s: object, _cr: str) -> None:
        """No contract: the contract's paths are tested against Postgres."""

    async def list_explorations(self, _s: object, cr_id: str) -> list[ExplorationRow]:
        return [e for e in reversed(self.explorations) if e.cr_id == cr_id]

    async def list_runs(self, _s: object, cr_id: str) -> list[AgentRunRow]:
        return [r for r in self.runs if r.cr_id == cr_id]

    async def record_run(self, _s: object, **values: Any) -> AgentRunRow:
        values.pop("org_id")
        result: RunResult = values.pop("result")
        ended = result.ended_at or self.tick()
        dumped = result.model_dump(exclude={"ended_at"})
        row = AgentRunRow(id=uuid.uuid4(), ended_at=ended, **values, **dumped)
        self.runs.append(row)
        return row

    async def list_connections(self, _s: object, _project: uuid.UUID) -> list[object]:
        return []

    async def lock_project_closes(self, _s: object, _project: uuid.UUID) -> None:
        """One process, one test: nothing closes alongside."""

    async def closed(self, _s: object, _project: uuid.UUID) -> list[ClosedContract]:
        """The project's closed versions a test seeds (ADR 0015's are mostly tested
        against Postgres)."""
        return list(self.closed_contracts)

    async def list_slots(self, _s: object, cr_id: str) -> list[SlotRow]:
        return self.slots.get(cr_id, [])

    async def org_settings(self, _s: object, _org: uuid.UUID) -> dict[str, JsonValue]:
        return self.settings

    async def project_settings(
        self, _s: object, _project: uuid.UUID
    ) -> dict[str, JsonValue]:
        return self.project_config

    def install(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """Answer the repositories' calls from this store, and give jobs a no-op
        session scope (``store_install``)."""
        store_install.install(self, monkeypatch)
