"""One model's structure payload (``source.structure``) -> planning nodes and edges
(ADR 0006 §2-§4). Pure: the same code runs live and recorded.

Refs are ``<workspace_id>/<model_id>:<kind>/<id>`` on Anaplan's IDs; the model node's
is ``<workspace_id>/<model_id>``. ``reads`` edges come from the formula scan,
cross-checked against each line item's ``referencedBy``. The model node's
``attrs.refs`` counts how that went. Errors never quote a name or a formula.
"""

from dataclasses import dataclass, field
from datetime import datetime

from pydantic import BaseModel, Field, JsonValue

from inceptiq_sdk import Batch, Edge, EdgeKind, Node, NodeRef, Provenance, UpstreamError
from inceptiq_sdk.planning import (
    ActionAttrs,
    LineItemAttrs,
    ListAttrs,
    ListProperty,
    PlanKind,
    ReadAttrs,
    Role,
)
from inceptiq_sdk.records import parse
from iq_anaplan.formula import Catalogue, references
from iq_anaplan.mapping import HIDDEN, SYSTEM, Model, model_attrs, split_ref

REFERENCED_BY = "referenced_by"


class _Payload(BaseModel):
    model_config = HIDDEN


class _Named(_Payload):
    id: str = ""
    name: str = ""


class LineItem(_Payload):
    module_id: str = Field(alias="moduleId")
    module_name: str = Field(alias="moduleName")
    id: str
    name: str
    formula: str = ""
    format: str
    applies_to: list[_Named] = Field(default=[], alias="appliesTo")
    referenced_by: list[_Named] = Field(default=[], alias="referencedBy")
    """Unverified (ADR 0006 task 0): the dependent line items, by ``id``."""
    version: _Named | None = None
    summary: str | None = None
    time_scale: str | None = Field(default=None, alias="timeScale")
    is_summary: bool = Field(default=False, alias="isSummary")
    code: str | None = None
    notes: str | None = None


class _Property(_Payload):
    name: str
    format: str | None = None


class ListMeta(_Payload):
    id: str
    name: str
    properties: list[_Property] = []
    parent: _Named | None = None
    item_count: int = Field(default=0, alias="itemCount")
    numbered: bool = Field(default=False, alias="numberedList")
    production_data: bool = Field(default=False, alias="productionData")


class _Action(_Payload):
    id: str
    name: str
    action_type: str | None = Field(default=None, alias="actionType")
    import_type: str | None = Field(default=None, alias="importType")
    export_type: str | None = Field(default=None, alias="exportType")


class _Year(_Payload):
    year: str | None = None


class _Calendar(_Payload):
    calendar_type: str | None = Field(default=None, alias="calendarType")
    fiscal_year: _Year | None = Field(default=None, alias="fiscalYear")


class Raw(_Payload):
    model: Model
    modules: list[_Named]
    line_items: list[LineItem] = Field(alias="lineItems")
    lists: list[ListMeta]
    actions: list[_Action]
    imports: list[_Action]
    exports: list[_Action]
    processes: list[_Action]
    versions: list[_Named]
    calendar: _Calendar


def _version(model: Model, ref: str) -> str:
    if (model.workspace_id, model.id) != split_ref(ref):
        msg = "the model returned isn't the one asked for"
        raise UpstreamError(None, msg)
    if not model.last_modified:
        msg = "the model reports no lastModified"
        raise UpstreamError(None, msg)
    return model.last_modified


def revision(payload: JsonValue, ref: str) -> str:
    """P1's ``lastModified`` for the model ``ref`` names.

    Raises:
        UpstreamError: Another model came back, or it reports no ``lastModified``.
    """
    return _version(parse(Model.model_validate, payload, "model"), ref)


@dataclass
class _Pair:
    roles: set[Role] = field(default_factory=set[Role])
    properties: set[str] = field(default_factory=set[str])
    items: set[str] = field(default_factory=set[str])
    exact: bool = True


def _scanned(raw: Raw) -> tuple[dict[tuple[str, str, str], _Pair], dict[str, int]]:
    """``(src line item, dst kind, dst id) -> what the formula scan found``, and the
    counts of formulas that didn't scan and ``X.Y`` pairs that resolved to nothing."""
    names = Catalogue.build(
        [(li.module_name, li.name, li.id) for li in raw.line_items],
        [(ls.name, ls.id, [p.name for p in ls.properties]) for ls in raw.lists],
    )
    found: dict[tuple[str, str, str], _Pair] = {}
    counts = {"unresolved": 0, "unparsed": 0}
    for li in raw.line_items:
        if not li.formula.strip():
            continue
        try:
            refs, unresolved = references(
                li.formula, module=li.module_name, names=names
            )
        except Exception:  # noqa: BLE001 - ADR 0006 §4: a formula is never fatal
            # UnscannableError, or a tokenizer bug: referencedBy still gives the edges.
            counts["unparsed"] += 1
            continue
        counts["unresolved"] += unresolved
        for ref in refs:
            pair = found.setdefault((li.id, ref.kind, ref.id), _Pair())
            pair.roles.add(ref.role)
            pair.exact = pair.exact and ref.exact
            if ref.property:
                pair.properties.add(ref.property)
            if ref.item:
                pair.items.add(ref.item)
    return found, counts


