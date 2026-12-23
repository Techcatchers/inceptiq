"""The change-request tables (ADR 0004 §2), created by migration 0003. Only ``core.db``
uses them; repositories return the pydantic models in ``cr_rows.py``.

Every table has ``org_id``; text IDs are prefixed (``CR-1044``, ``Q-1044-01``,
``D-0143``); times are ``timestamptz``. ``event`` is insert-only: a trigger raises on
UPDATE and DELETE (ADR 0004 §10 row 10).
"""

import uuid
from datetime import datetime

from pydantic import JsonValue
from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    DateTime,
    Float,
    ForeignKey,
    ForeignKeyConstraint,
    Identity,
    Index,
    Integer,
    Sequence,
    SmallInteger,
    Text,
    UniqueConstraint,
    Uuid,
    func,
)
from sqlalchemy import text as sql
from sqlalchemy.dialects.postgresql import ARRAY, JSONB
from sqlalchemy.orm import Mapped, mapped_column

from core.db.models import Base

CR_NUMBER = Sequence("cr_number_seq", start=1044, metadata=Base.metadata)
DECISION_NUMBER = Sequence("decision_number_seq", start=143, metadata=Base.metadata)
EMPTY_ARRAY = sql("'{}'::text[]")
EMPTY_LIST = sql("'[]'::jsonb")
EMPTY_OBJECT = sql("'{}'::jsonb")


def _org_id() -> Mapped[uuid.UUID]:
    return mapped_column(ForeignKey("org.id", ondelete="CASCADE"))


def _cr_id() -> Mapped[str]:
    return mapped_column(ForeignKey("cr.id", ondelete="CASCADE"), index=True)


def _now() -> Mapped[datetime]:
    return mapped_column(DateTime(timezone=True), server_default=func.now())


def _when() -> Mapped[datetime | None]:
    return mapped_column(DateTime(timezone=True))


def _json() -> Mapped[dict[str, JsonValue]]:
    return mapped_column(JSONB, server_default=EMPTY_OBJECT)


def _list() -> Mapped[list[JsonValue]]:
    return mapped_column(JSONB, server_default=EMPTY_LIST)


def _texts() -> Mapped[list[str]]:
    return mapped_column(ARRAY(Text), server_default=EMPTY_ARRAY)


def _uuids() -> Mapped[list[uuid.UUID]]:
    return mapped_column(ARRAY(Uuid), server_default=sql("'{}'::uuid[]"))


def _department() -> Mapped[uuid.UUID | None]:
    return mapped_column(ForeignKey("department.id"))


EXTERNAL = (
    "(external_system IS NULL) = (external_key IS NULL)"
    " AND (external_key IS NULL) = (external_url IS NULL)"
)
"""ADR 0011 §5: a CR's ticket is all three columns or none."""
ARCHIVED = "(archived_at IS NULL) = (archived_by IS NULL)"
"""Archived: when and by whom, both or neither."""
FOLLOWS = "(follows_id IS NULL) = (follows_version IS NULL)"
"""A follow-up pins the parent's closed contract version (ADR 0015 §7): both or neither."""


