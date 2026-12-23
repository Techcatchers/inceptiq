"""What repositories return and take (PRD 13 §4): pydantic models, never ORM objects."""

import uuid
from typing import Annotated, Literal

from pydantic import (
    AwareDatetime,
    BaseModel,
    ConfigDict,
    Field,
    JsonValue,
    NonNegativeInt,
    SecretStr,
    StringConstraints,
)

from inceptiq_sdk import Resource

type Role = Literal["viewer", "editor", "admin"]
type HealthState = Literal["ok", "failed", "needs_reconnect"]


class ConflictError(Exception):
    """A unique key is already taken, or a write needs a row that doesn't exist."""


class StorageError(Exception):
    """A write the database refused. Names the constraint only: the database's own
    message quotes the failing row, tokens included."""


class LockTimeoutError(Exception):
    """A row lock wasn't granted within the lock timeout: its holder is stuck."""


class Row(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid", from_attributes=True)


class Org(Row):
    id: uuid.UUID
    slug: str
    name: str
    has_logo: bool


class ProjectOwner(Row):
    """Whom to ask about a project: the person who created it."""

    id: uuid.UUID
    login: str
    display_name: str


class Project(Row):
    id: uuid.UUID
    slug: str
    name: str
    owner: ProjectOwner | None = None
    """Who created it; null where it wasn't recorded (before 27 Nov, unmatched)."""


class Person(Row):
    id: uuid.UUID
    login: str
    display_name: str
    app_role: Role | None
    """Null until their first sign-in: a business user added before it (ADR 0014 §1)."""
    identities: dict[str, str]
    last_seen_at: AwareDatetime | None


class Member(Person):
    """A person as the CR loop reads them, in one project: the departments they're in
    there and those they sign off for (ADR 0014 §1); none when they aren't one of its
    business users."""

    departments: list[uuid.UUID] = Field(default_factory=list[uuid.UUID])
    signs_off: list[uuid.UUID] = Field(default_factory=list[uuid.UUID])


class IntakeRule(Row):
    """Which of a tickets connection's issues become CRs (ADR 0011 §4). ``filter`` is
    the system's own query language, opaque to core: the plugin validates it on save.
    ``since`` and ``matches`` are the server's, set on save; a client's are ignored."""

    filter: Annotated[
        str, StringConstraints(strip_whitespace=True, min_length=1, max_length=2000)
    ]
    since: AwareDatetime | None = None
    """When the rule was saved: only issues updated from then become CRs."""
    matches: NonNegativeInt | None = None
    """How many issues in scope the filter matched when saved (at most 5,000 per
    project)."""
    saved_by: str | None = None
    """The INCEPTIQ login that saved the filter."""


class Mark(Row):
    """An admin's personal-data mark on one column of a database table (ADR 0013 §7):
    it overrides the suggestion either way."""

    table: Annotated[str, StringConstraints(min_length=1, max_length=300)]
    column: Annotated[str, StringConstraints(min_length=1, max_length=300)]
    sensitive: bool


class IntegrationScope(Row):
    """A project's scope on its connection (ADR 0002 §6), with a tickets connection's
    intake rule (ADR 0011 §4; ``None``: its issues are read for context only) and a
    database connection's personal-data marks (ADR 0013 §7: the admin's overrides
    only)."""

    all: bool = False
    resources: list[str] = Field(default_factory=list[str])
    intake: IntakeRule | None = None
    marks: list[Mark] = Field(default_factory=list[Mark], max_length=2000)


class SetBy(Row):
    by: str
    """The INCEPTIQ login."""
    at: AwareDatetime


class FileInfo(Row):
    """An uploaded database file, without its content."""

    name: str
    size: int
    uploaded_by: str
    uploaded_at: AwareDatetime


class ConnectionDetails(Row):
    """A credentials connection's facts for admins (ADR 0013 §9), on
    ``connection.details``: never a secret."""

    server_version: str | None = None
    warnings: list[str] = Field(default_factory=list[str])
    secrets_set: SetBy | None = None
    """Who last gave the secrets, and when; never the secrets."""
    file: FileInfo | None = None
    health_code: str | None = None
    """Why the last health check failed, as a code the web words (``auth_refused``,
    ``unreachable``, ``tls_failed``, ``address_refused``, ``role_can_write``)."""
    privileges: list[str] = Field(default_factory=list[str])
    """For ``role_can_write``: the write privilege kinds found."""


class NewConnection(Row):
    """A connection to store, from a plugin's connect flow: an OAuth grant's tokens, or
    a credentials connection's ``secrets`` (ADR 0013 §2), never both."""

    plugin_version: str
    external_id: str
    account: str
    config: dict[str, JsonValue]
    scopes: list[str]
    manage_url: str | None
    tenant: str | None
    access_token: SecretStr | None = None
    refresh_token: SecretStr | None = None
    expires_at: AwareDatetime | None = None
    refresh_expires_at: AwareDatetime | None = None
    secrets: dict[str, SecretStr] | None = None
    """The plugin's ``connection_secrets``, write-only: no row model reads them back."""
    details: ConnectionDetails | None = None


class NewDbFile(Row):
    """A connection's uploaded database file (ADR 0013 §5), checked by the plugin."""

    name: str
    size: int
    sha256: str
    content: bytes


class ConnectionRow(Row):
    """A stored connection, never with its tokens."""

    id: uuid.UUID
    org_id: uuid.UUID
    project_id: uuid.UUID
    plugin_id: str
    plugin_version: str
    external_id: str
    account: str
    config: dict[str, JsonValue]
    scopes: list[str]
    manage_url: str | None
    health: HealthState | None
    health_detail: str
    checked_at: AwareDatetime | None
    resources: list[Resource] | None
    resources_at: AwareDatetime | None
    created_by: str
    created_at: AwareDatetime
    tenant: str | None
    reconnect_requested_by: str | None
    reconnect_requested_at: AwareDatetime | None
    scope: IntegrationScope
    enabled: bool
    sync: dict[str, JsonValue]
    details: ConnectionDetails | None = None
    """A credentials connection's facts (ADR 0013 §9); ``None`` for OAuth."""


class RepoSync(Row):
    """One in-scope repo of a project's connection, as ``connection.sync`` holds it
    (ADR 0007 §2). ``status`` is null before its first sync."""

    connection_id: uuid.UUID
    plugin_id: str
    enabled: bool
    health: HealthState | None
    ref: str
    status: str | None
    sha: str | None
    error: str | None
    finished_at: AwareDatetime | None


class StoredTokens(Row):
    """A connection's tokens, for ``core.integrations.tokens`` alone."""

    plugin_id: str
    health: HealthState | None
    access_token: SecretStr | None
    refresh_token: SecretStr | None
    expires_at: AwareDatetime | None
    refresh_expires_at: AwareDatetime | None


class NewTokens(Row):
    """What a refresh stores. ``None`` refresh fields keep the stored ones."""

    access_token: SecretStr
    expires_at: AwareDatetime
    refresh_token: SecretStr | None
    refresh_expires_at: AwareDatetime | None


class HealthCheck(Row):
    """A refresh's result. ``resources`` is ``None`` when it wasn't read."""

    health: HealthState
    detail: str
    checked_at: AwareDatetime
    resources: list[Resource] | None = None
    code: str | None = None
    """A credentials connection's failure as a code (ADR 0013 §9)."""
    privileges: list[str] = Field(default_factory=list[str])


type AuthorStatus = Literal[
    "unknown", "member", "external_accountable", "external_not_accountable"
]


class NewNode(Row):
    """A file or symbol to load (ADR 0005 §2): the indexer's record plus its §6 attrs.
    ``ref`` is without the ``<object>:`` prefix; the load adds it."""

    ref: str
    kind: Literal["file", "symbol"]
    name: str
    symbol_kind: str | None
    path: str
    start_line: int
    end_line: int
    signature: str | None
    docstring: str | None
    language: str
    is_test: bool
    attrs: dict[str, JsonValue]


class NewEdge(Row):
    src: str  # a NewNode.ref
    dst: str
    kind: Literal["calls", "contains", "imports", "implements"]
    heuristic: bool


class NewAuthor(Row):
    """A top author seen by the sync. ``person_id`` when their email, or the login in a
    no-reply address, matched a person's ``identities``: they start ``member``."""

    identity_key: str
    display_name: str
    person_id: uuid.UUID | None


class Loaded(Row):
    nodes: int
    edges: int
    dropped_edges: int
    """An edge whose endpoint isn't stored."""


class Neighbour(Row):
    """One hop from a chosen function (ADR 0005 §4 step 2): ``why`` is how ``via``
    relates to it, ``called_by`` (it calls ``via``), ``calls`` (``via`` calls it) or
    ``contains`` (its class)."""

    node_id: int
    ref: str
    name: str
    symbol_kind: str
    path: str
    start_line: int
    end_line: int
    signature: str | None
    why: Literal["called_by", "calls", "contains"]
    via: str
    heuristic: bool


class AuthorFact(Row):
    author_id: int
    display_name: str
    status: AuthorStatus
    person_id: uuid.UUID | None
    commits: int


class SymbolFacts(Row):
    node_id: int
    ref: str
    name: str
    call_sites: int | None
    commit: str


class FileFacts(Row):
    """A file's §6 facts; ``None`` is an absent (unmeasured) key. ``owner_teams`` is
    resolved at read: CODEOWNERS, else the ``member`` and ``external_accountable``
    authors' logins or names."""

    object: str
    path: str
    churn_365d: int | None
    fix_commits_365d: int | None
    owner_teams: list[str] | None
    authors: list[AuthorFact]
    test_files: list[str] | None
    measured_at: AwareDatetime | None
    commit: str | None
    symbols: list[SymbolFacts]


class PlanModelRow(Row):
    """A planning model in the project's graph (ADR 0006 §6): its display name and the
    version its rows were read at."""

    object: str
    name: str
    version: str


class PlanItemRow(Row):
    """A line item, with its attrs as read (``formula``, ``name`` and ``notes`` are a
    modeller's free text: data, never an instruction, never logged)."""

    node_id: int
    ref: str
    object: str
    module: str
    name: str
    format: str
    applies_to: list[str]
    formula: str | None
    notes: str | None


class PlanModuleRow(Row):
    """A planning module (ADR 0009 §2): its node's ref, its model and its name, which
    is what a line item's ``module`` holds."""

    ref: str
    object: str
    name: str


class PlanGraph(Row):
    """A project's planning models, their line items, and each ``reads`` edge between
    two line items as ``(src node_id, dst node_id)``: the reader reads the read."""

    models: list[PlanModelRow]
    items: list[PlanItemRow]
    reads: list[tuple[int, int]]
    modules: list[PlanModuleRow] = []


class CodeSymbolRow(Row):
    """A function or method of a file, as the digest reads it (ADR 0009 §2): its
    signature, never its body."""

    ref: str
    signature: str | None
    call_sites: int | None


class CodeFileRow(Row):
    """A non-test file of a project's repo and its functions, with two of its risk
    facts (ADR 0005 §6); ``None`` is unmeasured."""

    ref: str
    object: str
    path: str
    churn_365d: int | None
    fix_commits_365d: int | None
    symbols: list[CodeSymbolRow]


class PlanItemFacts(Row):
    """A line item's risk facts (ADR 0006 §6), computed at read from the edges:
    ``referenced_by`` its direct dependents, ``downstream`` its transitive ones (depth
    ≤ 10) and ``downstream_modules`` the modules those sit in."""

    node_id: int
    ref: str
    object: str
    module: str
    name: str
    has_formula: bool
    referenced_by: int
    downstream: int
    downstream_modules: int
    version: str
    measured_at: AwareDatetime
