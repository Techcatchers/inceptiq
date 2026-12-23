"""A small synthetic planning model as a plugin would export it (ADR 0006 §2): a model
node, its modules, line items with valid attrs, ``contains`` and ``reads`` edges. Made
up names only."""

from collections.abc import Sequence
from datetime import UTC, datetime

from pydantic import JsonValue

from core.db.rows import PlanGraph, PlanItemRow, PlanModelRow
from inceptiq_sdk import Batch, Edge, EdgeKind, Node, NodeRef, Provenance
from inceptiq_sdk.planning import LineItemAttrs, PlanKind, ReadAttrs

SYSTEM = "toy"
WHEN = datetime(2026, 11, 12, 9, tzinfo=UTC)
type Item = tuple[str, str, str, str | None]
"""``(id, module, name, formula)``."""
ITEMS: list[Item] = [
    ("i1", "DAT Sales", "Amount at Close", None),
    ("i2", "DAT Sales", "Credit Total", None),
    (
        "i3",
        "CALC Commission",
        "Basis",
        "DAT Sales.Amount at Close - DAT Sales.Credit Total",
    ),
    ("i4", "CALC Commission", "Rate", None),
    ("i5", "CALC Commission", "Payout", "Basis * Rate"),
    ("i6", "REP Totals", "Paid", "CALC Commission.Payout[SUM: Rep]"),
    ("i7", "REP Totals", "Headline", "Paid"),
]
READS = [
    ("i3", "i1"),
    ("i3", "i2"),
    ("i5", "i3"),
    ("i5", "i4"),
    ("i6", "i5"),
    ("i7", "i6"),
]


def batch(
    ref: str,
    version: str,
    *,
    items: Sequence[Item] = ITEMS,
    reads: Sequence[tuple[str, str]] = READS,
    name: str = "Comp Model",
) -> Batch:
    """One model's export; every ref is ``<ref>:<kind>/<id>``, the model's ``ref``."""
    seen = Provenance(
        source_system=SYSTEM, source_ref=ref, source_version=version, observed_at=WHEN
    )

    def node(
        kind: PlanKind, id_: str, label: str, attrs: dict[str, JsonValue] | None = None
    ) -> Node:
        return Node(
            kind=kind,
            ref=f"{ref}:{kind}/{id_}",
            name=label,
            attrs=attrs or {},
            provenance=seen,
        )

    def edge(
        kind: EdgeKind, src: str, dst: str, attrs: dict[str, JsonValue] | None = None
    ) -> Edge:
        return Edge(
            kind=kind,
            src=NodeRef(system=SYSTEM, ref=src),
            dst=NodeRef(system=SYSTEM, ref=dst),
            attrs=attrs or {},
            provenance=seen,
        )

    modules = sorted({module for _, module, _, _ in items})
    nodes = [Node(kind=PlanKind.MODEL, ref=ref, name=name, attrs={}, provenance=seen)]
    nodes += [node(PlanKind.MODULE, m, m) for m in modules]
    nodes += [
        node(
            PlanKind.LINE_ITEM,
            id_,
            label,
            LineItemAttrs(module=module, formula=formula, format="Number").model_dump(
                mode="json"
            ),
        )
        for id_, module, label, formula in items
    ]
    item = f"{ref}:{PlanKind.LINE_ITEM}/"
    edges = [
        edge(EdgeKind.CONTAINS, f"{ref}:{PlanKind.MODULE}/{module}", f"{item}{id_}")
        for id_, module, _, _ in items
    ]
    operand = ReadAttrs(roles=["operand"]).model_dump(
        mode="json", exclude_defaults=True
    )
    edges += [
        edge(EdgeKind.READS, f"{item}{s}", f"{item}{d}", operand) for s, d in reads
    ]
    return Batch(nodes=nodes, edges=edges)


A, B = "w1/ma", "w1/mb"


def graph() -> PlanGraph:
    """``ITEMS`` as model A (``Comp Model``) in memory, as ``plan_graph`` reads it,
    plus model B (``Budget Model``) with one line item, Credit Notes."""
    ids = {id_: n for n, (id_, *_) in enumerate(ITEMS, 1)}
    items = [
        PlanItemRow(
            node_id=ids[id_],
            ref=f"{A}:line_item/{id_}",
            object=A,
            module=module,
            name=name,
            format="Number",
            applies_to=[],
            formula=formula,
            notes="set by finance" if id_ == "i4" else None,
        )
        for id_, module, name, formula in ITEMS
    ]
    items.append(
        PlanItemRow(
            node_id=100,
            ref=f"{B}:line_item/x",
            object=B,
            module="DAT Budget",
            name="Credit Notes",
            format="Number",
            applies_to=[],
            formula=None,
            notes="a provision, not a deal credit",
        )
    )
    return PlanGraph(
        models=[
            PlanModelRow(object=A, name="Comp Model", version="v1"),
            PlanModelRow(object=B, name="Budget Model", version="v9"),
        ],
        items=items,
        reads=[(ids[s], ids[d]) for s, d in READS],
    )
