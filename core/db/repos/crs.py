"""Change requests, their events, card slots, risk assessments and agent runs (ADR 0004
§2). Writes flush; the caller commits, so a stage's writes land together or not at all.

``event`` is insert-only: nothing here updates or deletes one, and the database's
trigger refuses it anyway.
"""

import re
import uuid
from collections.abc import Sequence
from datetime import UTC, datetime

from pydantic import JsonValue
from sqlalchemy import ColumnElement, delete, exists, func, or_, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import aliased

from core.db.cr_models import (
    CR_NUMBER,
    AgentRunTable,
    CardSlotTable,
    CrTable,
    EventTable,
    RiskAssessmentTable,
)
from core.db.cr_rows import (
    AgentRunRow,
    CrRow,
    EventRow,
    NewEvent,
    NewRisk,
    RiskRow,
    RunResult,
    SlotRow,
)
from core.db.models import PersonTable
from core.db.repos.kb import ESCAPE, contains
from core.db.rows import ConflictError


async def _next_cr_id(session: AsyncSession) -> str:
    """The sequence's next number that no row holds: seeded IDs were inserted as given,
    so a taken number is skipped."""
    while True:
        number = await session.scalar(CR_NUMBER.next_value())
        cr_id = f"CR-{number}"
        if not await session.scalar(select(exists().where(CrTable.id == cr_id))):
            return cr_id


async def create_cr(  # noqa: PLR0913 - one column each
    session: AsyncSession,
    *,
    org_id: uuid.UUID,
    project_id: uuid.UUID,
    owner_id: uuid.UUID,
    title: str,
    text: str,
    status: str,
    idempotency_key: str | None,
    cr_id: str | None = None,
    from_suggestion_id: uuid.UUID | None = None,
    auto_route_departments: Sequence[uuid.UUID] = (),
    auto_route_people: Sequence[uuid.UUID] = (),
    external: tuple[str, str, str] | None = None,
    follows: tuple[str, int] | None = None,
) -> CrRow:
    """Insert a CR under the next free ID, or ``cr_id`` when seeding. ``external`` is
    the ticket it came from: ``(system, key, url)``; ``follows`` the approved CR and
    contract version it changes (ADR 0015 §2).

    Raises:
        ConflictError: The project already has a CR with this idempotency key, or
            from this ticket.
    """
    system, key, url = external or (None, None, None)
    follows_id, follows_version = follows or (None, None)
    row = CrTable(
        id=cr_id or await _next_cr_id(session),
        org_id=org_id,
        project_id=project_id,
        owner_id=owner_id,
        title=title,
        text=text,
        status=status,
        idempotency_key=idempotency_key,
        from_suggestion_id=from_suggestion_id,
        auto_route_departments=list(auto_route_departments),
        auto_route_people=list(auto_route_people),
        external_system=system,
        external_key=key,
        external_url=url,
        follows_id=follows_id,
        follows_version=follows_version,
    )
    try:
        async with session.begin_nested():  # a refused row is expunged with it, so
            session.add(row)  # the caller's next query doesn't flush it again
            await session.flush()
    except IntegrityError:
        msg = "a CR with this Idempotency-Key, or from this ticket, exists"
        raise ConflictError(msg) from None
    await session.refresh(row)
    return CrRow.model_validate(row)


CLOSES_LOCK = 15_006
"""The advisory-lock namespace of sign-off closes (ADR 0015 §6)."""


async def lock_project_closes(session: AsyncSession, project_id: uuid.UUID) -> None:
    """Serialise sign-off closes within a project until the transaction ends (ADR 0015
    §3, §6): a close reads the project's closed versions, so two overlapping CRs
    closing at once each see the other's. A transaction-scoped advisory lock, keyed by
    the project in its own namespace (two-key form: the project UUID's low 31 bits)."""
    key = project_id.int & ((1 << 31) - 1)
    await session.execute(select(func.pg_advisory_xact_lock(CLOSES_LOCK, key)))


async def get_cr(
    session: AsyncSession, cr_id: str, *, for_update: bool = False
) -> CrRow | None:
    """The CR, locked until the transaction ends when ``for_update``, so two writers of
    one CR take turns."""
    query = select(CrTable).where(CrTable.id == cr_id)
    if for_update:  # the locked read wins over a row this session already holds
        query = query.with_for_update().execution_options(populate_existing=True)
    row = await session.scalar(query)
    return CrRow.model_validate(row) if row else None


async def find_cr(
    session: AsyncSession, project_id: uuid.UUID, idempotency_key: str
) -> CrRow | None:
    row = await session.scalar(
        select(CrTable).where(
            CrTable.project_id == project_id,
            CrTable.idempotency_key == idempotency_key,
        )
    )
    return CrRow.model_validate(row) if row else None


