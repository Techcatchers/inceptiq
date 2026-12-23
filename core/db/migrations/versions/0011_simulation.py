"""PROTOLAB's simulations and PACTIQ's contracts (ADR 0012 §7): ``simulation``, one row
per run for a CR and fingerprint (``SIM-0001``, from ``simulation_number_seq``), with
the frame, the records, the k runs and the cells as JSON; and ``contract``, one version
per fingerprint of a CR among those not superseded (a fingerprint can come back: an
answer changed, then changed back), pinned to a simulation and its canonical run's code hash.

A contract's simulation can't be deleted from under it (``RESTRICT``). And an example
may belong to one CR (``example.cr_id``, a user's record kept into the contract); null
is a project-wide seeded example.

The downgrade drops both tables and the sequence, rows and all, and the CR-scoped
examples' column (those rows stay, project-wide).

Revision ID: 0011
Revises: 0010
Created: 2026-11-15
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0011"
down_revision: str | None = "0010"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

NUMBER = "simulation_number_seq"
JSON = postgresql.JSONB(astext_type=sa.Text())
LIVE = "uq_contract_cr_id_fingerprint"
NOT_SUPERSEDED = "status <> 'superseded'"


def _now(name: str) -> sa.Column[sa.DateTime]:
    return sa.Column(
        name,
        sa.DateTime(timezone=True),
        server_default=sa.text("now()"),
        nullable=False,
    )


def _texts(name: str) -> sa.Column[postgresql.ARRAY[sa.Text]]:
    return sa.Column(
        name,
        postgresql.ARRAY(sa.Text()),
        server_default=sa.text("'{}'::text[]"),
        nullable=False,
    )


def upgrade() -> None:
    op.execute(sa.schema.CreateSequence(sa.Sequence(NUMBER, start=1)))
    op.create_table(
        "simulation",
        sa.Column("id", sa.Text(), nullable=False),
        sa.Column("org_id", sa.Uuid(), nullable=False),
        sa.Column("cr_id", sa.Text(), nullable=False),
        sa.Column("fingerprint", sa.Text(), nullable=False),
        _now("started_at"),
        sa.Column("ended_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("outcome", sa.Text(), nullable=True),
        sa.Column("error_kind", sa.Text(), nullable=True),
        sa.Column("frame", JSON, nullable=True),
        sa.Column(
            "records", JSON, server_default=sa.text("'[]'::jsonb"), nullable=False
        ),
        sa.Column(
            "record_source", sa.Text(), server_default="generated", nullable=False
        ),
        sa.Column("runs", JSON, server_default=sa.text("'[]'::jsonb"), nullable=False),
        sa.Column("cells", JSON, nullable=True),
        sa.Column("canonical", sa.Integer(), nullable=True),
        sa.Column(
            "guessed", JSON, server_default=sa.text("'[]'::jsonb"), nullable=False
        ),
        sa.Column(
            "agent_run_ids",
            postgresql.ARRAY(sa.Uuid()),
            server_default=sa.text("'{}'::uuid[]"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "outcome IS NULL OR outcome IN ('ok', 'schema_invalid', 'error')",
            name=op.f("ck_simulation_outcome"),
        ),
        sa.CheckConstraint(
            "record_source = 'generated' OR record_source LIKE 'connection:%'",
            name=op.f("ck_simulation_record_source"),
        ),
        sa.ForeignKeyConstraint(
            ["cr_id"],
            ["cr.id"],
            name=op.f("fk_simulation_cr_id_cr"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["org_id"],
            ["org.id"],
            name=op.f("fk_simulation_org_id_org"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_simulation")),
    )
    op.create_index(
        "ix_simulation_cr_id_fingerprint",
        "simulation",
        ["cr_id", "fingerprint"],
        unique=False,
    )
    op.create_table(
        "contract",
        sa.Column("cr_id", sa.Text(), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("org_id", sa.Uuid(), nullable=False),
        sa.Column("fingerprint", sa.Text(), nullable=False),
        sa.Column("simulation_id", sa.Text(), nullable=False),
        sa.Column("code_hash", sa.Text(), nullable=False),
        sa.Column("behaviour", JSON, nullable=False),
        sa.Column(
            "params", JSON, server_default=sa.text("'[]'::jsonb"), nullable=False
        ),
        sa.Column(
            "decisions", JSON, server_default=sa.text("'[]'::jsonb"), nullable=False
        ),
        _texts("signers"),
        _texts("consulted"),
        sa.Column("status", sa.Text(), server_default="in_sign_off", nullable=False),
        sa.Column("conformance", JSON, nullable=True),
        sa.Column("conformance_at", sa.DateTime(timezone=True), nullable=True),
        _now("created_at"),
        sa.Column("signed_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint(
            "status IN ('in_sign_off', 'signed', 'superseded')",
            name=op.f("ck_contract_status"),
        ),
        sa.ForeignKeyConstraint(
            ["cr_id"], ["cr.id"], name=op.f("fk_contract_cr_id_cr"), ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(
            ["org_id"],
            ["org.id"],
            name=op.f("fk_contract_org_id_org"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["simulation_id"],
            ["simulation.id"],
            name=op.f("fk_contract_simulation_id_simulation"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("cr_id", "version", name=op.f("pk_contract")),
    )
    op.create_index(
        LIVE,
        "contract",
        ["cr_id", "fingerprint"],
        unique=True,
        postgresql_where=sa.text(NOT_SUPERSEDED),
    )
    op.add_column("example", sa.Column("cr_id", sa.Text(), nullable=True))
    op.create_foreign_key(
        op.f("fk_example_cr_id_cr"),
        "example",
        "cr",
        ["cr_id"],
        ["id"],
        ondelete="CASCADE",
    )
    op.create_index(op.f("ix_example_cr_id"), "example", ["cr_id"], unique=False)


def downgrade() -> None:
    op.drop_index(op.f("ix_example_cr_id"), table_name="example")
    op.drop_constraint(op.f("fk_example_cr_id_cr"), "example", type_="foreignkey")
    op.drop_column("example", "cr_id")
    op.drop_index(LIVE, table_name="contract", postgresql_where=sa.text(NOT_SUPERSEDED))
    op.drop_table("contract")
    op.drop_index("ix_simulation_cr_id_fingerprint", table_name="simulation")
    op.drop_table("simulation")
    op.execute(sa.schema.DropSequence(sa.Sequence(NUMBER)))