class CrTable(Base):
    __tablename__ = "cr"
    __table_args__ = (
        UniqueConstraint("project_id", "idempotency_key"),
        CheckConstraint(EXTERNAL, name="external_all_or_none"),
        CheckConstraint(ARCHIVED, name="archived_both_or_none"),
        CheckConstraint(FOLLOWS, name="follows_both_or_none"),
        ForeignKeyConstraint(
            ["follows_id", "follows_version"],
            ["contract.cr_id", "contract.version"],
            use_alter=True,
            deferrable=True,  # at commit, so a cascade takes a parent and its
            initially="DEFERRED",  # follow-up together (ADR 0015 §7)
        ),
        Index(
            "uq_cr_external",
            "project_id",
            "external_system",
            "external_key",
            unique=True,
            postgresql_where=sql("external_key IS NOT NULL"),
        ),
    )

    id: Mapped[str] = mapped_column(Text, primary_key=True)
    org_id: Mapped[uuid.UUID] = _org_id()
    project_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("project.id", ondelete="CASCADE"), index=True
    )
    title: Mapped[str] = mapped_column(Text)
    text: Mapped[str] = mapped_column(Text)
    change_type: Mapped[str | None] = mapped_column(Text)
    status: Mapped[str] = mapped_column(Text)
    """Cached from ``event``; the same transaction writes both."""
    status_at: Mapped[datetime] = _now()
    card_version: Mapped[int] = mapped_column(Integer, server_default=sql("0"))
    fingerprint: Mapped[str | None] = mapped_column(Text)
    facts: Mapped[dict[str, JsonValue]] = _json()
    """LOGIQ's four cited facts, ``{name: {value, quote}}``: the risk evidence."""
    owner_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("person.id"))
    idempotency_key: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = _now()
    from_suggestion_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("suggestion.id", ondelete="SET NULL", use_alter=True)
    )
    """The starter suggestion the request began from (ADR 0009 §6); ``use_alter``
    breaks the cycle cr → suggestion → agent_run → cr."""
    auto_route_departments: Mapped[list[uuid.UUID]] = _uuids()
    """Departments whose rule questions go straight to their sign-off people (ADR
    0010 §4, ADR 0014 §1)."""
    auto_route_people: Mapped[list[uuid.UUID]] = _uuids()
    """People the requester mentioned at creation: tagged, and asked their departments'
    rule questions."""
    external_system: Mapped[str | None] = mapped_column(Text)
    """The ticket the CR came from (ADR 0011 §5): its plugin ID…"""
    external_key: Mapped[str | None] = mapped_column(Text)
    """…its key, unique per project and system…"""
    external_url: Mapped[str | None] = mapped_column(Text)
    """…and where a person opens it."""
    archived_at: Mapped[datetime | None] = _when()
    """Set while the requester has it archived: a reversible flag, not a status."""
    archived_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("person.id"))
    follows_id: Mapped[str | None] = mapped_column(
        ForeignKey("cr.id", deferrable=True, initially="DEFERRED"), index=True
    )
    """The approved CR this follow-up changes (ADR 0015 §2)…"""
    follows_version: Mapped[int | None] = mapped_column(Integer)
    """…and its closed contract version, as the requester saw it."""


class EventTable(Base):
    __tablename__ = "event"

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    org_id: Mapped[uuid.UUID] = _org_id()
    cr_id: Mapped[str] = _cr_id()
    type: Mapped[str] = mapped_column(Text)
    from_status: Mapped[str | None] = mapped_column(Text)
    to_status: Mapped[str | None] = mapped_column(Text)
    at: Mapped[datetime] = _now()
    actor: Mapped[str] = mapped_column(Text)
    """``person:<uuid>`` or ``agent:LOGIQ@0.2.0``."""
    reason: Mapped[str | None] = mapped_column(Text)
    evidence: Mapped[list[str]] = _texts()
    data: Mapped[dict[str, JsonValue]] = _json()


class CardSlotTable(Base):
    __tablename__ = "card_slot"

    cr_id: Mapped[str] = mapped_column(
        ForeignKey("cr.id", ondelete="CASCADE"), primary_key=True
    )
    slot: Mapped[str] = mapped_column(Text, primary_key=True)
    org_id: Mapped[uuid.UUID] = _org_id()
    state: Mapped[str] = mapped_column(Text)
    value: Mapped[str | None] = mapped_column(Text)
    label: Mapped[str] = mapped_column(Text)
    confidence: Mapped[float] = mapped_column(Float)
    sources: Mapped[list[JsonValue]] = _list()


