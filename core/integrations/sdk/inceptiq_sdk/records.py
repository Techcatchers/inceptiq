"""The records a plugin returns (ADR 0001 §1, PRD 05 §2-3).

Every record is frozen, rejects unknown fields, and carries its provenance. Core adds
``project_id``, ``label``, ``extracted_by`` and ``gcs_uri`` when it stores one; plugins
never set them. Money is integer cents and rates are basis points: neither
``Fact.value`` nor ``ProbeResult.output`` accepts a float, at any depth.
"""

import hashlib
from collections.abc import Callable
from enum import StrEnum
from typing import Annotated, Any, Self, cast

from pydantic import (
    AwareDatetime,
    BaseModel,
    ConfigDict,
    JsonValue,
    ModelWrapValidatorHandler,
    StrictBool,
    StrictInt,
    StrictStr,
    StringConstraints,
    ValidationError,
    computed_field,
    model_validator,
)

from inceptiq_sdk.errors import UpstreamError

Str1 = Annotated[str, StringConstraints(min_length=1)]
"""A non-empty string."""

type Value = StrictInt | StrictStr | StrictBool | list[Value] | dict[str, Value] | None
"""JSON without floats, so an amount can't arrive as ``2400.0``."""


class Record(BaseModel):
    """Base for every SDK model: frozen, and unknown fields are an error."""

    model_config = ConfigDict(frozen=True, extra="forbid")


class EdgeKind(StrEnum):
    """Edge kinds (PRD 05 §2, ADR 0002 §7). Closed: core's impact queries depend on
    them."""

    CALLS = "calls"
    READS = "reads"
    WRITES = "writes"
    FEEDS = "feeds"
    IMPORTS_INTO = "imports_into"
    OWNS = "owns"
    TAGGED = "tagged"
    DECIDED_BY = "decided_by"
    IMPLEMENTS = "implements"
    CONTAINS = "contains"
    IMPORTS = "imports"


class Provenance(Record):
    """Where a record came from (PRD 05 §3)."""

    source_system: Str1
    """The plugin's manifest ``id``."""
    source_ref: Str1
    """A stable ID or URL in the source system."""
    source_version: Str1
    """A commit SHA, export hash, schema hash or ``updatedAt``."""
    observed_at: AwareDatetime


class NodeRef(Record):
    """A pointer to a node. Identity is ``(system, ref)``, so edges may cross systems."""

    system: Str1
    ref: Str1


class Node(Record):
    """A thing in a system: a symbol, a property, a line item, a deal."""

    kind: Str1
    """Open-ended (PRD 05 §2 lists examples), so a string rather than an enum."""
    ref: Str1
    name: str
    domain: str | None = None
    attrs: dict[str, JsonValue] = {}
    provenance: Provenance


class Edge(Record):
    """A dependency between two nodes."""

    kind: EdgeKind
    src: NodeRef
    dst: NodeRef
    attrs: dict[str, JsonValue] = {}
    provenance: Provenance


class Fact(Record):
    """One observed value of a node, such as a deal's amount in cents."""

    node: NodeRef
    predicate: Str1
    value: Value
    provenance: Provenance


class Snapshot(Record):
    """A raw export, kept as evidence. JSON carries ``content`` as base64.

    ``sha256`` is computed from ``content``. A dump includes it, and revalidating one
    checks it, so a stored snapshot whose content changed fails to load.
    """

    model_config = ConfigDict(ser_json_bytes="base64", val_json_bytes="base64")

    object: Str1
    media_type: Str1
    content: bytes
    provenance: Provenance

    @computed_field
    @property
    def sha256(self) -> str:
        """The hex SHA-256 of ``content``."""
        return hashlib.sha256(self.content).hexdigest()

    # A wrap validator, not a before one: in JSON mode the input holds base64 text, and
    # only after the handler runs is ``content`` the bytes that were hashed.
    @model_validator(mode="wrap")
    @classmethod
    def _check_sha256(
        cls,
        data: Any,  # Any: whatever the caller passed; pydantic validates it
        handler: ModelWrapValidatorHandler[Self],
    ) -> Self:
        claimed: object = None
        if isinstance(data, dict) and "sha256" in data:
            fields = cast("dict[str, object]", data)  # unvalidated input
            claimed = fields["sha256"]
            data = {key: value for key, value in fields.items() if key != "sha256"}
        snapshot = handler(data)
        if claimed is not None and claimed != snapshot.sha256:
            msg = "sha256 doesn't match content"
            raise ValueError(msg)
        return snapshot


class ProbeResult(Record):
    """One probe: the inputs given and the outputs read back."""

    input: dict[str, JsonValue]
    output: dict[str, StrictInt | StrictStr | StrictBool | None]
    """Strict types, so ``2400.0`` is rejected rather than coerced: money is cents."""
    provenance: Provenance


class Batch(Record):
    """What ``export_config`` and ``export_transactions`` return.

    Note: lists, not streams. Move to an async iterator when one export outgrows
    memory.
    """

    nodes: list[Node] = []
    edges: list[Edge] = []
    facts: list[Fact] = []
    snapshots: list[Snapshot] = []


def parse[T](
    validate: Callable[[JsonValue], T],
    payload: JsonValue,
    what: str,
    *,
    status: int | None = None,
) -> T:
    """Validate a raw payload: ``validate`` is a model's ``model_validate`` or a type
    adapter's ``validate_python``.

    Raises:
        UpstreamError: The system's answer changed shape. The error never quotes the
            payload, and pydantic's error isn't chained: either could hold a token.
    """
    try:
        return validate(payload)
    except ValidationError:
        msg = f"unexpected {what} payload"
        raise UpstreamError(status, msg) from None
