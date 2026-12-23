"""The Impact tab's business view (ADR 0016 §3): how the
request's words were linked, the Linker's areas with their state rolled up by code from
LOGIQ's notes, and how much of a change, counted by code over the impact set. Pure: the
bundle in, nothing read or written; the web never derives a figure."""

from collections.abc import Mapping, Sequence

from core.agents.logiq.schemas import FunctionNote
from core.cr.bundle import Bundle, ref
from core.cr.impact_plan_schemas import AreaState
from core.cr.impact_schemas import (
    AreaFileOut,
    AreaOut,
    LinkModelOut,
    LinkOut,
    LinkRepoOut,
    OwnerRefOut,
    SizeOut,
)
from core.cr.snapshot import (
    Mapped,
    Where,
    code_owners,
    impact_set,
    link,
    mapped,
    notes,
    object_of,
    ruled_out,
    systems,
    unknown_authors,
)
from core.db.cr_rows import ExplorationRow
from core.knowledge.impact import WhyKind
from core.knowledge.model_map import Tier as ModelTier
from core.knowledge.repo_map import Tier
from core.knowledge.system_map import SystemKind

_ORDER: tuple[AreaState, ...] = ("likely", "unclear", "unlikely")


def _code_tier(tier: str) -> Tier:
    """A repo's stored tier as the API types it; any other is a stored-row bug."""
    if tier in ("full", "symbols", "files", "dirs"):
        return tier
    msg = f"a repo's link has the tier {tier!r}"
    raise ValueError(msg)


def _model_tier(tier: str) -> ModelTier:
    if tier in ("full", "names", "modules"):
        return tier
    msg = f"a planning model's link has the tier {tier!r}"
    raise ValueError(msg)


def link_out(snap: ExplorationRow | None) -> LinkOut | None:
    stored = link(snap)
    if stored is None:
        return None
    return LinkOut(
        state=stored.state,
        at=stored.at,
        query_terms=stored.query_terms,
        repos=[
            LinkRepoOut(
                object=r.object,
                tier=_code_tier(r.tier),
                terms=r.terms,
                terms_dropped=r.terms_dropped,
            )
            for r in stored.code
        ],
        models=[
            LinkModelOut(
                object=s.object,
                label=s.label or s.object,
                tier=_model_tier(s.tier),
                terms=s.terms,
                terms_dropped=s.terms_dropped,
            )
            for s in stored.systems
            if s.kind == "planning" and stored.plan is not None
        ],
    )


def _by_area(
    found: Sequence[Mapped],
) -> tuple[dict[int, list[Where]], dict[int, list[str]]]:
    """Each area's ranked files and chosen functions, by its index: from the
    ``concept`` whys code wrote while ranking. A function's file is its area's too."""
    files: dict[int, list[Where]] = {}
    functions: dict[int, list[str]] = {}
    for m in found:
        for f in m.impact.files:
            for w in f.why:
                if w.kind == WhyKind.CONCEPT and w.area is not None:
                    files.setdefault(w.area, []).append((f.object, f.path))
        for sym in m.impact.symbols:
            for w in sym.why:
                if w.kind == WhyKind.CONCEPT and w.area is not None:
                    functions.setdefault(w.area, []).append(sym.ref)
                    files.setdefault(w.area, []).append((object_of(sym.ref), sym.path))
    return files, functions


def rolled_up(refs: Sequence[str], read: dict[str, FunctionNote]) -> AreaState:
    """ADR 0016 §3: likely if any note is, else unclear if any is, else read with no
    change; not read when no function of the area was."""
    changes: set[str] = {read[r].changes for r in refs if r in read}
    for state in _ORDER:
        if state in changes:
            return state
    return "not_read"