def _reads(raw: Raw, ref: str, seen: Provenance) -> tuple[list[Edge], dict[str, int]]:
    found, counts = _scanned(raw)
    ids = {li.id for li in raw.line_items}
    # Note: referencedBy entries that aren't line items of this export are ignored.
    reported = {
        (dependent.id, PlanKind.LINE_ITEM.value, li.id)
        for li in raw.line_items
        for dependent in li.referenced_by
        if dependent.id in ids
    }
    attrs: dict[tuple[str, str, str], ReadAttrs] = {
        key: ReadAttrs(
            roles=sorted(pair.roles),
            properties=sorted(pair.properties),
            items=sorted(pair.items),
            heuristic=not pair.exact
            or (key[1] == PlanKind.LINE_ITEM and key not in reported),
        )
        for key, pair in found.items()
    }
    attrs |= {key: ReadAttrs(via=REFERENCED_BY) for key in reported - found.keys()}
    edges = [
        Edge(
            kind=EdgeKind.READS,
            src=NodeRef(system=SYSTEM, ref=f"{ref}:{PlanKind.LINE_ITEM}/{src}"),
            dst=NodeRef(system=SYSTEM, ref=f"{ref}:{kind}/{dst}"),
            attrs=read.model_dump(mode="json", exclude_defaults=True),
            provenance=seen,
        )
        for (src, kind, dst), read in attrs.items()
    ]
    scanned_items = {key for key in found if key[1] == PlanKind.LINE_ITEM}
    counts |= {
        "matched": len(scanned_items & reported),
        "tokenizer_only": len(scanned_items - reported),
        "api_only": len(reported - scanned_items),
    }
    return edges, counts


def _actions(raw: Raw) -> list[tuple[_Action, ActionAttrs]]:
    return (
        [
            (a, ActionAttrs(action_type="import", subtype=a.import_type or ""))
            for a in raw.imports
        ]
        + [
            (a, ActionAttrs(action_type="export", subtype=a.export_type or ""))
            for a in raw.exports
        ]
        + [(a, ActionAttrs(action_type="process")) for a in raw.processes]
        + [
            (a, ActionAttrs(action_type="other", subtype=a.action_type or ""))
            for a in raw.actions
        ]
    )


def _line_item(li: LineItem) -> LineItemAttrs:
    return LineItemAttrs(
        module=li.module_name,
        formula=li.formula if li.formula.strip() else None,
        format=li.format,
        summary=li.summary,
        applies_to=[d.name for d in li.applies_to],
        time_scale=li.time_scale,
        versions=li.version.name if li.version else None,
        is_summary=li.is_summary,
        code=li.code or None,
        notes=li.notes or None,
    )


def _list(ls: ListMeta) -> ListAttrs:
    return ListAttrs(
        properties=[ListProperty(name=p.name, format=p.format) for p in ls.properties],
        parent=ls.parent.name if ls.parent and ls.parent.id else None,
        item_count=ls.item_count,
        numbered=ls.numbered,
        production_data=ls.production_data,
    )


def batch(payload: JsonValue, ref: str, observed_at: datetime) -> Batch:
    """Every module, line item, list and action of the model ``ref`` names, with
    ``contains`` edges (model → module, top-level list and action; module → line item;
    parent list → child list) and ``reads`` edges. No cells, no list items.

    Raises:
        UpstreamError: The payload changed shape, or is another model's.
    """
    raw = parse(Raw.model_validate, payload, "model structure")
    seen = Provenance(
        source_system=SYSTEM,
        source_ref=ref,
        source_version=_version(raw.model, ref),
        observed_at=observed_at,
    )

    def node(
        kind: PlanKind, id_: str, name: str, attrs: BaseModel | None = None
    ) -> Node:
        dumped = attrs.model_dump(mode="json") if attrs else {}
        return Node(
            kind=kind,
            ref=f"{ref}:{kind}/{id_}",
            name=name,
            attrs=dumped,
            provenance=seen,
        )

    def contains(src: str, dst: str) -> Edge:
        return Edge(
            kind=EdgeKind.CONTAINS,
            src=NodeRef(system=SYSTEM, ref=src),
            dst=NodeRef(system=SYSTEM, ref=dst),
            provenance=seen,
        )

    reads, counts = _reads(raw, ref, seen)
    model = raw.model
    attrs = model_attrs(model, model.workspace_name or model.workspace_id) | {
        "versions": [v.name for v in raw.versions],
        "calendar_type": raw.calendar.calendar_type,
        "fiscal_year": raw.calendar.fiscal_year.year
        if raw.calendar.fiscal_year
        else None,
        "refs": dict(counts),
    }
    nodes = [
        Node(
            kind=PlanKind.MODEL, ref=ref, name=model.name, attrs=attrs, provenance=seen
        )
    ]
    modules = [node(PlanKind.MODULE, m.id, m.name) for m in raw.modules]
    nodes += modules
    items = [
        node(PlanKind.LINE_ITEM, li.id, li.name, _line_item(li))
        for li in raw.line_items
    ]
    lists = [node(PlanKind.LIST, ls.id, ls.name, _list(ls)) for ls in raw.lists]
    nodes += items + lists
    actions = [node(PlanKind.ACTION, a.id, a.name, kind) for a, kind in _actions(raw)]
    nodes += actions
    edges = [
        contains(f"{ref}:{PlanKind.MODULE}/{li.module_id}", item.ref)
        for li, item in zip(raw.line_items, items, strict=True)
    ]
    list_ids = {ls.id for ls in raw.lists}
    edges += [
        contains(f"{ref}:{PlanKind.LIST}/{ls.parent.id}", listed.ref)
        for ls, listed in zip(raw.lists, lists, strict=True)
        if ls.parent and ls.parent.id in list_ids
    ]
    # The model holds its modules, its top-level lists and its actions; a child list
    # hangs off its parent above, so the model reaches every node by ``contains``.
    edges += [
        contains(ref, held.ref)
        for held in modules
        + actions
        + [
            listed
            for ls, listed in zip(raw.lists, lists, strict=True)
            if not (ls.parent and ls.parent.id in list_ids)
        ]
    ]
    return Batch(nodes=nodes, edges=edges + reads)
