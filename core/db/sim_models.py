"""PROTOLAB's simulations and PACTIQ's contracts (ADR 0012 §7), created by migration
0011. Only ``core.db`` uses them; repositories return the pydantic models in
``cr_rows.py``, and ``core.cr`` parses the JSON columns into its own models.

A simulation's ID is ``SIM-0001``, from ``simulation_number_seq``. A contract is one
version per fingerprint of a CR among those not superseded. Signatures aren't columns: they're ``contract_signed``
events.
"""

import uuid
from datetime import datetime

from pydantic import JsonValue
from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Sequence,
    Text,
    Uuid,
    func,
)
from sqlalchemy import text as sql
from sqlalchemy.dialects.postgresql import ARRAY, JSONB
from sqlalchemy.orm import Mapped, mapped_column

from core.db.cr_models import EMPTY_LIST
from core.db.models import Base

SIMULATION_NUMBER = Sequence("simulation_number_seq", start=1, metadata=Base.metadata)


class SimulationTable(Base):
    """One PROTOLAB run for a CR at a fingerprint (ADR 0012 §4); a re-run adds a row."""

    __tablename__ = "simulation"
    __table_args__ = (
        CheckConstraint(
            "outcome IS NULL OR outcome IN ('ok', 'no_logic', 'schema_invalid', 'error')",
            name="outcome",
        ),
        CheckConstraint(
            "record_source = 'generated' OR record_source LIKE 'connection:%'",
            name="record_source",
        ),
        Index("ix_simulation_cr_id_fingerprint", "cr_id", "fingerprint"),
    )

    id: Mapped[str] = mapped_column(Text, primary_key=True)
    org_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("org.id", ondelete="CASCADE"))
    cr_id: Mapped[str] = mapped_column(ForeignKey("cr.id", ondelete="CASCADE"))
    fingerprint: Mapped[str] = mapped_column(Text)
    basis: Mapped[str | None] = mapped_column(Text)
    """The fingerprint without kept records (§4, migration 0014); null before it."""
    started_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    ended_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    outcome: Mapped[str | None] = mapped_column(Text)
    """Null while it runs."""
    error_kind: Mapped[str | None] = mapped_column(Text)
    frame: Mapped[dict[str, JsonValue] | None] = mapped_column(JSONB)
    """PROTOLAB's ``Frame``; null until one passed its checks."""
    records: Mapped[list[JsonValue]] = mapped_column(JSONB, server_default=EMPTY_LIST)
    """``[StoredRecord]``, rows included, so a run replays without the database."""
    record_source: Mapped[str] = mapped_column(Text, server_default="generated")
    """``generated`` or ``connection:<id>``."""
    runs: Mapped[list[JsonValue]] = mapped_column(JSONB, server_default=EMPTY_LIST)
    """``[Run]``, the k derivations."""
    cells: Mapped[dict[str, JsonValue] | None] = mapped_column(JSONB)
    """``Matrix``: the systems and each scenario-by-system cell's agreement."""
    canonical: Mapped[int | None] = mapped_column(Integer)
    """The canonical run's index in ``runs``."""
    guessed: Mapped[list[JsonValue]] = mapped_column(JSONB, server_default=EMPTY_LIST)
    refusals: Mapped[list[str] | None] = mapped_column(JSONB)
    """Why the frame was refused twice (``frame_invalid``), migration 0017; else null."""
    cases: Mapped[dict[str, JsonValue] | None] = mapped_column(JSONB)
    """Run 2's accepted cases and what was dropped (ADR 0012 §12.4), migration 0018."""
    evaluation: Mapped[dict[str, JsonValue] | None] = mapped_column(JSONB)
    """``StoredEvaluation``: the evaluator's two orders, or why none came back (§12.6)."""
    picks: Mapped[list[JsonValue] | None] = mapped_column(JSONB)
    """``[Pick]``, one per system (§12.7); null before 0018, read as ``canonical``."""
    agent_run_ids: Mapped[list[uuid.UUID]] = mapped_column(
        ARRAY(Uuid), server_default=sql("'{}'::uuid[]")
    )
    baselines: Mapped[list[JsonValue]] = mapped_column(JSONB, server_default=EMPTY_LIST)
    """``[{cr, version, system, refs}]``: the snapshot this run took (ADR 0015 §3)."""
    interim: Mapped[dict[str, JsonValue] | None] = mapped_column(JSONB)
    """The provisional view while the evaluator scores (ADR 0012 §12.15, migration
    0030): ``{frame, records, record_source, runs, cells, picks, cases,
    baselines}``. Only ``core.cr.sim_phase.as_shown`` reads it, and only while the
    row is open; the finish clears it, whatever the outcome."""


