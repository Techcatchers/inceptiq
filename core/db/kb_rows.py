"""What the Knowledge base's reads return (ADR 0017 §2, §3): stored rows and grouped
counts, never a vector or a token."""

import uuid
from typing import Literal

from pydantic import AwareDatetime, JsonValue

from core.db.cr_rows import ContractRow, DecisionRow
from core.db.rows import Row

type Direction = Literal["in", "out"]
type KbNodeKind = Literal[
    "file",
    "symbol",
    "model",
    "module",
    "line_item",
    "list",
    "action",
    "issue",
    "component",
    "table",
]
"""``node.kind``'s check constraint, as a type (a test keeps the two equal)."""
type KbEdgeKind = Literal["calls", "contains", "imports", "implements", "reads"]
"""``edge.kind``'s check constraint, as a type."""


class StoredNode(Row):
    """A ``node`` as stored: signatures and docstrings, never a body."""

    id: int
    connection_id: uuid.UUID
    system: str
    object: str
    kind: KbNodeKind
    ref: str
    name: str
    symbol_kind: str | None
    path: str | None
    start_line: int | None
    end_line: int | None
    signature: str | None
    docstring: str | None
    language: str | None
    is_test: bool | None
    attrs: dict[str, JsonValue]
    source_version: str
    observed_at: AwareDatetime


class LinkCount(Row):
    """One entry's links of one kind, one way: how many, how many matched by name
    only, and how many join two languages."""

    direction: Direction
    kind: KbEdgeKind
    total: int
    heuristic: int
    cross_language: int


class Linked(Row):
    """A neighbour, with the link that reaches it."""

    direction: Direction
    kind: KbEdgeKind
    total: int
    """The group's size, before the cap."""
    heuristic: bool
    node: StoredNode


class StoredChunk(Row):
    text: str
    text_hash: str
    created_at: AwareDatetime


class ObjectKinds(Row):
    """One object's nodes or edges by kind, for one connection."""

    connection_id: uuid.UUID
    object: str
    kind: str
    count: int
    heuristic: int = 0
    cross_language: int = 0


class ObjectVersion(Row):
    connection_id: uuid.UUID
    object: str
    version: str
    nodes: int
    observed_at: AwareDatetime


class LineItem(Row):
    """A line item, as its chunk is built and checked."""

    connection_id: uuid.UUID
    object: str
    name: str
    attrs: dict[str, JsonValue]
    text_hash: str | None


class ObjectCounts(Row):
    """What deleting an object removes: its nodes, and by cascade their edges (either
    end) and chunks."""

    nodes: int
    edges: int
    chunks: int


class ListedContract(Row):
    contract: ContractRow
    title: str


class ListedDecision(Row):
    decision: DecisionRow
    by_name: str | None
    department_name: str | None
    project_id: uuid.UUID | None
    project_name: str | None
    """The deciding CR's project; null when that CR isn't stored (a seeded one)."""
    reuses: int
    """Questions of other CRs that reuse it."""


class Holder(Row):
    """A question that holds a decision, with its CR."""

    cr_id: str
    title: str
    cr_status: str
    question_id: str
    seq: int
    at: AwareDatetime
    """When it was asked, else when its CR was made (a reused question isn't asked)."""