class DecisionTable(Base):
    __tablename__ = "decision"
    __table_args__ = (Index(None, "org_id", "key"),)

    id: Mapped[str] = mapped_column(Text, primary_key=True)
    org_id: Mapped[uuid.UUID] = _org_id()
    cr_id: Mapped[str | None] = mapped_column(Text)
    """The CR that decided it. No foreign key: a decision outlives its CR, and a seeded
    one names a CR from before INCEPTIQ (``CR-0991``)."""
    key: Mapped[str] = mapped_column(Text)
    scope: Mapped[dict[str, JsonValue]] = _json()
    value: Mapped[str] = mapped_column(Text)
    department_id: Mapped[uuid.UUID | None] = _department()
    """Whose decision it is; null is the requester's (ADR 0014 §1)."""
    decided_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("person.id"))
    decided_at: Mapped[datetime] = _now()
    valid_from: Mapped[datetime | None] = _when()
    valid_until: Mapped[datetime | None] = _when()
    superseded_by: Mapped[str | None] = mapped_column(Text)
    given_against: Mapped[dict[str, JsonValue]] = _json()
    status: Mapped[str] = mapped_column(Text, server_default="confirmed")
    rules: Mapped[JsonValue | None] = mapped_column(JSONB)


class DecisionEventTable(Base):
    """An admin's retire or supersede of a decision (ADR 0017 §5), created by migration
    0024. Insert only by convention, as ``answer``: no repository updates or deletes
    it. Not on ``event``, whose ``cr_id`` is required: a decision outlives its CR."""

    __tablename__ = "decision_event"
    __table_args__ = (CheckConstraint("type IN ('retired')", name="type"),)

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    org_id: Mapped[uuid.UUID] = _org_id()
    decision_id: Mapped[str] = mapped_column(ForeignKey("decision.id"), index=True)
    type: Mapped[str] = mapped_column(Text)
    actor: Mapped[uuid.UUID] = mapped_column(ForeignKey("person.id"))
    reason: Mapped[str] = mapped_column(Text)
    data: Mapped[dict[str, JsonValue]] = _json()
    """``{superseded_by}``."""
    at: Mapped[datetime] = _now()


class QuestionTable(Base):
    __tablename__ = "question"
    __table_args__ = (UniqueConstraint("cr_id", "seq"),)

    id: Mapped[str] = mapped_column(Text, primary_key=True)
    org_id: Mapped[uuid.UUID] = _org_id()
    cr_id: Mapped[str] = _cr_id()
    seq: Mapped[int] = mapped_column(Integer)
    key: Mapped[str] = mapped_column(Text)
    scope: Mapped[dict[str, JsonValue]] = _json()
    text: Mapped[str] = mapped_column(Text)
    detector: Mapped[str] = mapped_column(Text)
    why: Mapped[str] = mapped_column(Text)
    blocking: Mapped[bool] = mapped_column(Boolean)
    options: Mapped[list[JsonValue]] = _list()
    """``[{id, text, rules, consequence}]`` (ADR 0004 §6)."""
    department_id: Mapped[uuid.UUID | None] = _department()
    """The department that decides; null is the requester's (ADR 0014 §3)."""
    assignee_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("person.id"))
    """The department member a sign-off person assigned it to (ADR 0014 §3)."""
    routed_to: Mapped[list[uuid.UUID]] = mapped_column(
        ARRAY(Uuid), server_default=sql("'{}'::uuid[]")
    )
    """Person IDs; empty when nobody holds the authority role."""
    routing_reason: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(Text)
    asked_at: Mapped[datetime | None] = _when()
    decision_id: Mapped[str | None] = mapped_column(ForeignKey("decision.id"))
    given_against: Mapped[dict[str, JsonValue]] = _json()


class AnswerTable(Base):
    """Insert only by convention: a changed answer is a new row."""

    __tablename__ = "answer"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid7)
    org_id: Mapped[uuid.UUID] = _org_id()
    question_id: Mapped[str] = mapped_column(
        ForeignKey("question.id", ondelete="CASCADE"), index=True
    )
    person_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("person.id"))
    option_id: Mapped[str | None] = mapped_column(Text)
    other_text: Mapped[str | None] = mapped_column(Text)
    card_version: Mapped[int] = mapped_column(Integer)
    at: Mapped[datetime] = _now()


