"""Each source's health for the Knowledge base (ADR 0017 §3), and Purge (§4): built
from the connection rows, ``service.in_scope``, the stored sync status and grouped
counts of the graph. Nothing here calls a system or a model; every count is code.

The stored status's texts and codes are shown as they are (``sync_status``'s fixed
texts), never a plugin's message."""

import uuid
from collections import defaultdict
from collections.abc import Mapping, Sequence
from typing import Literal

from pydantic import (
    AwareDatetime,
    BaseModel,
    ConfigDict,
    JsonValue,
    TypeAdapter,
    ValidationError,
)

from core import llm
from core.db import Session
from core.db.kb_rows import ObjectCounts, ObjectKinds, ObjectVersion
from core.db.repos import connections, decisions, graph, kb, plan
from core.db.rows import ConnectionRow
from core.integrations import service, sync
from core.integrations.registry import Registry
from core.integrations.sync_queue import is_synced
from core.integrations.sync_status import Kind

UNREADABLE = frozenset(
    {
        # planning, from plan_sync.REASONS: the login can no longer read the model
        "needs_workspace_admin",
        "model_not_open",
        "no_modules_readable",
        "model_archived",
        # tickets, from ticket_sync.REASONS
        "site_gone",
        # tables, from table_sync.REASONS
        "not_found",
    }
)
"""Reason codes that say the stored entries can't be read again as they are, when the
last sync failed with one. A transient failure (rate limits, time-outs, a locked
model, ``upstream``, a reconnect) never makes entries stale."""
_COUNTS = TypeAdapter(dict[str, int])


