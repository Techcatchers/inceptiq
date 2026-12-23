"""Browsing the index (ADR 0017 §2): the opaque cursor, and the entry, neighbour and
contract shapes built from stored rows. No model call; every count is code."""

import base64
import binascii
import json
from collections.abc import Sequence

from pydantic import BaseModel, TypeAdapter, ValidationError

from core import llm
from core.db.cr_rows import ContractRow
from core.db.kb_rows import LinkCount, Linked, StoredChunk, StoredNode
from core.db.repos import plan
from core.knowledge.kb_schemas import (
    KbChunk,
    KbContract,
    KbContractSystem,
    KbEntry,
    KbFinding,
    KbLink,
    KbNeighbour,
    KbNeighbourGroup,
    KbNeighbours,
    KbNode,
    KbSourceRef,
    UsedIn,
)

MIN_QUERY = 2
"""``q`` shorter than this is refused (422): it would match nearly everything."""


class BadCursorError(ValueError):
    """A cursor that isn't one this API wrote: 422."""


def encode(*parts: str | int) -> str:
    """An opaque cursor: base64url JSON of the last row's sort key."""
    raw = json.dumps(list(parts), separators=(",", ":")).encode()
    return base64.urlsafe_b64encode(raw).decode().rstrip("=")


def decode[T](cursor: str, shape: TypeAdapter[T]) -> T:
    """The sort key a cursor holds, as ``shape``.

    Raises:
        BadCursorError: It isn't base64url JSON of that shape.
    """
    try:
        raw = base64.urlsafe_b64decode(cursor + "=" * (-len(cursor) % 4))
        return shape.validate_python(json.loads(raw))
    except binascii.Error, ValueError, ValidationError:
        msg = "Not a cursor this list gave"
        raise BadCursorError(msg) from None


def node_out(node: StoredNode) -> KbNode:
    return KbNode.model_validate(node.model_dump(include=set(KbNode.model_fields)))


def _chunk(node: StoredNode, found: StoredChunk | None) -> KbChunk | None:
    """The entry's chunk; ``stale`` is null when its attrs don't parse as a line
    item's, so today's text can't be rebuilt: the chunk is shown all the same."""
    if found is None:
        return None
    try:
        current = plan.expected_hash(node.name, node.attrs, llm.embed_identity())
    except ValidationError:
        stale = None
    else:
        stale = found.text_hash != current
    return KbChunk(text=found.text, created_at=found.created_at, stale=stale)


def findings(links: Sequence[LinkCount]) -> list[KbFinding]:
    """Each way's ``calls`` matched by name only, and those between two languages."""
    calls = [k for k in links if k.kind == "calls"]
    name_only = [
        KbFinding(
            kind="name_only", direction=k.direction, count=k.heuristic, of=k.total
        )
        for k in calls
        if k.heuristic
    ]
    crossed = [
        KbFinding(
            kind="cross_language",
            direction=k.direction,
            count=k.cross_language,
            of=k.total,
        )
        for k in calls
        if k.cross_language
    ]
    return name_only + crossed


def entry(
    node: StoredNode,
    *,
    links: Sequence[LinkCount],
    chunk: StoredChunk | None,
    used_in: UsedIn,
    url: str | None,
) -> KbEntry:
    lines = [node.start_line, node.end_line]
    return KbEntry(
        node=node_out(node),
        signature=node.signature,
        docstring=node.docstring,
        attrs=node.attrs,
        source=KbSourceRef(
            connection_id=node.connection_id,
            plugin_id=node.system,
            object=node.object,
            version=node.source_version,
            path=node.path,
            lines=[n for n in lines if n is not None],
            observed_at=node.observed_at,
            url=url,
        ),
        chunk=_chunk(node, chunk),
        links=[
            KbLink(
                direction=k.direction, kind=k.kind, total=k.total, heuristic=k.heuristic
            )
            for k in links
        ],
        findings=findings(links),
        used_in=used_in,
    )


def neighbours(found: Sequence[Linked]) -> KbNeighbours:
    """The capped rows, grouped by (direction, kind) in the order read."""
    grouped: dict[tuple[str, str], list[Linked]] = {}
    for row in found:
        grouped.setdefault((row.direction, row.kind), []).append(row)
    return KbNeighbours(
        groups=[
            KbNeighbourGroup(
                direction=rows[0].direction,
                kind=rows[0].kind,
                total=rows[0].total,
                nodes=[
                    KbNeighbour(**node_out(r.node).model_dump(), heuristic=r.heuristic)
                    for r in rows
                ],
            )
            for rows in grouped.values()
        ]
    )


class _System(BaseModel):
    id: str
    label: str
    roles: list[str] = []
    touched: list[dict[str, str]] = []


def contract_out(row: ContractRow, title: str) -> KbContract:
    systems = [_System.model_validate(s) for s in row.systems]
    outcomes = row.behaviour.get("outcomes")
    return KbContract(
        cr=row.cr_id,
        title=title,
        version=row.version,
        status=row.status,  # pyright: ignore[reportArgumentType] - checked by the table
        created_at=row.created_at,
        signed_at=row.signed_at,
        approved_alone=row.approved_alone,
        systems=[
            KbContractSystem(
                id=s.id,
                label=s.label,
                roles=s.roles,
                refs=[t["ref"] for t in s.touched],
            )
            for s in systems
        ],
        decisions=len(row.decisions),
        scenarios=len(outcomes) if isinstance(outcomes, list) else 0,
        signers=len(row.signer_departments) + len(row.signer_people),
    )