class RiskAssessmentTable(Base):
    __tablename__ = "risk_assessment"

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    org_id: Mapped[uuid.UUID] = _org_id()
    cr_id: Mapped[str] = _cr_id()
    fingerprint: Mapped[str] = mapped_column(Text)
    phase: Mapped[str] = mapped_column(Text)
    impact: Mapped[int] = mapped_column(Integer)
    likelihood: Mapped[int] = mapped_column(Integer)
    level: Mapped[str] = mapped_column(Text)
    drivers: Mapped[list[JsonValue]] = _list()
    floors: Mapped[list[JsonValue]] = _list()
    unmeasured: Mapped[list[str]] = _texts()
    duration_estimate: Mapped[str] = mapped_column(Text)
    at: Mapped[datetime] = _now()


class AgentRunTable(Base):
    """One per stage run. Opened when the stage is queued, closed when it finishes. A
    run with no CR (the Suggester, ADR 0009 §5) has ``project_id`` instead."""

    __tablename__ = "agent_run"
    __table_args__ = (
        CheckConstraint(
            "outcome IS NULL OR outcome IN ('ok', 'schema_invalid', 'error')",
            name="outcome",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid7)
    org_id: Mapped[uuid.UUID] = _org_id()
    cr_id: Mapped[str | None] = mapped_column(
        ForeignKey("cr.id", ondelete="CASCADE"), index=True
    )
    project_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("project.id", ondelete="CASCADE")
    )
    agent: Mapped[str] = mapped_column(Text)
    version: Mapped[str] = mapped_column(Text)
    model: Mapped[str] = mapped_column(Text)
    """The alias, never a provider's model ID."""
    prompt_hash: Mapped[str | None] = mapped_column(Text)
    tokens_in: Mapped[int] = mapped_column(Integer, server_default=sql("0"))
    tokens_out: Mapped[int] = mapped_column(Integer, server_default=sql("0"))
    cost_microusd: Mapped[int] = mapped_column(BigInteger, server_default=sql("0"))
    """Model cost in millionths of a dollar: an integer, as money always is."""
    trace_id: Mapped[str | None] = mapped_column(Text)
    started_at: Mapped[datetime] = _now()
    ended_at: Mapped[datetime | None] = _when()
    outcome: Mapped[str | None] = mapped_column(Text)
    error_kind: Mapped[str | None] = mapped_column(Text)
    purpose: Mapped[str | None] = mapped_column(Text)
    run: Mapped[int | None] = mapped_column(SmallInteger)
    tries: Mapped[int] = mapped_column(SmallInteger, server_default=sql("1"))
    refusals: Mapped[int] = mapped_column(SmallInteger, server_default=sql("0"))
    timed: Mapped[bool] = mapped_column(Boolean, server_default=sql("true"))
    refused: Mapped[list[str] | None] = mapped_column(JSONB)
    """Why each reply was refused (migration 0029): it can quote model output, so
    admins only (the Timeline's call), never logged."""


class ExampleTable(Base):
    __tablename__ = "example"

    project_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("project.id", ondelete="CASCADE"), primary_key=True
    )
    id: Mapped[str] = mapped_column(Text, primary_key=True)
    org_id: Mapped[uuid.UUID] = _org_id()
    kind: Mapped[str] = mapped_column(Text)
    title: Mapped[str] = mapped_column(Text)
    inputs: Mapped[dict[str, JsonValue]] = _json()
    """One engine ``Scenario``."""
    readings: Mapped[list[JsonValue]] = _list()
    """``[{id, title, note, rules}]``."""
    exercises: Mapped[list[str]] = _texts()
    source: Mapped[str] = mapped_column(Text)
    cr_id: Mapped[str | None] = mapped_column(
        ForeignKey("cr.id", ondelete="CASCADE"), index=True
    )
    """The CR it was kept for (ADR 0012, migration 0011); null for a project-wide
    seeded example."""


