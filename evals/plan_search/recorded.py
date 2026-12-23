"""The five synthetic sandbox models (ADR 0006 §7), from the plugin's recorded payloads,
as the plugin maps them, and as the planning graph ``core.knowledge.plan.search`` reads.

The in-memory graph is what ``core.db.repos.plan.plan_graph`` returns for the same
batches once loaded: line items with their attrs validated, models with their
version, modules, and the ``reads`` edges between two line items.

It imports the plugin on purpose: the eval scores core's search on exactly what the
plugin maps, and ``evals`` sits outside the import contracts (core never does this).
"""

from iq_anaplan import structure
from pydantic import BaseModel, Field

from core.db.rows import PlanGraph, PlanItemRow, PlanModelRow, PlanModuleRow
from inceptiq_sdk import Batch, RecordedSource
from inceptiq_sdk.planning import LineItemAttrs, PlanKind

PACKAGE = "iq_anaplan"
PREFIX = "IQ "
"""The sandbox's models; the one without the prefix is never in scope (§8)."""


class _Model(BaseModel):
    id: str
    name: str
    workspace: str = Field(alias="currentWorkspaceId")


class _Listing(BaseModel):
    models: list[_Model]


def batches() -> list[tuple[str, Batch]]:
    """``(ref, batch)`` for each prefixed recorded model, by name."""
    files = RecordedSource(PACKAGE)
    listing = _Listing.model_validate(files.json("models.json"))
    ours = sorted(
        (m for m in listing.models if m.name.startswith(PREFIX)), key=lambda m: m.name
    )
    out: list[tuple[str, Batch]] = []
    for model in ours:
        ref = f"{model.workspace}/{model.id}"
        payload = files.json(f"model-{model.id}.json")
        out.append((ref, structure.batch(payload, ref, files.recorded_at)))
    return out


def graph_of(loaded: list[tuple[str, Batch]]) -> PlanGraph:
    """The planning graph of ``loaded``, with made-up node IDs."""
    ids: dict[str, int] = {}
    models: list[PlanModelRow] = []
    items: list[PlanItemRow] = []
    modules: list[PlanModuleRow] = []
    reads: list[tuple[int, int]] = []
    for ref, batch in loaded:
        for node in batch.nodes:
            nid = ids.setdefault(node.ref, len(ids) + 1)
            if node.kind == PlanKind.MODULE:
                modules.append(PlanModuleRow(ref=node.ref, object=ref, name=node.name))
            if node.kind == PlanKind.MODEL:
                version = node.provenance.source_version
                models.append(PlanModelRow(object=ref, name=node.name, version=version))
            elif node.kind == PlanKind.LINE_ITEM:
                attrs = LineItemAttrs.model_validate(node.attrs)
                items.append(
                    PlanItemRow(
                        node_id=nid,
                        ref=node.ref,
                        object=ref,
                        module=attrs.module,
                        name=node.name,
                        format=attrs.format,
                        applies_to=attrs.applies_to,
                        formula=attrs.formula,
                        notes=attrs.notes,
                    )
                )
    line_items = {it.ref for it in items}
    for _, batch in loaded:
        reads += [
            (ids[e.src.ref], ids[e.dst.ref])
            for e in batch.edges
            if e.kind == "reads" and {e.src.ref, e.dst.ref} <= line_items
        ]
    return PlanGraph(models=models, items=items, reads=sorted(reads), modules=modules)