class ContractTable(Base):
    """One version of a CR's behaviour contract (ADR 0012 §4, §7)."""

    __tablename__ = "contract"
    __table_args__ = (
        Index(
            "uq_contract_cr_id_fingerprint",
            "cr_id",
            "fingerprint",
            unique=True,
            postgresql_where=sql("status <> 'superseded'"),
        ),
        CheckConstraint(
            "status IN ('in_sign_off', 'signed', 'superseded')", name="status"
        ),
    )

    cr_id: Mapped[str] = mapped_column(
        ForeignKey("cr.id", ondelete="CASCADE"), primary_key=True
    )
    version: Mapped[int] = mapped_column(Integer, primary_key=True)
    org_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("org.id", ondelete="CASCADE"))
    fingerprint: Mapped[str] = mapped_column(Text)
    simulation_id: Mapped[str] = mapped_column(
        ForeignKey("simulation.id", ondelete="RESTRICT")
    )
    code_hash: Mapped[str] = mapped_column(Text)
    """The sha256 of the canonical run's code."""
    behaviour: Mapped[dict[str, JsonValue]] = mapped_column(JSONB)
    params: Mapped[list[JsonValue]] = mapped_column(JSONB, server_default=EMPTY_LIST)
    decisions: Mapped[list[JsonValue]] = mapped_column(JSONB, server_default=EMPTY_LIST)
    drafts: Mapped[list[JsonValue]] = mapped_column(JSONB, server_default=EMPTY_LIST)
    """``[ContractDraft]``: changes and assertions where the logic lives (§3b)."""
    proposed: Mapped[list[JsonValue]] = mapped_column(JSONB, server_default=EMPTY_LIST)
    """``[ProposedPin]``: the proposed objects the canonical run reads, per system."""
    systems: Mapped[list[JsonValue]] = mapped_column(JSONB, server_default=EMPTY_LIST)
    """``[TouchedSystem]``: the systems touched, risk's count too (§9, migration 0013)."""
    untouched: Mapped[list[JsonValue]] = mapped_column(JSONB, server_default=EMPTY_LIST)
    signer_departments: Mapped[list[uuid.UUID]] = mapped_column(
        ARRAY(Uuid), server_default=sql("'{}'::uuid[]")
    )
    signer_people: Mapped[list[uuid.UUID]] = mapped_column(
        ARRAY(Uuid), server_default=sql("'{}'::uuid[]")
    )
    approved_alone: Mapped[bool] = mapped_column(Boolean, server_default=sql("false"))
    approved_alone_level: Mapped[str | None] = mapped_column(Text)
    unmatched_floors: Mapped[list[JsonValue]] = mapped_column(
        JSONB, server_default=EMPTY_LIST
    )
    """ADR 0014 §4: the signer set, ``approved_alone`` with its level, and the floors
    (``{floor, area, verdict}``) whose area matched no department, all frozen at build."""
    status: Mapped[str] = mapped_column(Text, server_default="in_sign_off")
    conformance: Mapped[dict[str, JsonValue] | None] = mapped_column(JSONB)
    conformance_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    signed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    inherits: Mapped[list[JsonValue]] = mapped_column(JSONB, server_default=EMPTY_LIST)
    """The baselines it inherits and their results, frozen at build (ADR 0015 §5)."""