class ExplorationTable(Base):
    """One per run of the explore stage (ADR 0007 §4), created by migration 0005. A
    re-run adds a row, so the earlier result stays. ``impact`` holds no function body:
    ``source`` is always null."""

    __tablename__ = "exploration"
    __table_args__ = (
        CheckConstraint(
            "outcome IS NULL OR outcome IN ('ok', 'error')", name="outcome"
        ),
        Index("ix_exploration_cr_id_id", "cr_id", "id"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    org_id: Mapped[uuid.UUID] = _org_id()
    cr_id: Mapped[str] = mapped_column(ForeignKey("cr.id", ondelete="CASCADE"))
    started_at: Mapped[datetime] = _now()
    ended_at: Mapped[datetime | None] = _when()
    outcome: Mapped[str | None] = mapped_column(Text)
    error_kind: Mapped[str | None] = mapped_column(Text)
    systems: Mapped[list[JsonValue]] = _list()
    """``[{connection_id, system, object, state, commit, error}]``, one per code repo."""
    impact: Mapped[list[JsonValue] | None] = mapped_column(JSONB)
    """``[{connection_id, impact}]``, one per ``done`` repo; null until mapped."""
    agent_run_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("agent_run.id", ondelete="SET NULL")
    )
    """The Explorer's run; null when it didn't run or its notes were reused."""
    notes: Mapped[list[JsonValue] | None] = mapped_column(JSONB)
    """LOGIQ's valid notes, copied when reused; null when it didn't read the code."""
    link: Mapped[dict[str, JsonValue] | None] = mapped_column(JSONB)
    """LOGIQ's Linker's checked areas and terms per repo (ADR 0016 §4, migration
    0026); null before it ran, or on a row from before it existed."""
    baselines: Mapped[list[JsonValue]] = _list()
    """``[{cr, version, system, refs}]``: the closed contracts it overlapped at its end
    (ADR 0015 §3), for the flag."""


class SuggestionTable(Base):
    """A starter suggestion for Home (ADR 0009 §5), created by migration 0008. Each run
    replaces the project's rows, except those used for a CR (provenance) or dismissed
    (the record of what not to show again)."""

    __tablename__ = "suggestion"
    __table_args__ = (
        CheckConstraint(
            "change_type IN ('config_value', 'logic_change', 'new_capability')",
            name="change_type",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid7)
    org_id: Mapped[uuid.UUID] = _org_id()
    project_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("project.id", ondelete="CASCADE"), index=True
    )
    text: Mapped[str] = mapped_column(Text)
    change_type: Mapped[str] = mapped_column(Text)
    why: Mapped[str] = mapped_column(Text)
    cites: Mapped[list[JsonValue]] = _list()
    """``[{ref, kind, label, parent}]``: the node and the names Home shows."""
    snapshot: Mapped[dict[str, JsonValue]] = _json()
    """The graph version it was made from: ``{<connection_id>:<ref>: sha}``."""
    agent_run_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("agent_run.id", ondelete="CASCADE")
    )
    created_at: Mapped[datetime] = _now()
    used_at: Mapped[datetime | None] = _when()
    dismissed_at: Mapped[datetime | None] = _when()


class NoticeStateTable(Base):
    """One person's state for one follow-up notice (ADR 0015 §13), created by migration
    0027. The notice is derived from the parent's ledger event; this is only seen (the
    bell's dot) and dismissed (Undo clears it).

    Note: one row per person per notice, no expiry; add one if the table grows."""

    __tablename__ = "notice_state"

    person_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("person.id", ondelete="CASCADE"), primary_key=True
    )
    event_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("event.id", ondelete="CASCADE"),
        primary_key=True,
        index=True,
    )
    org_id: Mapped[uuid.UUID] = _org_id()
    seen_at: Mapped[datetime | None] = _when()
    dismissed_at: Mapped[datetime | None] = _when()
