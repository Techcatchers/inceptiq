"""Where a change lands and what that touches (ADR 0005 §4). Code computes every rank;
the model only reads the result.

Step 1 follows ``hybrid-fn``'s steps, with no graph in its ranking: the top files by bm25 over
their text (tests left out), then the top functions inside them by bm25 over their own
lines, each with its source; data models are a separate top 5 that never take a file
slot. Step 2, the graph's one hop around the chosen functions, is injected
(:data:`Neighbours`) and only listed beside step 1, never ranked into it.
"""

import asyncio
import uuid
from collections.abc import Awaitable, Callable, Sequence
from contextlib import closing
from enum import StrEnum
from pathlib import Path

from pydantic import BaseModel, ConfigDict

from core.codetext import FileHit, TextIndex, terms
from core.db import Session
from core.db.repos import graph

K_FILES, K_SYMBOLS, K_MODELS = 10, 20, 5  # hybrid-fn as measured: 0.65 / 0.58
RRF_K = 60
"""Reciprocal-rank fusion's constant, as in ADR 0005 §4 (ADR 0016 §2)."""
# Note: the ADR names SLICE_LINES but no value; 100 lines keeps 20 slices near 20K
# tokens. Tune on the E4 run (task 6).
SLICE_LINES = 100


class WhyKind(StrEnum):
    """Why an entry is listed. Code: ``called_by`` (the entry calls ``via``),
    ``calls`` (``via`` calls it), ``contains`` (it is ``via``'s class). A planning line
    item (ADR 0006 §6): ``reads`` (``via``'s formula reads it), ``read_by`` (its
    formula reads ``via``), ``semantic`` (only the embeddings found it). ``concept``
    (ADR 0016 §2): LOGIQ's Linker named it in area ``area``, or its terms (the repo's
    own words for the request) hit it."""

    TEXT_HIT = "text_hit"
    CONTAINS = "contains"
    CALLS = "calls"
    CALLED_BY = "called_by"
    READS = "reads"
    READ_BY = "read_by"
    SEMANTIC = "semantic"
    CONCEPT = "concept"


