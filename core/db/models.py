"""The ORM tables (ADR 0002 §1, ADR 0003 §6). Only ``core.db`` uses them: repositories
return the pydantic models in ``rows.py``. Migration 0001 creates the tables; 0002 moves
connections onto projects, with their tokens, and drops ``project_integration``. 0004
adds the code graph (``node``, ``edge``) and ``code_author`` (ADR 0005 §2 and §6); 0005
lets the graph hold planning models (ADR 0006 §3); 0006 adds ``chunk`` (ADR 0006 §6);
0010 lets it hold ticket projects' issues and components (ADR 0011 §7); 0015 lets it
hold a database's tables, gives a connection its ``secrets`` and adds ``db_file`` (ADR
0013 §10); 0016 adds departments and business users (``people_models.py``, ADR 0014
§1) and drops the people's roles and the org's domains.
"""

import uuid
from datetime import datetime
from typing import Any

from pydantic import JsonValue
from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Identity,
    Index,
    Integer,
    LargeBinary,
    MetaData,
    Text,
    UniqueConstraint,
    cast,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import ARRAY, JSONB
from sqlalchemy.dialects.postgresql import base as postgres
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column
from sqlalchemy.types import UserDefinedType

NAMING_CONVENTION = {
    "ix": "ix_%(table_name)s_%(column_0_N_name)s",
    "uq": "uq_%(table_name)s_%(column_0_N_name)s",
    "ck": "ck_%(table_name)s_%(constraint_name)s",
    "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
    "pk": "pk_%(table_name)s",
}
EMPTY_ARRAY = text("'{}'::text[]")
EMPTY_OBJECT = text("'{}'::jsonb")
ROLES = "('viewer', 'editor', 'admin')"
HEALTH = "('ok', 'failed', 'needs_reconnect')"
NODE_KINDS = (
    "('file', 'symbol', 'model', 'module', 'line_item', 'list', 'action', 'issue',"
    " 'component', 'table')"
)
CODE_COLUMNS = (
    "kind NOT IN ('file', 'symbol') OR (path IS NOT NULL AND start_line IS NOT NULL"
    " AND end_line IS NOT NULL AND language IS NOT NULL AND is_test IS NOT NULL)"
)
"""A file or a symbol keeps its code-only columns; a planning row has none."""
EDGE_KINDS = "('calls', 'contains', 'imports', 'implements', 'reads')"
AUTHOR_STATUS = (
    "('unknown', 'member', 'external_accountable', 'external_not_accountable')"
)


EMBEDDING_DIMENSIONS = 3072
"""The ``embed`` alias's vector width (``chunk.embedding``)."""


class Vector(UserDefinedType[list[float]]):
    """pgvector's ``vector(n)``, bound and read as its text form ``[x,y,…]``.

    Note: the few lines of pgvector-python's type, without the dependency."""

    cache_ok = True

    def __init__(self, dim: int) -> None:
        self.dim = dim

    def get_col_spec(self, **kw: Any) -> str:
        del kw
        return f"public.vector({self.dim})"  # the extension's schema: never on a path

    def bind_expression(self, bindvalue: Any) -> Any:
        return cast(bindvalue, self)

    def bind_processor(self, dialect: Any):  # inferred: SQLAlchemy's protocol
        del dialect

        def bind(value: list[float] | None) -> str | None:
            return None if value is None else f"[{','.join(map(str, value))}]"

        return bind

    def result_processor(self, dialect: Any, coltype: object):
        del dialect, coltype

        def read(value: str | None) -> list[float] | None:
            return None if value is None else [float(x) for x in value[1:-1].split(",")]

        return read


# So reflection (and the migration check) knows the type.
for _name in (
    "vector",
    "public.vector",
):  # as reflected with public on the path, or off
    postgres.ischema_names[_name] = Vector  # pyright: ignore[reportUnknownMemberType]


class Base(DeclarativeBase):
    metadata = MetaData(naming_convention=NAMING_CONVENTION)


def _id() -> Mapped[uuid.UUID]:
    return mapped_column(primary_key=True, default=uuid.uuid7)


