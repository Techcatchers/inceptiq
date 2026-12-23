"""One planning model's sync (ADR 0006 §5), run by ``sync.sync_resource`` beside the
code index's: ``revision`` → **unchanged** when it and the mapper string match what the
graph holds → ``export_config`` for that one model → the batch checked → with
``IQ_PLAN_EMBEDDINGS`` on, the line items whose text (or embedding model) changed are
embedded, with no transaction open and within ``EMBED_TIMEOUT_S`` → the load and those
vectors, in one transaction that holds the connection's row lock and re-checks the
scope. A failed embedding (``embedding_failed``) stores nothing.

**Scope is core's to enforce.** A ref outside the connection's saved scope is refused
before the plugin is called, and a batch holding any other model's node is refused
before anything is stored. Nothing here is an agent tool: the registry never offers a
planning plugin's ``export_config`` as one.

No status, log line or error holds a name, a formula or a token: a failure shows a
fixed text for its reason code.
"""

import asyncio
import hashlib
from datetime import UTC, datetime

from pydantic import JsonValue, TypeAdapter, ValidationError

from core import llm
from core.db import session_scope
from core.db.repos import connections, plan
from core.db.rows import ConnectionRow
from core.integrations import service
from core.integrations.registry import Registry
from core.integrations.tokens import ReconnectNeeded
from inceptiq_sdk import (
    Batch,
    PluginContractError,
    PluginError,
    RateLimited,
    Scope,
    UpstreamError,
    planning,
)

MAPPER = "plan@1"
"""What the graph's planning rows were mapped with; a new one re-reads every model.
With embeddings on it is ``plan@1+embed:<8 hex of the embed model>``, so switching
them on, or changing the model, re-reads (and re-embeds) every model once."""
EMBED_TIMEOUT_S = 120
"""The most one model's embedding step may take, every call included."""
REASONS = {
    "needs_workspace_admin": "only a workspace administrator may read the model's"
    " structure: reconnect as one",
    "model_not_open": "your login can see this model but can't open it: ask its owner"
    " to add you, or pick another model",
    "no_modules_readable": "this login can read no modules in the model: it may be"
    " empty, or need a workspace administrator",
    "model_archived": "the model is archived",
    "model_locked": "the model is locked: try again once it is unlocked",
    "model_offline": "the model is offline",
    "rate_limited": "rate limited: try again in a few minutes",
    "out_of_scope": "the model isn't in the project's scope",
    "needs_reconnect": "the connection needs a reconnect",
    "upstream": "the system answered with an error",
    "timed_out": "timed out",
    "worker_stopped": "the worker stopped",
    "embedding_failed": "the line items couldn't be embedded: try again later",
}
"""Every reason code a failed model's status may carry, each with its fixed text: the
plugin's own (``UpstreamError.reason``) and core's. Any other refusal is
``upstream``."""
_REFS = TypeAdapter(dict[str, int])


class OutOfScopeError(PluginError):
    """A ref, or a batch's node, outside the connection's saved scope."""


def require_in_scope(row: ConnectionRow, refs: list[str]) -> None:
    """Refuse before any plugin call.

    Raises:
        OutOfScopeError: A ref isn't in the connection's saved scope.
    """
    if set(refs) - set(service.in_scope(row)):
        msg = "a ref outside the connection's saved scope"
        raise OutOfScopeError(msg)


def reason(exc: Exception) -> str:
    """The status's reason code for a failed sync."""
    if isinstance(exc, UpstreamError) and exc.reason in REASONS:
        return exc.reason
    if isinstance(exc, RateLimited):
        return "rate_limited"
    if isinstance(exc, OutOfScopeError):
        return "out_of_scope"
    if isinstance(exc, ReconnectNeeded):
        return "needs_reconnect"
    if isinstance(exc, llm.EmbedError):
        return "embedding_failed"
    return "upstream"


def checked(batch: Batch, ref: str) -> str:
    """The model's ``source_version`` once every node is this model's and of a planning
    kind, with valid attrs, and every edge is between two of them.

    Raises:
        OutOfScopeError: A node of another model.
        PluginContractError: No model node, a second one, a node twice, another
            kind, attrs that don't fit, or an edge to a node the export lacks.
    """
    kinds: dict[str, str] = {}
    for node in batch.nodes:
        if node.ref != ref and not node.ref.startswith(f"{ref}:"):
            msg = "the export holds a node of another model"
            raise OutOfScopeError(msg)
        if node.kind not in planning.KINDS:
            msg = f"{node.ref}: kind isn't a planning kind"
            raise PluginContractError(msg)
        if node.ref in kinds:
            msg = f"{node.ref}: the export holds it twice"
            raise PluginContractError(msg)
        if (node.kind == planning.PlanKind.MODEL) != (node.ref == ref):
            msg = f"{node.ref}: only the model being synced is a model node"
            raise PluginContractError(msg)
        planning.check(node)
        kinds[node.ref] = node.kind
    for edge in batch.edges:
        if edge.src.ref not in kinds or edge.dst.ref not in kinds:
            msg = "an edge to or from a node the export doesn't hold"
            raise PluginContractError(msg)
        planning.check_edge(edge, kinds[edge.src.ref])
    model = next((n for n in batch.nodes if n.ref == ref), None)
    if model is None:
        msg = "the export holds no model node"
        raise PluginContractError(msg)
    return model.provenance.source_version


