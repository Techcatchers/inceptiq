"""What a CR overlaps of the project's signed contracts (ADR 0015 §3), as the CR page and
Impact's "Changes what CR-1042 signed" card show it. Pure: the bundle in, read by
``lineage`` (``overlaps``) and ``impact_view`` (``signed``)."""

from core.cr import coverage
from core.cr.bundle import Bundle
from core.cr.lineage_schemas import SignedCite, SignedOut, SignedSystem
from core.cr.snapshot import snapshot
from core.db.cr_rows import SimulationRow

HOLDS = frozenset({"in_business_review", "awaiting_approvals"})
"""Where a stale snapshot holds anything: Approve, and sign-off's close."""


def stale(
    bundle: Bundle, simulation: SimulationRow | None = None
) -> list[coverage.Baseline]:
    """``coverage.stale`` where it holds something: in review or sign-off, never while
    archived. What the page, the stage, For you and Run again all read, on the CR's
    current simulation; the Contract page passes the one its version was built from."""
    cr = bundle.cr
    if cr.status not in HOLDS or cr.archived_at is not None:
        return []
    return coverage.stale(bundle, simulation or bundle.simulation)


def newer(bundle: Bundle) -> list[coverage.Baseline]:
    """The newer snapshot's baselines: the current simulation's, unless the exploration
    ended after it started (a re-explore since), else the exploration's."""
    explored, ran = snapshot(bundle.explorations), bundle.simulation
    at = explored.ended_at if explored else None
    if ran and (at is None or (ran.ended_at or ran.started_at) >= at):
        return coverage.stored(ran.baselines)
    return coverage.stored(explored.baselines) if explored else []


def cite(ref: str) -> SignedCite:
    """``[object:]path#name`` for code, ``Model / Module / Line item`` for planning.
    Note: split on the ref's own separators; a ref of any other shape is its own
    name, with no place."""
    head, hashed, name = ref.partition("#")
    if hashed:
        _, colon, path = head.partition(":")
        return SignedCite(ref=ref, name=name, where=path if colon else head)
    *module, item = ref.split(" / ")
    return SignedCite(ref=ref, name=item, where=" / ".join(module))


def _cases(bundle: Bundle) -> dict[coverage.Key, int] | None:
    """Each baseline the newest ``ok`` simulation inherited, with its case count; None
    before one ran."""
    ran = bundle.simulation
    if ran is None or ran.outcome != "ok":
        return None
    return {b.key: len(b.scenarios) for b in coverage.stored(ran.baselines)}


def _systems(bundle: Bundle) -> dict[coverage.Key, tuple[str, list[str]]]:
    """Each closed version's systems: their kind and roles, as stored."""
    out: dict[coverage.Key, tuple[str, list[str]]] = {}
    for c in bundle.closed:
        for raw in c.systems:
            if isinstance(raw, dict) and isinstance(raw.get("id"), str):
                kind, roles = raw.get("kind"), raw.get("roles")
                out[c.cr_id, c.version, str(raw["id"])] = (
                    str(kind) if kind else "",
                    [str(r) for r in roles] if isinstance(roles, list) else [],
                )
    return out


def _both(bundle: Bundle) -> list[coverage.Baseline]:
    """Every system either snapshot overlaps, newest first: the exploration's holds the
    systems the CR only reads, which inherit no case."""
    explored = snapshot(bundle.explorations)
    found = {b.key: b for b in coverage.stored(explored.baselines)} if explored else {}
    found |= {b.key: b for b in newer(bundle)}
    return sorted(found.values(), key=lambda b: (b.closed_at, b.cr), reverse=True)


def _total(card: SignedOut) -> int | None:
    counts = [s.cases for s in card.systems if s.cases is not None]
    return sum(counts) if counts else None


def signed(bundle: Bundle) -> list[SignedOut]:
    """One card per overlapped version, newest first, each system with the refs both
    cite and how many of its signed scenarios run here."""
    cases, systems = _cases(bundle), _systems(bundle)
    late = {b.key for b in stale(bundle)}  # closed since it ran: not simulated yet
    out: dict[tuple[str, int], SignedOut] = {}
    for b in _both(bundle):
        card = out.setdefault(
            (b.cr, b.version),
            SignedOut(
                cr=b.cr,
                version=b.version,
                title=b.title or b.cr,
                closed_at=b.closed_at,
                systems=[],
                cases=None,
            ),
        )
        kind, roles = systems.get(b.key, ("", []))
        card.systems.append(
            SignedSystem(
                system=b.system,
                label=b.label or b.system,
                kind=kind if kind in ("code", "planning", "database") else None,
                roles=roles,
                cites=[cite(r) for r in b.refs],
                cases=None if cases is None or b.key in late else cases.get(b.key, 0),
            )
        )
    return [card.model_copy(update={"cases": _total(card)}) for card in out.values()]
