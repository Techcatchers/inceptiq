"""Departments and business users (ADR 0014 §1), created by migration 0016. Only
``core.db`` uses them; repositories return the pydantic models in ``people_rows.py``.

Departments are one org-wide list; business users are per project, each a person
(the username or email is ``person.login``) in one or more departments, signing off
for each or not.
"""

import uuid
from datetime import datetime

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy import text as sql
from sqlalchemy.orm import Mapped, mapped_column

from core.db.models import Base

VERDICTS = "('department', 'none', 'ambiguous')"


def _now() -> Mapped[datetime]:
    return mapped_column(DateTime(timezone=True), server_default=func.now())


class DepartmentTable(Base):
    __tablename__ = "department"
    __table_args__ = (
        Index(
            "uq_department_org_id_name", "org_id", func.lower(sql("name")), unique=True
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid7)
    org_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("org.id", ondelete="CASCADE"))
    name: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = _now()


class BusinessUserTable(Base):
    __tablename__ = "business_user"
    __table_args__ = (UniqueConstraint("project_id", "person_id"),)

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid7)
    org_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("org.id", ondelete="CASCADE"))
    project_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("project.id", ondelete="CASCADE")
    )
    person_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("person.id"))
    added_by: Mapped[str] = mapped_column(Text)
    """The INCEPTIQ login that added them."""
    added_at: Mapped[datetime] = _now()


class BusinessUserDepartmentTable(Base):
    """At least one per business user: code checks it (422)."""

    __tablename__ = "business_user_department"

    business_user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("business_user.id", ondelete="CASCADE"), primary_key=True
    )
    department_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("department.id", deferrable=True, initially="DEFERRED"),
        primary_key=True,
    )
    """A department someone holds can't be deleted, checked at commit rather than
    RESTRICT's at once: deleting the org cascades to the department before this row,
    in one transaction."""
    signs_off: Mapped[bool] = mapped_column(Boolean, server_default=sql("false"))


class AreaDepartmentTable(Base):
    """LOGIQ's Matcher's cache per ``(project, area)`` (ADR 0014 §2), valid while
    ``names_hash`` matches the project's candidate departments."""

    __tablename__ = "area_department"
    __table_args__ = (CheckConstraint(f"verdict IN {VERDICTS}", name="verdict"),)

    project_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("project.id", ondelete="CASCADE"), primary_key=True
    )
    area: Mapped[str] = mapped_column(Text, primary_key=True)
    names_hash: Mapped[str] = mapped_column(Text)
    verdict: Mapped[str] = mapped_column(Text)
    department_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("department.id", ondelete="CASCADE")
    )
    agent_run_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("agent_run.id", ondelete="SET NULL")
    )
    decided_at: Mapped[datetime] = _now()