def _org_id() -> Mapped[uuid.UUID]:
    return mapped_column(ForeignKey("org.id", ondelete="CASCADE"))


def _texts() -> Mapped[list[str]]:
    return mapped_column(ARRAY(Text), server_default=EMPTY_ARRAY)


def _json() -> Mapped[dict[str, JsonValue]]:
    return mapped_column(JSONB, server_default=EMPTY_OBJECT)


def _when() -> Mapped[datetime | None]:
    return mapped_column(DateTime(timezone=True))


class OrgTable(Base):
    """One row per deployment for the MVP: the unique index on ``(true)`` allows one."""

    __tablename__ = "org"
    __table_args__ = (
        Index("uq_org_singleton", text("(true)"), unique=True),
        CheckConstraint(
            "(logo IS NULL) = (logo_media_type IS NULL)", name="logo_has_type"
        ),
    )

    id: Mapped[uuid.UUID] = _id()
    slug: Mapped[str] = mapped_column(Text)
    name: Mapped[str] = mapped_column(Text)
    logo: Mapped[bytes | None] = mapped_column(LargeBinary)
    logo_media_type: Mapped[str | None] = mapped_column(Text)
    settings: Mapped[dict[str, JsonValue]] = _json()


class ProjectTable(Base):
    """``slug`` is made by the server from the name and never changes; the name is the
    only label anyone sees, unique in the org, trimmed and in any case (ADR 0014 §1)."""

    __tablename__ = "project"
    __table_args__ = (
        UniqueConstraint("org_id", "slug"),
        Index(
            "uq_project_org_id_name",
            "org_id",
            func.lower(func.btrim(text("name"))),
            unique=True,
        ),
    )

    id: Mapped[uuid.UUID] = _id()
    org_id: Mapped[uuid.UUID] = _org_id()
    slug: Mapped[str] = mapped_column(Text)
    name: Mapped[str] = mapped_column(Text)
    settings: Mapped[dict[str, JsonValue]] = _json()
    created_by: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("person.id", ondelete="SET NULL")
    )
    """Who created it, its owner on the business profile; null where not recorded."""


