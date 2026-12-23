"""Planning models as nodes and edges (ADR 0006 §2): no new record classes, typed attrs.

A planning plugin returns its model's structure from ``export_config`` as ``Node``s of
the kinds below and ``contains`` and ``reads`` ``Edge``s. It builds each node's attrs
from the model for its kind (``model_dump(mode="json")``); core validates them on read
with ``check`` (and a ``reads`` edge's with ``check_edge``), and so does the testkit.
Refs are the system's own IDs, so a rename keeps the row.

The kinds are one namespace for every plugin: any plugin's node of kind ``line_item``,
``list`` or ``action`` must carry these attrs, whatever its category.
"""

from enum import StrEnum
from typing import Literal

from pydantic import Field, ValidationError

from inceptiq_sdk.errors import PluginContractError, describe
from inceptiq_sdk.records import Edge, EdgeKind, Node, Record, Str1


class PlanKind(StrEnum):
    MODEL = "model"
    MODULE = "module"
    LINE_ITEM = "line_item"
    LIST = "list"
    ACTION = "action"


KINDS = frozenset(kind.value for kind in PlanKind)


class LineItemAttrs(Record):
    """A calculation or input row of a module."""

    module: Str1
    """The module's display name."""
    formula: str | None
    """As the system displays it; ``None`` for an input. Free text: never logged."""
    format: Str1
    summary: str | None = None
    applies_to: list[str] = Field(default_factory=list[str])
    """The dimensions' display names."""
    time_scale: str | None = None
    versions: str | None = None
    is_summary: bool = False
    code: str | None = None
    notes: str | None = None


class ListProperty(Record):
    name: Str1
    format: str | None = None


class ListAttrs(Record):
    """A dimension. Its items are never read, only how many there are."""

    properties: list[ListProperty] = Field(default_factory=list[ListProperty])
    parent: str | None = None
    """The parent list's display name, for a list in a hierarchy."""
    item_count: int = 0
    numbered: bool = False
    production_data: bool = False


class ActionAttrs(Record):
    action_type: Literal["import", "export", "process", "other"]
    subtype: str = ""


Role = Literal["operand", "lookup", "select", "aggregate"]


class ReadAttrs(Record):
    """A ``reads`` edge's attrs: a line item reads the line item or list its formula
    names. Dumped with ``exclude_defaults``, so absent keys mean the defaults."""

    roles: list[Role] = Field(default_factory=list[Role])
    """Empty when only the system reported the pair (``via``)."""
    properties: list[str] = Field(default_factory=list[str])
    """The list properties read, for a list."""
    items: list[str] = Field(default_factory=list[str])
    """The list items named, for a list (``SELECT``, or as a value)."""
    heuristic: bool = False
    """Found by the plugin's formula scan and not confirmed by the system."""
    via: str | None = None
    """Reported by the system and not found by the scan, such as ``referenced_by``."""


ATTRS: dict[str, type[Record]] = {
    PlanKind.LINE_ITEM: LineItemAttrs,
    PlanKind.LIST: ListAttrs,
    PlanKind.ACTION: ActionAttrs,
}
"""The kinds with typed attrs. ``model`` and ``module`` nodes carry free attrs."""


def check(node: Node) -> Record | None:
    """``node``'s attrs as its kind's model, or ``None`` for a kind without one.

    Raises:
        PluginContractError: The attrs don't fit. The message names fields, never
            values: a formula or a name may hold anything.
    """
    model = ATTRS.get(node.kind)
    if model is None:
        return None
    try:
        return model.model_validate(node.attrs)
    except ValidationError as exc:
        msg = f"{node.kind} {node.ref}: attrs: {describe(exc)}"
        raise PluginContractError(msg) from None


def check_edge(edge: Edge, src_kind: str) -> ReadAttrs | None:
    """A ``reads`` edge's attrs as ``ReadAttrs`` when its source (of kind ``src_kind``)
    is a planning node; ``None`` for any other edge, such as code's.

    Raises:
        PluginContractError: The attrs don't fit; the message names fields only.
    """
    if edge.kind is not EdgeKind.READS or src_kind not in KINDS:
        return None
    try:
        return ReadAttrs.model_validate(edge.attrs)
    except ValidationError as exc:
        msg = f"reads {edge.src.ref}: attrs: {describe(exc)}"
        raise PluginContractError(msg) from None