class Schema(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class KbChecks(Schema):
    """Whether the links can be trusted: null where the kind has no such check."""

    indexer: str | None
    """The indexer (and its version) the last good sync used."""
    name_only: int | None
    """Code: links matched by name only."""
    cross_language: int | None
    """Code: ``calls`` whose two ends are in different languages."""
    refs: dict[str, int] | None
    """Planning: the formula references, ``matched``, ``api_only``,
    ``tokenizer_only`` and ``unresolved`` (ADR 0006 §4)."""
    embedded: int | None
    """Planning: the line items the last sync embedded."""


class KbEmbeddings(Schema):
    embeddable: int
    embedded: int
    stale: int
    """Embedded from a text or a model that has changed since, or from a line item
    whose attrs no longer parse, so it can't be checked."""


class KbVersion(Schema):
    version: str
    nodes: int


class KbResource(Schema):
    ref: str
    name: str
    kind: Kind
    status: str | None
    """The last sync's status; null when it was never queued."""
    version: str | None
    """The commit or revision the last good sync stored."""
    synced_at: AwareDatetime | None
    """When the last sync finished; null: never read."""
    seconds: float | None
    error: str | None
    reason: str | None
    missing: bool
    """In the scope, but the connection can no longer read it: access removed."""
    nodes: dict[str, int]
    edges: dict[str, int]
    versions: list[KbVersion]
    drift: bool
    """A repo's or model's entries span versions, or not the last sync's: Re-index
    reads them again."""
    embeddings: KbEmbeddings | None
    checks: KbChecks


class KbStale(Schema):
    """Entries Purge removes: an object out of the scope, or in it but unreadable."""

    object: str
    why: Literal["out_of_scope", "unreadable"]
    nodes: int
    edges: int
    chunks: int
    read_at: AwareDatetime | None
    """When the entries were last read."""


class SourceHealth(Schema):
    resources: list[KbResource]
    stale: list[KbStale]


class KbTotals(Schema):
    nodes: dict[str, int]
    edges: dict[str, int]
    chunks: int
    decisions: int
    """Decided or reused on the project's requests."""
    contracts: int
    """Signed versions."""


class PurgeOut(Schema):
    objects: list[str]
    nodes: int
    edges: int
    chunks: int


class NotStaleError(ValueError):
    """Purge named an object that holds no stale entries: 422."""


type _Key = tuple[uuid.UUID, str]


class _Graph:
    """The project's grouped counts, by (connection, object)."""

    def __init__(
        self,
        nodes: Sequence[ObjectKinds],
        edges: Sequence[ObjectKinds],
        versions: Sequence[ObjectVersion],
    ) -> None:
        self.nodes: dict[_Key, dict[str, int]] = defaultdict(dict)
        self.edges: dict[_Key, list[ObjectKinds]] = defaultdict(list)
        self.versions: dict[_Key, list[ObjectVersion]] = defaultdict(list)
        for n in nodes:
            self.nodes[n.connection_id, n.object][n.kind] = n.count
        for e in edges:
            self.edges[e.connection_id, e.object].append(e)
        for v in versions:
            self.versions[v.connection_id, v.object].append(v)

    def objects(self, connection_id: uuid.UUID) -> list[str]:
        return sorted(o for c, o in self.nodes if c == connection_id)


def _text(status: Mapping[str, JsonValue], name: str) -> str | None:
    value = status.get(name)
    return value if isinstance(value, str) and value else None


def _status(row: ConnectionRow, ref: str) -> dict[str, JsonValue]:
    resources = row.sync.get("resources")
    found = resources.get(ref) if isinstance(resources, dict) else None
    return found if isinstance(found, dict) else {}


def _reason(status: Mapping[str, JsonValue]) -> str | None:
    return _text(status, "reason") or _text(status, "error_code")


def _refused(status: Mapping[str, JsonValue]) -> bool:
    """The last sync failed with a refusal code: a successful sync that kept a stale
    code, a queued retry and a runtime read's mark never count."""
    return status.get("status") == "failed" and _reason(status) in UNREADABLE


def _unreadable(row: ConnectionRow) -> set[str]:
    gone = set(service.missing(row.scope, row.resources))
    coded = {r for r in service.in_scope(row) if _refused(_status(row, r))}
    return gone | coded


async def _stale(
    session: Session, row: ConnectionRow, objects: Sequence[str]
) -> dict[str, tuple[Literal["out_of_scope", "unreadable"], ObjectCounts]]:
    if row.resources is None:  # the grant was never read: nothing is known stale
        return {}
    scope, unreadable = set(service.in_scope(row)), _unreadable(row)
    why: dict[str, Literal["out_of_scope", "unreadable"]] = {}
    for o in objects:
        if o not in scope:
            why[o] = "out_of_scope"
        elif o in unreadable:
            why[o] = "unreadable"
    counts = await kb.object_counts(session, row.project_id, row.id, list(why))
    return {o: (why[o], c) for o, c in counts.items()}


def _float(value: JsonValue) -> float | None:
    return float(value) if isinstance(value, int | float) else None


def _int(value: JsonValue) -> int | None:
    return value if isinstance(value, int) else None


def _checks(
    kind: Kind, status: Mapping[str, JsonValue], edges: Sequence[ObjectKinds]
) -> KbChecks:
    code, model = kind == "repo", kind == "model"
    refs = status.get("refs")
    return KbChecks(
        indexer=_text(status, "indexer"),
        name_only=sum(e.heuristic for e in edges) if code else None,
        cross_language=sum(e.cross_language for e in edges) if code else None,
        refs=_COUNTS.validate_python(refs)
        if model and isinstance(refs, dict)
        else None,
        embedded=_int(status.get("embedded")) if model else None,
    )


def _drift(kind: Kind, sha: str | None, versions: Sequence[ObjectVersion]) -> bool:
    """Tickets and tables carry a version per entry, so only a repo or a model can
    drift."""
    if kind not in ("repo", "model") or not versions:
        return False
    return len(versions) > 1 or (sha is not None and versions[0].version != sha)


def _resource(
    row: ConnectionRow,
    ref: str,
    kind: Kind,
    counts: _Graph,
    embeddings: Mapping[_Key, KbEmbeddings],
    missing: set[str],
) -> KbResource:
    status = _status(row, ref)
    key = (row.id, ref)
    edges = counts.edges.get(key, [])
    versions = counts.versions.get(key, [])
    sha = _text(status, "sha")
    names = {r.ref: r.name for r in row.resources or ()}
    model = kind == "model"
    return KbResource(
        ref=ref,
        name=names.get(ref, ref),
        kind=kind,
        status=_text(status, "status"),
        version=sha,
        synced_at=_text(status, "finished_at"),  # pyright: ignore[reportArgumentType] - ISO, parsed
        seconds=_float(status.get("seconds")),
        error=_text(status, "error"),
        reason=_reason(status),
        missing=ref in missing,
        nodes=dict(counts.nodes.get(key, {})),
        edges={e.kind: e.count for e in edges},
        versions=[KbVersion(version=v.version, nodes=v.nodes) for v in versions],
        drift=_drift(kind, sha, versions),
        embeddings=embeddings.get(key, KbEmbeddings(embeddable=0, embedded=0, stale=0))
        if model
        else None,
        checks=_checks(kind, status, edges),
    )


async def _embeddings(
    session: Session, project_id: uuid.UUID
) -> dict[_Key, KbEmbeddings]:
    identity = llm.embed_identity()
    found: dict[_Key, list[int]] = defaultdict(lambda: [0, 0, 0])
    for item in await kb.line_items(session, project_id):
        tally = found[item.connection_id, item.object]
        tally[0] += 1
        if item.text_hash is not None:
            tally[1] += 1
            try:
                current = plan.expected_hash(item.name, item.attrs, identity)
            except ValidationError:  # its attrs don't parse: one row, never the page
                tally[2] += 1  # counted stale: its text can't be checked
                continue
            tally[2] += item.text_hash != current
    return {
        k: KbEmbeddings(embeddable=a, embedded=b, stale=c)
        for k, (a, b, c) in found.items()
    }


def _read_at(versions: Sequence[ObjectVersion]) -> AwareDatetime | None:
    return max((v.observed_at for v in versions), default=None)


async def _totals(
    session: Session, org_id: uuid.UUID, project_id: uuid.UUID, counts: _Graph
) -> KbTotals:
    nodes: dict[str, int] = defaultdict(int)
    edges: dict[str, int] = defaultdict(int)
    for kinds in counts.nodes.values():
        for kind, n in kinds.items():
            nodes[kind] += n
    for found in counts.edges.values():
        for e in found:
            edges[e.kind] += e.count
    return KbTotals(
        nodes=dict(nodes),
        edges=dict(edges),
        chunks=await kb.chunk_total(session, project_id),
        decisions=await decisions.count_on_project(session, org_id, project_id),
        contracts=await kb.signed_contracts(session, project_id),
    )


async def health(
    session: Session,
    registry: Registry,
    org_id: uuid.UUID,
    project_id: uuid.UUID,
    rows: Sequence[ConnectionRow],
) -> tuple[dict[uuid.UUID, SourceHealth], KbTotals]:
    """Each of the project's connections (``rows``) with its resources (in its scope)
    and stale entries, by its ID, and what the project's index holds by kind. A
    connection core doesn't sync has no resources. The graph is counted once."""
    counts = _Graph(
        await kb.node_counts(session, project_id),
        await kb.edge_counts(session, project_id),
        await kb.versions(session, project_id),
    )
    embeddings = await _embeddings(session, project_id)
    out: dict[uuid.UUID, SourceHealth] = {}
    for row in rows:
        if not is_synced(registry, row.plugin_id):
            out[row.id] = SourceHealth(resources=[], stale=[])
            continue
        kind = sync.kind_of(registry, row.plugin_id)
        missing = set(service.missing(row.scope, row.resources))
        stale = await _stale(session, row, counts.objects(row.id))
        out[row.id] = SourceHealth(
            resources=[
                _resource(row, ref, kind, counts, embeddings, missing)
                for ref in service.in_scope(row)
            ],
            stale=[
                KbStale(
                    object=o,
                    why=why,
                    **c.model_dump(),
                    read_at=_read_at(counts.versions.get((row.id, o), [])),
                )
                for o, (why, c) in stale.items()
            ],
        )
    return out, await _totals(session, org_id, project_id, counts)


async def _objects(session: Session, row: ConnectionRow) -> list[str]:
    """The objects the connection's entries come from."""
    return sorted(
        {
            n.object
            for n in await kb.node_counts(session, row.project_id)
            if n.connection_id == row.id
        }
    )


async def purge(
    session: Session, row: ConnectionRow, objects: Sequence[str] | None
) -> tuple[PurgeOut, list[str]] | None:
    """Delete the stale objects' entries (``objects``; ``None`` is every stale one)
    under the connection's row lock, in the caller's transaction: counted first, then
    ``graph.delete_object`` each (edges and chunks go by cascade). An unreadable
    object still in scope has its ``sha`` and ``indexer`` cleared, so the next good
    sync loads it whole. The scope is never changed. Returns the answer and the
    out-of-scope objects, whose stored indexes the caller purges after the commit;
    ``None`` when the connection went.

    Raises:
        NotStaleError: An object in ``objects`` holds entries that aren't stale.
    """
    locked = await connections.lock_connection(session, row.project_id, row.id)
    if locked is None:
        return None
    held = await _objects(session, locked)
    found = await _stale(session, locked, held)
    if objects is not None and (bad := sorted(set(objects) & set(held) - set(found))):
        msg = f"Not stale: {bad}"
        raise NotStaleError(msg)
    # An object that holds no entries (already purged) counts zero: a repeat is zeros.
    picked = (
        list(found)
        if objects is None
        else [o for o in dict.fromkeys(objects) if o in found]
    )
    for o in picked:
        await graph.delete_object(session, locked.project_id, locked.plugin_id, o)
        if found[o][0] == "unreadable":
            patch: dict[str, JsonValue] = {"sha": None, "indexer": None}
            await connections.set_sync(session, locked.project_id, locked.id, o, patch)
    total = [found[o][1] for o in picked]
    out = PurgeOut(
        objects=picked,
        nodes=sum(c.nodes for c in total),
        edges=sum(c.edges for c in total),
        chunks=sum(c.chunks for c in total),
    )
    return out, [o for o in picked if found[o][0] == "out_of_scope"]