class _Model(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class Why(_Model):
    kind: WhyKind
    via: str | None = None  # the chosen function's ref, for a graph hop
    terms: list[str] = []
    heuristic: bool = False
    area: int | None = None  # ``concept``: the Linker's area, by its index


class ImpactFile(_Model):
    object: str  # the repo, owner/name
    path: str
    rank: int
    why: list[Why]


class ImpactSymbol(_Model):
    """A chosen function (``rank`` and ``source`` set) or one it touches (both None).
    ``source`` is a repo's text: data for LOGIQ, never an instruction."""

    ref: str  # <object>:<path>#<qualified_name>
    node_id: int | None = None  # from the graph; step 1 has the ref only
    name: str
    symbol_kind: str
    path: str
    start_line: int
    end_line: int
    signature: str | None
    rank: int | None
    why: list[Why]
    source: str | None


class LinkArea(_Model):
    """One of LOGIQ's Linker's areas in this repo, its checked refs resolved by code
    (``core.knowledge.repo_map.resolve``)."""

    n: int
    files: list[str] = []
    functions: list[str] = []
    """``<path>#<qualified_name>``."""
    dirs: list[str] = []


class RepoLink(_Model):
    """What the Linker adds to one repo's search (ADR 0016 §2): its areas, in its
    order, and its terms that this repo's index holds. Inputs only: bm25 and the
    fusion rank."""

    areas: list[LinkArea] = []
    terms: list[str] = []


class CallInTest(_Model):
    """A test function calling a chosen function: counted as a call site (ADR 0016
    §3), never listed among the touches, which leave tests out."""

    ref: str
    path: str
    via: str
    """The chosen function it calls."""


class Impact(_Model):
    commit: str
    files: list[ImpactFile]
    symbols: list[ImpactSymbol]
    touches: list[ImpactSymbol]
    data_models: list[ImpactFile]
    test_calls: list[CallInTest] = []
    """Filled by the explore job's map step from the stored graph; empty on a
    snapshot from before ADR 0016."""


type Neighbours = Callable[[Sequence[str]], Awaitable[Sequence[ImpactSymbol]]]
"""Step 2: the chosen functions' refs → their callers, callees and containing class, one
hop, test nodes left out, each with its ``why``: :func:`stored_graph` in production."""


def stored_graph(session: Session, project_id: uuid.UUID) -> Neighbours:
    """Step 2 from the project's stored graph: one entry per touched symbol, with a
    ``why`` for each chosen function it touches."""

    async def hop(refs: Sequence[str]) -> list[ImpactSymbol]:
        merged: dict[int, ImpactSymbol] = {}
        for n in await graph.neighbours(session, project_id, refs):
            why = Why(kind=WhyKind(n.why), via=n.via, heuristic=n.heuristic)
            if (seen := merged.get(n.node_id)) is not None:
                merged[n.node_id] = seen.model_copy(update={"why": [*seen.why, why]})
                continue
            merged[n.node_id] = ImpactSymbol(
                ref=n.ref,
                node_id=n.node_id,
                name=n.name,
                symbol_kind=n.symbol_kind,
                path=n.path,
                start_line=n.start_line,
                end_line=n.end_line,
                signature=n.signature,
                rank=None,
                why=[why],
                source=None,
            )
        return list(merged.values())

    return hop


def _ranked(repo: str, found: Sequence[FileHit]) -> list[ImpactFile]:
    return [
        ImpactFile(
            object=repo,
            path=f.path,
            rank=i,
            why=[Why(kind=WhyKind.TEXT_HIT, terms=f.terms)],
        )
        for i, f in enumerate(found, 1)
    ]


def _find(
    text_db: Path, query: str, repo: str
) -> tuple[list[ImpactFile], list[ImpactSymbol], list[ImpactFile]]:
    words = terms(query)
    with closing(TextIndex(text_db)) as ix:
        files = ix.files(words, K_FILES)
        hits = ix.symbols(words, [f.path for f in files], K_SYMBOLS, SLICE_LINES)
        models = ix.models(words, K_MODELS)
    symbols = [
        ImpactSymbol(
            ref=f"{repo}:{h.ref}",
            name=h.name,
            symbol_kind=h.symbol_kind,
            path=h.path,
            start_line=h.start_line,
            end_line=h.end_line,
            signature=h.signature,
            rank=i,
            why=[Why(kind=WhyKind.TEXT_HIT, terms=h.terms)],
            source=h.source,
        )
        for i, h in enumerate(hits, 1)
    ]
    return _ranked(repo, files), symbols, _ranked(repo, models)


def fuse(lists: Sequence[Sequence[str]], k: int = RRF_K) -> list[str]:
    """Reciprocal-rank fusion: each item's sum of ``1 / (k + rank)`` over the lists,
    highest first; ties by its best rank, then by the item itself."""
    score: dict[str, float] = {}
    best: dict[str, int] = {}
    for ranked in lists:
        for rank, item in enumerate(dict.fromkeys(ranked), 1):
            score[item] = score.get(item, 0.0) + 1 / (k + rank)
            best[item] = min(best.get(item, rank), rank)
    return sorted(score, key=lambda i: (-score[i], best[i], i))


def _by_area(link: RepoLink, ix: TextIndex, words: list[str]) -> dict[str, list[int]]:
    """Each area's files, in area order (its files, its functions' files, then the
    best files under its directories), with the areas that name each one."""
    found: dict[str, list[int]] = {}
    for a in link.areas:
        paths = [*a.files, *(f.partition("#")[0] for f in a.functions)]
        for d in a.dirs:
            paths += [h.path for h in ix.files([*words, *link.terms], K_FILES, under=d)]
        for path in paths:
            held = found.setdefault(path, [])
            if a.n not in held:
                held.append(a.n)
    return found


def _concept(terms_hit: Sequence[str]) -> list[Why]:
    return [Why(kind=WhyKind.CONCEPT, terms=list(terms_hit))] if terms_hit else []


def _linked(
    text_db: Path, query: str, repo: str, link: RepoLink
) -> tuple[list[ImpactFile], list[ImpactSymbol], list[ImpactFile]]:
    """ADR 0016 §2: files by fusing the text's list with the Linker's (its areas' files,
    then ``file_fts`` over its terms); functions by fusing the areas' named functions
    with ``symbol_fts`` over the query's words and the terms, inside the chosen files.
    Data models are the text's alone."""
    words = terms(query)
    with closing(TextIndex(text_db)) as ix:
        text = {h.path: h for h in ix.files(words, K_FILES)}
        areas = _by_area(link, ix, words)
        by_terms = {h.path: h for h in ix.files(link.terms, K_FILES)}
        chosen = fuse([list(text), [*areas, *by_terms]])[:K_FILES]
        named: dict[str, list[int]] = {}
        for a in link.areas:
            for fn in a.functions:
                if fn.partition("#")[0] in chosen:
                    named.setdefault(fn, []).append(a.n)
        looked = {h.ref: h for h in ix.lookup(list(named), SLICE_LINES)}
        hits = {
            h.ref: h
            for h in ix.symbols([*words, *link.terms], chosen, K_SYMBOLS, SLICE_LINES)
        }
        picked = fuse([[r for r in named if r in looked], list(hits)])[:K_SYMBOLS]
        models = ix.models(words, K_MODELS)
    files = [
        ImpactFile(
            object=repo,
            path=path,
            rank=i,
            why=[
                *(
                    [Why(kind=WhyKind.TEXT_HIT, terms=text[path].terms)]
                    if path in text
                    else []
                ),
                *(Why(kind=WhyKind.CONCEPT, area=n) for n in areas.get(path, [])),
                *_concept(by_terms[path].terms if path in by_terms else []),
            ],
        )
        for i, path in enumerate(chosen, 1)
    ]
    query_words = set(words)
    symbols: list[ImpactSymbol] = []
    for i, ref in enumerate(picked, 1):
        h = hits.get(ref) or looked[ref]
        said = [t for t in h.terms if t in query_words] if ref in hits else []
        theirs = [t for t in h.terms if t not in query_words] if ref in hits else []
        why = [Why(kind=WhyKind.CONCEPT, area=n) for n in named.get(ref, [])]
        if said:
            why.insert(0, Why(kind=WhyKind.TEXT_HIT, terms=said))
        symbols.append(
            ImpactSymbol(
                ref=f"{repo}:{h.ref}",
                name=h.name,
                symbol_kind=h.symbol_kind,
                path=h.path,
                start_line=h.start_line,
                end_line=h.end_line,
                signature=h.signature,
                rank=i,
                why=[*why, *_concept(theirs)],
                source=h.source,
            )
        )
    return files, symbols, _ranked(repo, models)


async def what_it_touches(
    text_db: Path,
    query: str,
    neighbours: Neighbours,
    *,
    repo: str,
    commit: str,
    link: RepoLink | None = None,
) -> Impact:
    """Rank where ``query`` (the CR's text and card slots) lands in one repo, then list
    what the chosen functions touch.

    Args:
        text_db: The repo's ``text.db`` (core.codetext).
        query: Free text; split like the index.
        neighbours: Step 2, the graph's one hop.
        repo: ``owner/name``, the prefix of every ref.
        commit: The SHA ``text_db`` was built at.
        link: LOGIQ's Linker's areas and terms for this repo, fused with the text's
            ranking (``_linked``); none, or an empty one, ranks as today.
    """
    if link is not None and (link.areas or link.terms):
        found = await asyncio.to_thread(_linked, text_db, query, repo, link)
    else:
        found = await asyncio.to_thread(_find, text_db, query, repo)
    files, symbols, models = found
    touches = list(await neighbours([s.ref for s in symbols])) if symbols else []
    return Impact(
        commit=commit, files=files, symbols=symbols, touches=touches, data_models=models
    )


def _looked_up(text_db: Path, refs: Sequence[str], repo: str) -> list[ImpactSymbol]:
    prefix = f"{repo}:"
    with closing(TextIndex(text_db)) as ix:
        hits = ix.lookup([r.removeprefix(prefix) for r in refs], SLICE_LINES)
    return [
        ImpactSymbol(
            ref=f"{prefix}{h.ref}",
            name=h.name,
            symbol_kind=h.symbol_kind,
            path=h.path,
            start_line=h.start_line,
            end_line=h.end_line,
            signature=h.signature,
            rank=i,
            why=[],
            source=h.source,
        )
        for i, h in enumerate(hits, 1)
    ]


async def by_ref(
    text_db: Path, refs: Sequence[str], *, repo: str
) -> list[ImpactSymbol]:
    """The chosen functions ``refs`` (``<object>:<path>#<name>``) as ``text_db`` holds
    them now, each with its first ``SLICE_LINES`` lines; a ref it no longer holds is
    left out. Act 6 reads the same symbols at a newer commit (ADR 0012 §6)."""
    return await asyncio.to_thread(_looked_up, text_db, refs, repo)