class PersonTable(Base):
    """A login, from auth or added by the business as a project's business user (ADR
    0014 §1). ``app_role`` mirrors auth, null until the first sign-in; the rest belongs
    to the profile."""

    __tablename__ = "person"
    __table_args__ = (
        Index(
            "uq_person_org_id_lower_login",
            "org_id",
            func.lower(text("login")),
            unique=True,
        ),
        CheckConstraint(f"app_role IS NULL OR app_role IN {ROLES}", name="app_role"),
    )

    id: Mapped[uuid.UUID] = _id()
    org_id: Mapped[uuid.UUID] = _org_id()
    login: Mapped[str] = mapped_column(Text)
    display_name: Mapped[str] = mapped_column(Text)
    app_role: Mapped[str | None] = mapped_column(Text)
    identities: Mapped[dict[str, JsonValue]] = _json()
    """``{"<plugin_id>": "<login there>", "email": "<sha256 of the address>"}``."""
    last_seen_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class ConnectionTable(Base):
    """A project's connection to one system: the authorizing user's grant, with their
    tokens and the project's scope (ADR 0003 §2 and §3). One per (project, plugin).

    Note: the tokens are plaintext, for local synthetic data only. Sealing at rest
    is parked with the production layer (ADR 0003, Rejected #1).
    """

    __tablename__ = "connection"
    __table_args__ = (
        UniqueConstraint("project_id", "plugin_id"),
        CheckConstraint(f"health IN {HEALTH}", name="health"),
    )

    id: Mapped[uuid.UUID] = _id()
    org_id: Mapped[uuid.UUID] = _org_id()
    project_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("project.id", ondelete="CASCADE")
    )
    plugin_id: Mapped[str] = mapped_column(Text)
    plugin_version: Mapped[str] = mapped_column(Text)
    external_id: Mapped[str] = mapped_column(Text)
    """The authorizing user in the system."""
    account: Mapped[str] = mapped_column(Text)
    config: Mapped[dict[str, JsonValue]] = _json()
    scopes: Mapped[list[str]] = _texts()
    manage_url: Mapped[str | None] = mapped_column(Text)
    health: Mapped[str | None] = mapped_column(Text)
    """``ok``, ``failed`` or ``needs_reconnect``; null until the first check."""
    health_detail: Mapped[str] = mapped_column(Text, server_default="")
    checked_at: Mapped[datetime | None] = _when()
    resources: Mapped[list[JsonValue] | None] = mapped_column(JSONB)
    resources_at: Mapped[datetime | None] = _when()
    created_by: Mapped[str] = mapped_column(Text)
    """The INCEPTIQ login that connected it."""
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    tenant: Mapped[str | None] = mapped_column(Text)
    """The account or tenant the user signed in to, when the system has one."""
    reconnect_requested_by: Mapped[str | None] = mapped_column(Text)
    """Who asked an admin to reconnect, while ``needs_reconnect``."""
    reconnect_requested_at: Mapped[datetime | None] = _when()
    access_token: Mapped[str | None] = mapped_column(Text)
    refresh_token: Mapped[str | None] = mapped_column(Text)
    expires_at: Mapped[datetime | None] = _when()
    """When the access token expires."""
    refresh_expires_at: Mapped[datetime | None] = _when()
    """When the refresh token expires; null when the system doesn't say."""
    scope: Mapped[dict[str, JsonValue]] = mapped_column(
        JSONB, server_default=text("""'{"all": false, "resources": []}'::jsonb""")
    )
    enabled: Mapped[bool] = mapped_column(Boolean, server_default=text("false"))
    sync: Mapped[dict[str, JsonValue]] = _json()
    secrets: Mapped[str | None] = mapped_column(Text)
    """A credentials connection's secret fields, as a JSON object (ADR 0013 §2):
    plaintext like the tokens, read only by ``repos/connections.read_secrets``."""
    details: Mapped[dict[str, JsonValue] | None] = mapped_column(JSONB)
    """A credentials connection's facts for admins (``rows.ConnectionDetails``):
    the server's version, warning codes, who set the secrets, the file's name and
    size. Never a secret."""


class DbFileTable(Base):
    """A connection's uploaded database file (ADR 0013 §5, §10), at most 20 MB. Kept off
    ``connection`` so the file never rides along on a connection read; it goes with
    its connection."""

    __tablename__ = "db_file"

    connection_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("connection.id", ondelete="CASCADE"), primary_key=True
    )
    org_id: Mapped[uuid.UUID] = _org_id()
    name: Mapped[str] = mapped_column(Text)
    size: Mapped[int] = mapped_column(BigInteger)
    sha256: Mapped[str] = mapped_column(Text)
    content: Mapped[bytes] = mapped_column(LargeBinary)
    uploaded_by: Mapped[str] = mapped_column(Text)
    uploaded_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )


