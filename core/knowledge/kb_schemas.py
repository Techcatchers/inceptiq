"""The Knowledge base's response shapes for the index and contracts (ADR 0017 §2).
Strict: frozen, no extra keys. No source body, no embedding vector, no token or
secret is ever a field."""

import uuid
from typing import Literal

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, JsonValue

from core.db.kb_rows import KbEdgeKind, KbNodeKind

type KbDirection = Literal["in", "out"]


class Schema(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class KbNode(Schema):
    """An entry: the index's row, never its body."""

    id: int
    kind: KbNodeKind
    name: str
    ref: str
    system: str
    """The plugin ID."""
    object: str
    """The repo, planning model, ticket project or table it came from."""
    path: str | None
    start_line: int | None
    end_line: int | None
    symbol_kind: str | None
    is_test: bool | None
    source_version: str
    """The commit, revision or version it was read at."""
    observed_at: AwareDatetime


class KbNodePage(Schema):
    items: list[KbNode]
    total: int
    """Every entry the filters match, across pages."""
    next_cursor: str | None


class KbSourceRef(Schema):
    """Where an entry came from, and a link to its lines at the version read."""

    connection_id: uuid.UUID
    plugin_id: str
    object: str
    version: str
    path: str | None
    lines: list[int] = Field(max_length=2)
    """``[start, end]``; empty when the entry has no lines."""
    observed_at: AwareDatetime
    url: str | None
    """The plugin's link at ``version``; null when it can't link."""


class KbChunk(Schema):
    """The text a line item's embedding is of (never the vector)."""

    text: str
    created_at: AwareDatetime
    stale: bool | None
    """The text or the embedding model changed since: the next sync embeds it again.
    Null when the entry's attrs don't parse, so it can't be checked."""


class KbLink(Schema):
    direction: KbDirection
    kind: KbEdgeKind
    total: int
    heuristic: int
    """How many were matched by name only."""


class KbFinding(Schema):
    """A neutral, code-made finding on an entry's ``calls``: "All 4 calls resolve by
    name only, 3 of them to TypeScript files"."""

    kind: Literal["name_only", "cross_language"]
    direction: KbDirection
    count: int
    of: int
    """The entry's ``calls`` that way, all of them."""


class UsedInContract(Schema):
    cr: str
    version: int
    status: str
    system: str
    """The contract's label for the system that touches the entry."""


class UsedInExploration(Schema):
    cr: str
    title: str


class UsedIn(Schema):
    """Where the entry's ref is used (ADR 0017 §2): ADR 0016's areas join once its
    ``exploration.link`` is on main."""

    contracts: list[UsedInContract]
    explorations: list[UsedInExploration]
    """Each CR whose latest ``ok`` exploration chose it."""


class KbEntry(Schema):
    node: KbNode
    signature: str | None
    docstring: str | None
    attrs: dict[str, JsonValue]
    """As stored: a line item's formula and notes, a table's columns and its sample
    rows (admins only, ADR 0013 §7), a file's risk counts, an issue's fields."""
    source: KbSourceRef
    chunk: KbChunk | None
    links: list[KbLink]
    findings: list[KbFinding]
    used_in: UsedIn


class KbNeighbour(KbNode):
    heuristic: bool
    """The link was matched by name only."""


class KbNeighbourGroup(Schema):
    direction: KbDirection
    kind: KbEdgeKind
    total: int
    """The group's size; ``nodes`` holds at most ``per_group`` of them."""
    nodes: list[KbNeighbour]


class KbNeighbours(Schema):
    groups: list[KbNeighbourGroup]


class KbContractSystem(Schema):
    id: str
    label: str
    roles: list[str]
    refs: list[str]
    """What the contract touches there."""


class KbContract(Schema):
    """A contract version as the Contracts tab lists it; the detail is the Contract
    page (``get_contract``)."""

    cr: str
    title: str
    version: int
    status: Literal["in_sign_off", "signed", "superseded"]
    created_at: AwareDatetime
    signed_at: AwareDatetime | None
    approved_alone: bool
    systems: list[KbContractSystem]
    decisions: int
    scenarios: int
    """The behaviour's kept outcomes."""
    signers: int
    """The departments and people who sign it."""


class KbContractPage(Schema):
    items: list[KbContract]
    total: int
    next_cursor: str | None