async def find_external(
    session: AsyncSession, project_id: uuid.UUID, system: str, key: str
) -> CrRow | None:
    """The project's CR made from ticket ``key`` in ``system`` (ADR 0011 §5)."""
    row = await session.scalar(
        select(CrTable).where(
            CrTable.project_id == project_id,
            CrTable.external_system == system,
            CrTable.external_key == key,
        )
    )
    return CrRow.model_validate(row) if row else None


async def list_follow_ups(session: AsyncSession, cr_id: str) -> list[CrRow]:
    """The CRs changing ``cr_id`` (ADR 0015 §2), oldest first."""
    rows = await session.scalars(
        select(CrTable)
        .where(CrTable.follows_id == cr_id)
        .order_by(CrTable.created_at, CrTable.id)
    )
    return [CrRow.model_validate(row) for row in rows]


CR_DIGITS = re.compile(r"(?:cr-?)?(\d+)", re.IGNORECASE)
"""A word naming a CR by number: ``1042``, ``cr1042``, ``CR-1042``."""


def _hit(word: str) -> ColumnElement[bool]:
    """``word`` in the title, the text or the owner's name (``ILIKE``, escaped), the
    ticket key exactly, or the CR's number from its start."""
    pattern = contains(word)
    hits = [
        CrTable.title.ilike(pattern, escape=ESCAPE),
        CrTable.text.ilike(pattern, escape=ESCAPE),
        PersonTable.display_name.ilike(pattern, escape=ESCAPE),
        func.upper(CrTable.external_key) == word.upper(),
    ]
    if found := CR_DIGITS.fullmatch(word):
        hits.append(CrTable.id.like(f"CR-{found.group(1)}%"))
    return or_(*hits)


async def list_crs(
    session: AsyncSession, project_id: uuid.UUID, words: Sequence[str] = ()
) -> list[CrRow]:
    """Newest raised first. With ``words``, only the CRs each word hits (``_hit``)."""
    query = select(CrTable).where(CrTable.project_id == project_id)
    if words:
        query = query.join(PersonTable, PersonTable.id == CrTable.owner_id).where(
            *(_hit(w) for w in words)
        )
    rows = await session.scalars(
        query.order_by(CrTable.created_at.desc(), CrTable.id.desc())
    )
    return [CrRow.model_validate(row) for row in rows]


async def update_cr(
    session: AsyncSession,
    cr_id: str,
    **changes: str | int | datetime | uuid.UUID | dict[str, JsonValue] | None,
) -> CrRow:
    """Set cached columns: ``status`` and ``status_at``, ``title``, ``change_type``,
    ``facts``, ``fingerprint``, ``card_version``; ``archived_at`` and ``archived_by``."""
    await session.execute(update(CrTable).where(CrTable.id == cr_id).values(changes))
    found = await get_cr(session, cr_id)
    if found is None:
        msg = f"no CR {cr_id}"
        raise ConflictError(msg)
    return found


async def add_event(
    session: AsyncSession, org_id: uuid.UUID, cr_id: str, event: NewEvent
) -> EventRow:
    row = EventTable(org_id=org_id, cr_id=cr_id, **event.model_dump())
    session.add(row)
    await session.flush()
    await session.refresh(row)
    return EventRow.model_validate(row)


async def list_events(session: AsyncSession, cr_id: str) -> list[EventRow]:
    """Oldest first."""
    rows = await session.scalars(
        select(EventTable).where(EventTable.cr_id == cr_id).order_by(EventTable.id)
    )
    return [EventRow.model_validate(row) for row in rows]


async def get_events(session: AsyncSession, ids: Sequence[int]) -> list[EventRow]:
    """These events, by ID, oldest first; an unknown ID is left out."""
    if not ids:
        return []
    rows = await session.scalars(
        select(EventTable).where(EventTable.id.in_(ids)).order_by(EventTable.id)
    )
    return [EventRow.model_validate(row) for row in rows]


async def with_events(
    session: AsyncSession,
    project_id: uuid.UUID,
    types: Sequence[str],
    *,
    person_id: uuid.UUID,
    actor: str,
) -> list[str]:
    """The project's CRs holding any event of these types that ``person_id`` could
    get a notice on, by ID: the follow-up notices' parents (ADR 0015 §13). An exact
    superset of the recipients: the CR is theirs, or they signed one of its versions
    (a ``contract_signed`` event by ``actor``); the notices' own rules decide the rest."""
    signed = aliased(EventTable)
    theirs = or_(
        CrTable.owner_id == person_id,
        exists().where(
            signed.cr_id == CrTable.id,
            signed.type == "contract_signed",
            signed.actor == actor,
        ),
    )
    rows = await session.scalars(
        select(EventTable.cr_id)
        .join(CrTable, CrTable.id == EventTable.cr_id)
        .where(CrTable.project_id == project_id, EventTable.type.in_(types), theirs)
        .distinct()
        .order_by(EventTable.cr_id)
    )
    return list(rows)