class NodeTable(Base):
    """A file or a symbol of one repo (ADR 0005 §2), a planning model's model,
    module, line item, list or action (ADR 0006 §3, migration 0005), or a ticket
    project's issue or component (ADR 0011 §2, migration 0010), whose code-only
    columns are null. ``attrs`` holds §6's risk facts for code (an unmeasured fact is
    an absent key) and a line item's formula. Signatures and docstrings, never
    bodies."""

    __tablename__ = "node"
    __table_args__ = (
        UniqueConstraint("project_id", "system", "ref"),
        Index(None, "project_id", "path"),
        CheckConstraint(f"kind IN {NODE_KINDS}", name="kind"),
        CheckConstraint(CODE_COLUMNS, name="code_columns"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    org_id: Mapped[uuid.UUID] = _org_id()
    project_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("project.id", ondelete="CASCADE")
    )
    connection_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("connection.id", ondelete="CASCADE")
    )
    system: Mapped[str] = mapped_column(Text)
    """The plugin ID."""
    object: Mapped[str] = mapped_column(Text)
    """The repo, ``owner/name``, or the planning model, ``<workspace>/<model>``."""
    kind: Mapped[str] = mapped_column(Text)
    ref: Mapped[str] = mapped_column(Text)
    """``<object>:<path>`` or ``<object>:<path>#<qualified_name>`` (repeats ``~2``…);
    a planning node's is the plugin's, ``<object>:<kind>/<id>`` or ``<object>``."""
    name: Mapped[str] = mapped_column(Text)
    symbol_kind: Mapped[str | None] = mapped_column(Text)
    path: Mapped[str | None] = mapped_column(Text)
    start_line: Mapped[int | None] = mapped_column(Integer)
    end_line: Mapped[int | None] = mapped_column(Integer)
    signature: Mapped[str | None] = mapped_column(Text)
    docstring: Mapped[str | None] = mapped_column(Text)
    language: Mapped[str | None] = mapped_column(Text)
    is_test: Mapped[bool | None] = mapped_column(Boolean)
    attrs: Mapped[dict[str, JsonValue]] = _json()
    source_version: Mapped[str] = mapped_column(Text)
    """The commit SHA."""
    observed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class EdgeTable(Base):
    __tablename__ = "edge"
    __table_args__ = (
        Index(None, "dst", "kind"),
        CheckConstraint(f"kind IN {EDGE_KINDS}", name="kind"),
    )

    project_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("project.id", ondelete="CASCADE")
    )
    src: Mapped[int] = mapped_column(
        ForeignKey("node.id", ondelete="CASCADE"), primary_key=True
    )
    dst: Mapped[int] = mapped_column(
        ForeignKey("node.id", ondelete="CASCADE"), primary_key=True
    )
    kind: Mapped[str] = mapped_column(Text, primary_key=True)
    attrs: Mapped[dict[str, JsonValue]] = _json()
    """``{"heuristic": true}`` for a fuzzy or instance-method resolution."""
    source_version: Mapped[str] = mapped_column(Text)


class CodeAuthorTable(Base):
    """A commit author, org-scoped (ADR 0005 §6). Never the email: ``identity_key`` is
    sha256 of ``f"{org_id}:{email}"``, trimmed and lowercased."""

    __tablename__ = "code_author"
    __table_args__ = (
        UniqueConstraint("org_id", "identity_key"),
        CheckConstraint(f"status IN {AUTHOR_STATUS}", name="status"),
        CheckConstraint(
            "(status = 'member') = (person_id IS NOT NULL)", name="member_has_person"
        ),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    org_id: Mapped[uuid.UUID] = _org_id()
    identity_key: Mapped[str] = mapped_column(Text)
    display_name: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(Text, server_default="unknown")
    person_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("person.id"))
    decided_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("person.id"))
    """Null when the sync matched the email to a person."""
    decided_at: Mapped[datetime | None] = _when()
    decision_id: Mapped[str | None] = mapped_column(Text)


class ChunkTable(Base):
    """An embedded text (PRD 05 §2, ADR 0006 §6), for now one per planning line item:
    ``text`` is ``plan.chunk_text``'s, ``text_hash`` ``plan.chunk_hash``'s (the embedding
    model and the text), so an unchanged line item is never embedded again. It goes with its node, and its project.

    No ANN index: pgvector's HNSW and IVFFlat stop at 2,000 dimensions, and an exact
    cosine scan over a project's line items (about 45 in the sandbox) is instant.
    Note: ``halfvec(3072)`` or a Matryoshka cut to 1,536 if an index is ever
    needed."""

    __tablename__ = "chunk"

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    project_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("project.id", ondelete="CASCADE")
    )
    node_id: Mapped[int | None] = mapped_column(
        ForeignKey("node.id", ondelete="CASCADE"), unique=True
    )
    """The embedded graph node; null is for a later document chunk."""
    text: Mapped[str] = mapped_column(Text)
    text_hash: Mapped[str] = mapped_column(Text)
    embedding: Mapped[list[float]] = mapped_column(Vector(EMBEDDING_DIMENSIONS))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
