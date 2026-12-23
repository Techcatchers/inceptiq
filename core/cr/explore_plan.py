"""The explore job's planning side of step 2b (ADR 0016 §7 P3): each in-scope planning
model's map goes into the one Linker call beside the repo maps, and after the reply
code ranks the line items (``plan.search(link=)``) and stores the choice as
``exploration.link.plan``, which PROTOLAB reads back by ref.

1. **Input:** the models as last synced, read in step 2b's short read, rendered within
   ``model_map.budget`` of the code maps' characters (``maps``).
2. **Embed:** the query once, before the call and outside any transaction
   (``nearest``), so a failed embedding spends no Linker call.
3. **Store:** each model as a ``planning`` system, its terms kept by its own
   vocabulary and each area's entries resolved to line items (``systems``); then the
   ranking (``ranked``). A valid reply that kept no planning area (the prompt before
   LOGIQ 0.8.0 names none) goes to ``plan.LINK_VARIANT``; no usable reply searches
   as before.

**Model maps are on** (``SEND_MODEL_MAPS``, 21 Nov, after LOGIQ 0.8.0 and the paid
runs). Off, it is ADR 0016 §7's cut line 2: no map sent, no planning system stored,
today's split (``link=None``) stored and read back by ref all the same.

4. **Read:** the chosen line items with a formula go to LOGIQ's Explorer beside the
   code (``line_items``), so a premise about today that a formula contradicts is
   asked (``premise_conflict``, LOGIQ 0.9.0).

A reused link keeps its stored ``plan``: the words and every model's version are
unchanged, so nothing is ranked or embedded again. Models are read as last synced (a
CR still syncs code only, the ADR 0007 gap); nothing here moves state or risk.
"""

import uuid
from collections.abc import Sequence

from core import llm
from core.agents.logiq import linker
from core.agents.logiq.agent import Slice
from core.agents.logiq.schemas import LinkerOutput
from core.codetext import terms
from core.cr import explore_map
from core.cr.snapshot import Link, LinkedArea, LinkedSystem, PlanChoice
from core.db import session_scope
from core.db.repos import plan as plan_repo
from core.db.rows import PlanGraph
from core.knowledge import model_map, plan
from core.knowledge.impact import SLICE_LINES
from core.knowledge.system_map import SystemMap

type Near = list[tuple[int, float]]
SEND_MODEL_MAPS = True
"""Whether the models' maps go into the Linker call. On since 21 Nov: LOGIQ 0.8.0's
planning block and ``code_link`` re-record, then a paid run
(``evals/plan_search``: dev, three runs, recall@20 0.997 and right-model@1 1.00 against
today's 0.673 and 0.683; the fresh held-out set once, 1.00 and 0.90 against 0.667 and
0.567). Kept as code's kill switch for cut line 2, with no setting."""


def maps(graph: PlanGraph, code: Sequence[SystemMap]) -> list[SystemMap]:
    """The models' maps, within what the code maps leave of the combined cap; none
    while ``SEND_MODEL_MAPS`` is off."""
    if not (SEND_MODEL_MAPS and graph.models):
        return []
    return model_map.render(graph, model_map.budget(sum(len(m.text) for m in code)))


def pinned(sent: Sequence[SystemMap], graph: PlanGraph) -> dict[str, str]:
    """``Link.commits``: each map's version, and each model's whether or not its map
    was sent, so a re-synced model re-ranks instead of reusing a stale choice."""
    return {m.object: m.version for m in sent} | {
        m.object: m.version for m in graph.models
    }


async def nearest(graph: PlanGraph, project_id: uuid.UUID, query: str) -> Near | None:
    """The query's cosine ranking, when the worker embeds planning queries
    (``IQ_PLAN_EMBEDDINGS``) and the project has a model; a failure raises
    (``llm.EmbedError``), never a quiet text-only ranking."""
    if not (graph.models and explore_map.plan_embeddings() and terms(query)):
        return None
    (vector,) = await llm.embed([query])
    async with session_scope() as session:
        return await plan_repo.nearest(session, project_id, vector, limit=plan.K_FUSE)


def systems(
    graph: PlanGraph,
    sent: Sequence[SystemMap],
    split: linker.Split,
    output: LinkerOutput | None,
) -> list[LinkedSystem]:
    """Each planning map sent, as a stored system: its checked areas with the line
    items they resolve to, and the Linker's terms its own vocabulary holds."""
    out: list[LinkedSystem] = []
    for m in sent:
        if m.kind != "planning":
            continue
        vocab = model_map.vocabulary(graph, m.object)
        kept, dropped = model_map.kept_terms(output.terms, vocab) if output else ([], 0)
        areas = [
            LinkedArea(
                n=a.n,
                label=a.label,
                refs=a.refs,
                why=a.why,
                resolved=model_map.resolve(graph, m, a.refs),
            )
            for a in split.areas.get(m.object, [])
        ]
        out.append(
            LinkedSystem(
                kind="planning",
                object=m.object,
                label=m.label,
                version=m.version,
                tier=m.tier,
                areas=areas,
                terms=kept,
                terms_dropped=dropped,
                refs_dropped=0,
            )
        )
    return out


def plan_link(found: Sequence[LinkedSystem], *, valid: bool) -> plan.PlanLink | None:
    """The planning side ``plan.search`` reads: None without a valid reply or a model
    sent; the areas in reply order, then the order the systems were sent."""
    held = [s for s in found if s.kind == "planning"]
    if not (valid and held):
        return None
    areas = sorted(
        (
            plan.PlanArea(n=a.n, object=s.object, refs=a.resolved)
            for s in held
            for a in s.areas
        ),
        key=lambda a: a.n,
    )
    words = list(dict.fromkeys(t for s in held for t in s.terms))
    return plan.PlanLink(areas=areas, terms=words)


def choice(found: plan.PlanImpact, link: plan.PlanLink | None) -> PlanChoice:
    variant = plan.LINK_VARIANT if link is not None and not link.areas else None
    return PlanChoice(
        chosen_by=found.chosen_by or "none",
        variant=variant,
        models=[m.object for m in found.models],
        items=[i.ref for i in found.items],
    )


def ranked(stored: Link, graph: PlanGraph, query: str, near: Near | None) -> Link:
    """``stored`` with its ``plan``; unchanged when the project has no model. Pure:
    the explore job runs it off the event loop."""
    if not graph.models:
        return stored
    link = plan_link(stored.systems, valid=stored.state != "text_only")
    found = plan.search(graph, query, near, link=link)
    return stored.model_copy(update={"plan": choice(found, link)})


def line_items(graph: PlanGraph, chosen: PlanChoice | None) -> list[Slice]:
    """The stored choice's line items with a formula, read by ref as PROTOLAB reads
    them (``plan.by_ref``), as the Explorer's planning slices: each formula from line
    1, at its model's version. Note: an input line item (no formula) is left out:
    it holds no logic a claim about today could contradict."""
    if chosen is None or not chosen.items:
        return []
    found = plan.by_ref(graph, chosen.models, chosen.items)
    held = {m.object: m for m in found.models}
    return [
        Slice(
            ref=i.ref,
            path=f"{held[i.object].name} / {i.module} / {i.name}",
            commit=held[i.object].version,
            start_line=1,
            lines=tuple(i.formula.splitlines()[:SLICE_LINES]),
            kind="planning",
        )
        for i in found.items
        if i.formula
    ]