def areas_out(
    snap: ExplorationRow | None,
    found: Sequence[Mapped],
    read: dict[str, FunctionNote],
    line_items: Mapping[int, list[str]],
) -> list[AreaOut]:
    """Code's areas and, once the snapshot holds ``link.plan``, planning's (ADR 0016
    §7, amended 25 Nov): one per Linker ``n``, an area named in both kinds once.
    ``line_items`` is each area's line items in ``ImpactOut.planning``; ``state`` is
    code's alone (each model's is ``PlanSystemOut.areas``)."""
    stored = link(snap)
    if stored is None or snap is None:
        return []
    held = stored.systems if stored.plan is not None else stored.code
    named = {a.n: a for r in held for a in r.areas}
    kinds: dict[int, set[SystemKind]] = {}
    for r in held:
        for a in r.areas:
            kinds.setdefault(a.n, set()).add(r.kind)
    files, functions = _by_area(found)
    return [
        AreaOut(
            n=n,
            label=named[n].label,
            why=named[n].why,
            state=rolled_up(functions.get(n, []), read),  # code's: models have theirs
            files=[
                AreaFileOut(object=o, path=p)
                for o, p in dict.fromkeys(files.get(n, []))
            ],
            functions=list(dict.fromkeys(functions.get(n, []))),
            kinds=sorted(kinds[n]),
            line_items=line_items.get(n, []),
        )
        for n in sorted(named)
    ]


def _call_sites(
    found: Sequence[Mapped], chosen: set[str]
) -> tuple[set[tuple[str, str]], set[Where], int]:
    """``called_by`` hops into the set from a function outside it, then the test
    calls into it: the (caller, callee) pairs, the callers' files, and how many are
    tests."""
    sites: set[tuple[str, str]] = set()
    files: set[Where] = set()
    for m in found:
        for t in m.impact.touches:
            for w in t.why:
                if (
                    w.kind == WhyKind.CALLED_BY
                    and w.via in chosen
                    and t.ref not in chosen
                ):
                    sites.add((t.ref, w.via))
                    files.add((object_of(t.ref), t.path))
    tests = {
        (c.ref, c.via) for m in found for c in m.impact.test_calls if c.via in chosen
    }
    files |= {
        (object_of(c.ref), c.path)
        for m in found
        for c in m.impact.test_calls
        if (c.ref, c.via) in tests
    }
    return sites | tests, files, len(tests - sites)


def _owners(bundle: Bundle, snap: ExplorationRow) -> list[OwnerRefOut]:
    logins = {p.id: p.login for p in bundle.people.values()}
    out: list[OwnerRefOut] = []
    for owner in code_owners(snap, bundle.facts, logins):
        person = ref(bundle, owner.person) if owner.kind == "member" else None
        out.append(
            OwnerRefOut(
                name=person.display_name if person else owner.name,
                person_id=person.id if person else None,
            )
        )
    return out


SHORT_SHA = 7


def size_out(bundle: Bundle, snap: ExplorationRow | None) -> SizeOut | None:
    """Null until LOGIQ's notes on the snapshot exist, when nothing linked, and when
    no code repo was read (a planning model has its own size)."""
    stored = link(snap)
    if snap is None or snap.notes is None or not systems(snap):
        return None
    if stored is not None and stored.state == "not_linked":
        return None
    found = mapped(snap)
    out = ruled_out(snap)
    held = impact_set(found, out)
    chosen = {s.ref for m in found for s in m.impact.symbols if s.ref not in out}
    read = notes(snap)
    sites, site_files, in_tests = _call_sites(found, chosen)
    facts = [f for f in bundle.facts if (f.object, f.path) in held]
    untested = sorted({f.path for f in facts if f.test_files == []})
    known = _owners(bundle, snap)
    unknown = len(unknown_authors(snap, bundle.facts))
    return SizeOut(
        files=len(held),
        functions=len(chosen),
        functions_unread=sum(r not in read for r in chosen),
        call_sites=len(sites),
        call_site_files=sorted({p for _, p in site_files}),
        call_sites_in_tests=in_tests,
        untested_files=len(untested),
        untested_paths=untested,
        owners=len(known) + unknown,
        owners_known=known,
        owners_unknown=unknown,
        commits={
            s.object: s.commit[:SHORT_SHA]
            for s in systems(snap)
            if s.state == "done" and s.commit
        },
    )
