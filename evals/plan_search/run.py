"""Score the planning search on a labelled set (ADR 0006 §6): ``cases.yaml``, the dev
set, or ``held_out.yaml``, judged once and never tuned on.

Each case's text goes through ``core.knowledge.plan.search`` over the five recorded
sandbox models built in memory exactly as ``plan_graph`` reads them once loaded
(``tests/test_golden.py`` checks the two agree through Postgres). Three rankings:

- ``text``: FTS5 alone (no model call);
- ``full_fusion``: the first build, kept here only to be compared: RRF of the text
  and cosine top 50, no floor, models by their share of the fused top 20;
- ``split``: what ``what_it_reads`` runs with ``IQ_PLAN_EMBEDDINGS`` on (models by
  text, fusion within them, the cosine floor).

``--fused`` adds the last two: it embeds every line item and case once on the real
``embed`` alias (it needs that alias's environment and credentials), caches the vectors
under ``/tmp`` (never committed), and reports what the fresh calls cost. ``--sweep``
(dev set only) prints the split ranking at every floor from 0.00 to 1.00 and the one
chosen: the best right-model@1, then recall@20, then the middle of the tied run.

    uv run python -m evals.plan_search.run [--cases …] [--fused [--cache PATH]] [--sweep]
        [--link [--repo commission|erpnext|none] [--live]]

``--cases`` takes one set, or both dev sets to pool them (``cases.yaml held_out.yaml``),
as ``--link``'s variant is chosen on.

``--link`` (ADR 0016 §7 P5, ``link.py``) adds LOGIQ's Linker: replayed from its
recording, never a model call, unless ``--live`` (paid).

recall@20: the share of a case's gold line items in step 1's items, over the cases
with gold. right-model@1: ``models[0]`` is the labelled model, or ``models`` is empty
for a case labelled with none.
"""

import argparse
import asyncio
import json
import os
import sys
from collections import Counter
from collections.abc import Sequence
from pathlib import Path

import yaml

from core.codetext import terms
from core.db.rows import PlanGraph
from core.knowledge import plan
from evals.code_index.metrics import mean, recall_at_k
from evals.plan_search import vectors
from evals.plan_search.recorded import batches, graph_of

CASES = Path(__file__).with_name("cases.yaml")
DEV_SETS = frozenset({"cases", "held_out"})
"""The dev sets (ADR 0016 §7 P5: the 13 Nov held-out set was read, so it is dev now);
``held_out_2`` is never pooled with them."""
THRESHOLD = {"recall@20": 0.85, "right_model@1": 0.90}
type Near = Sequence[tuple[int, float]]
type Ranked = tuple[list[str], str | None]
"""Step 1's items as ``<model> / <module> / <line item>``, and the first model's name."""


def ranked(
    graph: PlanGraph,
    query: str,
    near: Near | None = None,
    *,
    link: plan.PlanLink | None = None,
    variant: plan.Variant = plan.LINK_VARIANT,
) -> Ranked:
    impact = plan.search(graph, query, near, link=link, variant=variant)
    names = {m.object: m.name for m in graph.models}
    labels = [f"{names[i.object]} / {i.module} / {i.name}" for i in impact.items]
    return labels, impact.models[0].name if impact.models else None


def full_fusion(graph: PlanGraph, query: str, near: Near) -> Ranked:
    """The first build: no floor, and the models by their share of the fused top."""
    items = sorted(graph.items, key=lambda it: (it.object, it.ref))
    index = {it.node_id: i for i, it in enumerate(items)}
    text = plan.text_top(items, terms(query), plan.K_FUSE)
    meaning = [index[n] for n, _ in near[: plan.K_FUSE]]
    rows = [items[i] for i in plan.fuse([text, meaning])[: plan.K_ITEMS]]
    names = {m.object: m.name for m in graph.models}
    share = Counter(r.object for r in rows)
    best = {r.object: rank for rank, r in reversed(list(enumerate(rows)))}
    first = min(share, key=lambda o: (-share[o], best[o], o), default=None)
    labels = [f"{names[r.object]} / {r.module} / {r.name}" for r in rows]
    return labels, names[first] if first else None


def score(case: dict, got: Ranked) -> dict:
    labels, top = got
    return {
        "id": case["id"],
        "group": case["group"],
        "recall@20": recall_at_k(labels, case["gold"], plan.K_ITEMS),
        "right_model@1": float(top == case["model"]),
        "top_model": top,
    }


def summary(rows: list[dict]) -> dict:
    out: dict = {}
    for metric in THRESHOLD:
        out[metric] = mean([r[metric] for r in rows])
        for group in ("own_words", "paraphrase", "distractor"):
            out[f"{metric}:{group}"] = mean(
                [r[metric] for r in rows if r["group"] == group]
            )
    out["meets_threshold"] = all(out[m] >= t for m, t in THRESHOLD.items())
    return out


def unresolved(cases: list[dict], graph: PlanGraph) -> list[str]:
    """Each case's model, gold or injected item that the recorded models don't hold."""
    names = {m.object: m.name for m in graph.models}
    items = {f"{names[i.object]} / {i.module} / {i.name}" for i in graph.items}
    bad = []
    for c in cases:
        refs = [*c["gold"], *([c["inject"]["item"]] if "inject" in c else [])]
        bad += [f"{c['id']}: {r}" for r in refs if r not in items]
        if c["model"] is not None and c["model"] not in names.values():
            bad.append(f"{c['id']}: model {c['model']}")
    return bad