def mapper(*, embeddings: bool) -> str:
    if not embeddings:
        return MAPPER
    model = hashlib.sha256(llm.embed_identity().encode()).hexdigest()[:8]
    return f"{MAPPER}+embed:{model}"


def _unchanged(prev: JsonValue, version: str, held: str | None, mapped: str) -> bool:
    """The status says the graph holds ``version`` under this mapper, and the graph's
    model node agrees (the counterpart of a repo's ``text.db`` being there)."""
    return (
        isinstance(prev, dict)
        and prev.get("sha") == version
        and prev.get("indexer") == mapped
        and held == version
    )


async def _embedded(row: ConnectionRow, batch: Batch) -> list[plan.NewChunk]:
    """Vectors for the batch's line items whose ``text_hash`` isn't the one held:
    the hashes read in a short session, the calls made with no transaction open.

    Raises:
        llm.EmbedError: The ``embed`` alias failed, or the step passed
            ``EMBED_TIMEOUT_S`` (its cause a ``TimeoutError``).
    """
    identity = llm.embed_identity()
    texts: dict[str, str] = {}
    for node in batch.nodes:
        if node.kind == planning.PlanKind.LINE_ITEM:
            attrs = planning.LineItemAttrs.model_validate(node.attrs)
            texts[node.ref] = plan.chunk_text(
                attrs.module, node.name, attrs.notes, attrs.formula
            )
    async with session_scope() as session:
        held = await plan.chunk_hashes(
            session, row.project_id, row.plugin_id, list(texts)
        )
    stale = [
        (ref, body, digest)
        for ref, body in texts.items()
        if (digest := plan.chunk_hash(body, identity)) != held.get(ref)
    ]
    if not stale:
        return []
    try:
        async with asyncio.timeout(EMBED_TIMEOUT_S):
            vectors = await llm.embed([body for _, body, _ in stale])
    except TimeoutError as exc:
        msg = "embedding timed out"
        raise llm.EmbedError(msg) from exc
    return [(*s, v) for s, v in zip(stale, vectors, strict=True)]


def _refs(attrs: dict[str, JsonValue]) -> dict[str, JsonValue] | None:
    """The model node's formula-scan counts, if they are counts."""
    try:
        return dict(_REFS.validate_python(attrs.get("refs")))
    except ValidationError:
        return None


def _stats(batch: Batch, ref: str, edges: int) -> dict[str, JsonValue]:
    count = dict.fromkeys(planning.KINDS, 0)
    for node in batch.nodes:
        count[node.kind] += 1
    model = next(n for n in batch.nodes if n.ref == ref)
    return {
        "modules": count[planning.PlanKind.MODULE],
        "line_items": count[planning.PlanKind.LINE_ITEM],
        "lists": count[planning.PlanKind.LIST],
        "actions": count[planning.PlanKind.ACTION],
        "edges": edges,
        "refs": _refs(model.attrs),
    }


async def sync_config(
    registry: Registry,
    row: ConnectionRow,
    ref: str,
    prev: JsonValue,
    *,
    embeddings: bool,
) -> dict[str, JsonValue]:
    """Sync one model of ``row`` (loaded through its project). Returns the status:
    ``unchanged``, ``ok`` with its stats, or ``skipped`` when the model left the scope
    (or the connection went, or was switched off) before the load. ``sha`` is the
    version the graph holds: the batch's, never ``revision()``'s, since the model may
    change between the two calls. ``embeddings`` is ``Settings.plan_embeddings``.

    Raises:
        OutOfScopeError: ``ref`` isn't in the saved scope; the plugin isn't called.
        ReconnectNeeded: The connection needs a reconnect.
        PluginError: The plugin failed or broke its contract; nothing is stored.
        llm.EmbedError: The embedding failed; nothing is stored.
    """
    require_in_scope(row, [ref])
    if row.health == "needs_reconnect":
        raise ReconnectNeeded("the connection needs a reconnect")
    connection = await service.open_connection(registry, row)
    version = await connection.revision(ref)
    mapped = mapper(embeddings=embeddings)
    done: dict[str, JsonValue] = {"indexer": mapped, "error": None, "reason": None}
    async with session_scope() as session:
        held = await plan.model_version(session, row.project_id, row.plugin_id, ref)
    if _unchanged(prev, version, held, mapped):
        return done | {"status": "unchanged", "sha": version}
    batch = await connection.export_config(Scope(resources=[ref]))
    version = checked(batch, ref)
    fresh = await _embedded(row, batch) if embeddings else []
    async with session_scope() as session:
        # A scope change or a disconnect since the job began wins: it waits on this
        # lock, and the load is skipped if it already ran.
        current = await connections.lock_connection(session, row.project_id, row.id)
        if (
            current is None
            or not current.enabled
            or ref not in service.in_scope(current)
        ):
            return {"status": "skipped"}
        loaded = await plan.load_batch(
            session,
            org_id=row.org_id,
            project_id=row.project_id,
            connection_id=row.id,
            system=row.plugin_id,
            object_=ref,
            batch=batch,
            observed_at=datetime.now(UTC),
        )
        await plan.put_chunks(session, row.project_id, row.plugin_id, fresh)
    stats = _stats(batch, ref, loaded.edges)
    return done | {"status": "ok", "sha": version, **stats, "embedded": len(fresh)}