async def put_slots(
    session: AsyncSession, org_id: uuid.UUID, cr_id: str, slots: Sequence[SlotRow]
) -> None:
    """Replace the CR's card slots with ``slots``."""
    await session.execute(delete(CardSlotTable).where(CardSlotTable.cr_id == cr_id))
    session.add_all(
        CardSlotTable(org_id=org_id, cr_id=cr_id, **slot.model_dump()) for slot in slots
    )
    await session.flush()


async def list_slots(session: AsyncSession, cr_id: str) -> list[SlotRow]:
    rows = await session.scalars(
        select(CardSlotTable)
        .where(CardSlotTable.cr_id == cr_id)
        .order_by(CardSlotTable.slot)
    )
    return [SlotRow.model_validate(row) for row in rows]


async def add_risk(
    session: AsyncSession, org_id: uuid.UUID, cr_id: str, risk: NewRisk
) -> RiskRow:
    row = RiskAssessmentTable(org_id=org_id, cr_id=cr_id, **risk.model_dump())
    session.add(row)
    await session.flush()
    await session.refresh(row)
    return RiskRow.model_validate(row)


async def latest_risk(session: AsyncSession, cr_id: str) -> RiskRow | None:
    row = await session.scalar(
        select(RiskAssessmentTable)
        .where(RiskAssessmentTable.cr_id == cr_id)
        .order_by(RiskAssessmentTable.id.desc())
        .limit(1)
    )
    return RiskRow.model_validate(row) if row else None


async def open_run(  # noqa: PLR0913 - one column each
    session: AsyncSession,
    *,
    org_id: uuid.UUID,
    cr_id: str,
    agent: str,
    version: str,
    model: str,
    purpose: str | None = None,
) -> AgentRunRow:
    """Record a stage run as requested: queued now, finished by ``finish_run``."""
    row = AgentRunTable(
        org_id=org_id,
        cr_id=cr_id,
        agent=agent,
        version=version,
        model=model,
        purpose=purpose,
    )
    session.add(row)
    await session.flush()
    await session.refresh(row)
    return AgentRunRow.model_validate(row)


TITLER = "LOGIQ.titler"
"""``agent_run.agent`` of the Titler's runs: recorded on the CR for their spend."""
MATCHER = "LOGIQ.matcher"
"""``agent_run.agent`` of the Matcher's runs (ADR 0014 §2): on the project, for their
spend."""
LINKER = "LOGIQ.linker"
"""``agent_run.agent`` of the Linker's runs (ADR 0016 §4): on the CR, for their spend."""
STAGE_AGENTS = frozenset({"LOGIQ"})
"""``agent_run.agent`` values whose runs drive the CR's run state (intake, re-reads and
exploration all record ``LOGIQ``). Every other run on a CR (the Titler, PROTOLAB, a
judge) is recorded for its spend but never counts as the latest stage run."""


async def latest_run(session: AsyncSession, cr_id: str) -> AgentRunRow | None:
    row = await session.scalar(
        select(AgentRunTable)
        .where(AgentRunTable.cr_id == cr_id, AgentRunTable.agent.in_(STAGE_AGENTS))
        .order_by(AgentRunTable.started_at.desc(), AgentRunTable.id.desc())
        .limit(1)
    )
    return AgentRunRow.model_validate(row) if row else None


async def list_runs(session: AsyncSession, cr_id: str) -> list[AgentRunRow]:
    """Every run on the CR, any agent, oldest first: the Timeline's costs."""
    rows = await session.scalars(
        select(AgentRunTable)
        .where(AgentRunTable.cr_id == cr_id)
        .order_by(AgentRunTable.started_at, AgentRunTable.id)
    )
    return [AgentRunRow.model_validate(row) for row in rows]


async def finish_run(
    session: AsyncSession, run_id: uuid.UUID, result: RunResult
) -> None:
    await session.execute(
        update(AgentRunTable)
        .where(AgentRunTable.id == run_id)
        .values(  # only what the result sets: a Stop keeps the purpose and tries
            ended_at=result.ended_at or datetime.now(UTC),
            **result.model_dump(exclude={"ended_at"}, exclude_unset=True),
        )
    )


async def unfinished_runs(session: AsyncSession) -> list[str]:
    """The CRs with a stage run requested and not finished: the worker's startup
    re-enqueue. Other runs on a CR (``STAGE_AGENTS``) never re-run its stage."""
    rows = await session.scalars(
        select(AgentRunTable.cr_id)
        .where(
            AgentRunTable.ended_at.is_(None),
            AgentRunTable.cr_id.is_not(None),
            AgentRunTable.agent.in_(STAGE_AGENTS),
        )
        .distinct()
        .order_by(AgentRunTable.cr_id)
    )
    return [cr_id for cr_id in rows if cr_id is not None]