def sweep(cases: list[dict], graph: PlanGraph, nears: Sequence[Near]) -> dict:
    """The split ranking at each floor 0.00…1.00, and the floor chosen: the best
    (right-model@1, recall@20), then the middle of the first run of floors tied on
    it (lower when the run is even)."""
    table: list[tuple[float, float]] = []
    for step in range(101):
        plan.COS_FLOOR = step / 100
        got = summary(
            [
                score(c, ranked(graph, c["text"], n))
                for c, n in zip(cases, nears, strict=True)
            ]
        )
        table.append((got["right_model@1"], got["recall@20"]))
    best = max(table)
    start = table.index(best)
    end = start
    while end + 1 < len(table) and table[end + 1] == best:
        end += 1
    return {
        "table": {f"{s / 100:.2f}": list(row) for s, row in enumerate(table)},
        "best": {"right_model@1": best[0], "recall@20": best[1]},
        "tied_run": [start / 100, end / 100],
        "chosen": (start + end) // 2 / 100,
    }


def load(paths: Sequence[Path]) -> list[dict]:
    """Every case of ``paths``, in order. With more than one set each id becomes
    ``<set>/<id>``, so two dev sets pool without a clash."""
    many = len(paths) > 1
    return [
        c | {"id": f"{p.stem}/{c['id']}"} if many else c
        for p in paths
        for c in yaml.safe_load(p.read_text(encoding="utf-8"))
    ]


def _link(
    args: argparse.Namespace,
    loaded: list[dict],
    graph: PlanGraph,
    nears: Sequence[Near | None],
) -> tuple[dict, list[dict]]:
    """``--link``: every case (the adversarial ones too) through the Linker, replayed
    from each set's recording unless ``--live``; the cosine lists only with
    ``--fused``. The variant is chosen on the dev sets pooled, never on held out."""
    from evals.plan_search import link  # noqa: PLC0415 - it imports this module

    repo, paths, many = args.repo or "commission", args.cases, len(args.cases) > 1

    def key(path: Path, case_id: str) -> str:
        return f"{path.stem}/{case_id}" if many else case_id

    replies = None
    if not args.live:
        replies = {
            key(p, k): v
            for p in paths
            for k, v in link.recorded(link.recorded_path(p, repo), p).items()
        }
    model = link.alias()
    out, texts, rows = asyncio.run(
        link.report(
            loaded,
            graph,
            nears,
            dev=all(p.stem in link.DEV for p in paths),
            code=link.code_map(repo),
            model=model,
            replies=replies,
        )
    )
    if args.live and os.environ.get("IQ_EVAL_RECORD") == "1":
        for p in paths:
            prefix = key(p, "")
            mine = {
                k.removeprefix(prefix): v
                for k, v in texts.items()
                if k.startswith(prefix)
            }
            link.write_recording(link.recorded_path(p, repo), p, model, mine)
    return out | {"repo": repo, "replayed": not args.live}, rows


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--cases", type=Path, nargs="+", default=[CASES])
    ap.add_argument("--fused", action="store_true")
    ap.add_argument("--sweep", action="store_true")
    ap.add_argument("--cache", type=Path, default=vectors.CACHE)
    ap.add_argument("--link", action="store_true", help="with LOGIQ's Linker")
    ap.add_argument("--repo", choices=("commission", "erpnext", "none"))
    ap.add_argument("--live", action="store_true", help="call the Linker: paid")
    args = ap.parse_args()
    if (args.live or args.repo) and not args.link:
        ap.error("--live and --repo go with --link")
    if args.sweep and [c.resolve() for c in args.cases] != [CASES.resolve()]:
        ap.error("--sweep chooses the floor on the dev set, cases.yaml, only")
    if len(args.cases) > 1 and any(c.stem not in DEV_SETS for c in args.cases):
        ap.error("only the dev sets pool; a held-out set runs alone, once")
    loaded = load(args.cases)
    graph = graph_of(batches())
    unknown = unresolved(loaded, graph)
    if unknown:
        ap.error(f"labels not in the recorded models: {unknown}")
    # The adversarial case is scored apart (ADR 0016 P5); --link plants its notes.
    cases = [c for c in loaded if c["group"] != "adversarial"]
    rows = [score(c, ranked(graph, c["text"])) for c in cases]
    out: dict = {"text": summary(rows)}
    adversarial = [score(c, ranked(graph, c["text"])) for c in loaded if c not in cases]
    if adversarial:
        out["adversarial_text"] = adversarial
    nears: list[Near | None] = [None] * len(loaded)
    if args.fused or args.sweep:
        items, cost_items = vectors.embedded(
            [vectors.item_text(it) for it in graph.items], args.cache
        )
        queries, cost_queries = vectors.embedded([c["text"] for c in cases], args.cache)
        by_text = items | queries
        nears = [
            vectors.nearest(graph, by_text, c["text"]) if c in cases else None
            for c in loaded
        ]
        if args.sweep:
            out["sweep"] = sweep(cases, graph, [n for n in nears if n is not None])
            plan.COS_FLOOR = out["sweep"]["chosen"]
        paired = [(c, n) for c, n in zip(loaded, nears, strict=True) if n is not None]
        full = [score(c, full_fusion(graph, c["text"], n)) for c, n in paired]
        rows = [score(c, ranked(graph, c["text"], n)) for c, n in paired]
        out |= {
            "full_fusion": summary(full),
            "split": summary(rows),
            "floor": plan.COS_FLOOR,
            "cost": {"line_items": cost_items, "queries": cost_queries},
        }
    if args.link:
        out["link"], link_rows = _link(args, loaded, graph, nears)
        rows += link_rows
    for row in rows:
        sys.stdout.write(json.dumps(row) + "\n")
    sys.stdout.write(json.dumps(out, indent=2) + "\n")


if __name__ == "__main__":
    main()
