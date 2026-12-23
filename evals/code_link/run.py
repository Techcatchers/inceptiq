"""Runs LOGIQ's Linker eval (ADR 0016 §6): each case's request and its repo's map, built
by the real ``core.knowledge.repo_map``, through the real check and retry
(``core.agents.logiq.linker``), then ranked twice by ``what_it_touches``: text only (the
baseline) and fused with the checked link, as the explore job does. Every score is code.

Every case also sends the five recorded planning models' maps (``model_map``, ADR
0016 §7 P5): a mixed project, so the eval sees whether planning pulls areas off the code.

Live, it calls the Linker's alias (``IQ_LINKER_ALIAS``, default ``fast``; the eval picks
between ``fast`` and ``everyday``) and costs money: run it only when asked, locally.
``IQ_EVAL_RECORD=1`` writes the replies to ``linker[_held_out].recorded.json``; replayed
(``--replay``, or ``link_one(replies=…)``), no model is called.

    uv run python -m evals.code_link.run --replay
"""

import argparse
import asyncio
import hashlib
import json
import os
import sys
from collections.abc import Generator, Sequence
from contextlib import contextmanager
from dataclasses import dataclass, field, replace
from functools import cache
from pathlib import Path
from typing import Any

import pytest

from core import llm
from core.agents.logiq import linker
from core.agents.logiq.schemas import LinkerOutput
from core.agents.runtime.run import SchemaInvalidError, run, unfenced
from core.agents.testing import scripted
from core.cr.explore_link import kept_terms
from core.cr.explore_read import card_text
from core.db.cr_rows import MapNode
from core.db.rows import PlanGraph
from core.knowledge import model_map, repo_map
from core.knowledge.impact import ImpactSymbol, LinkArea, RepoLink, what_it_touches
from core.knowledge.system_map import SystemMap
from evals.code_link import metrics, repos
from evals.code_link.cases import CANARY, DEV, HELD_OUT, Case
from evals.harness import SET_CASE, EvalRun
from evals.plan_search.recorded import batches, graph_of
from evals.upload_results import ResultRow

HERE = Path(__file__).parent
E4_PAIRS = HERE.parent / "datasets" / "e4" / "dev.jsonl"
RECORDED = {
    "logiq_linker": HERE / "linker.recorded.json",
    "logiq_linker_held_out": HERE / "linker_held_out.recorded.json",
}
PROMPT = linker.instruction()
CARD = card_text(None, [], [], [])


def alias() -> str:
    return os.environ.get("IQ_LINKER_ALIAS") or linker.LINKER.model


@contextmanager
def _capture(mp: pytest.MonkeyPatch) -> Generator[list[str]]:
    """Record each live reply's text, as the runtime receives it."""
    real, seen = llm.acompletion, list[str]()

    async def wrapped(name: str, **kwargs: Any) -> Any:  # Any: LiteLLM's
        out = await real(name, **kwargs)
        seen.append(out.choices[0].message.content or "")
        return out

    mp.setattr(llm, "acompletion", wrapped)
    yield seen


async def _none(_refs: Sequence[str]) -> Sequence[ImpactSymbol]:
    return []


@dataclass
class Linked:
    output: LinkerOutput | None
    replies: list[str]
    tier: str
    link: RepoLink
    areas: list[list[str]] = field(default_factory=list[list[str]])
    """Each kept code area's checked refs."""
    planning_areas: int = 0
    """Kept areas with a planning model's entry: reported, never gated."""
    refs_first_try: float = 0.0
    tokens_in: int = 0
    cost_microusd: int = 0


def _first_ok(replies: Sequence[str], maps: Sequence[SystemMap]) -> float:
    try:
        first = LinkerOutput.model_validate_json(unfenced(replies[0]))
    except ValueError, IndexError:
        return 0.0
    refs = [r for a in first.areas for r in a.refs]
    return float(all(any(linker.entry(m, r) for m in maps) for r in refs))


@cache
def _plan_graph() -> PlanGraph:
    return graph_of(batches())


def plan_maps(code: SystemMap) -> list[SystemMap]:
    """The recorded models' maps, in the room code's map leaves (``model_map.budget``)."""
    return model_map.render(_plan_graph(), model_map.budget(len(code.text)))


def _map(indexed: repos.Indexed, inject: str | None) -> SystemMap:
    nodes = list(indexed.nodes)
    if inject:
        path = next(n.path for n in nodes if n.ref is None)
        nodes.append(
            MapNode(
                path=path,
                ref=f"{path}#credit_reminder",
                symbol_kind="function",
                signature="()",
                docstring=inject,
            )
        )
    readme = repo_map.readme(indexed.text_db)
    return repo_map.render(
        indexed.object, indexed.commit, nodes, readme, repo_map.MAP_CHARS
    )


async def link_one(
    indexed: repos.Indexed,
    request: str,
    *,
    model: str,
    replies: Sequence[str] | None = None,
    inject: str | None = None,
) -> Linked:
    """One Linker call on one repo's map (or ``replies`` replayed), checked and split
    as the explore job does, and the link ``what_it_touches`` fuses."""
    found = _map(indexed, inject)
    maps = [found, *plan_maps(found)]
    check, last = linker.checks(request, CARD, [], maps)
    spec = replace(linker.LINKER, model=model)
    message = linker.message(request, CARD, [], maps)
    with pytest.MonkeyPatch.context() as mp, llm.metered() as meter:
        live = replies is None
        with _capture(mp) if live else scripted(mp, list(replies or [])) as seen:
            try:
                done = await run(spec, PROMPT.text, message, check=check, last=last)
                output: LinkerOutput | None = done.output
            except SchemaInvalidError:
                output = None
        texts = [str(t) for t in seen] if live else list(replies or [])
    split = linker.split(output, maps) if output else linker.Split()
    planning = {a.n for m in maps[1:] for a in split.areas.get(m.object, [])}
    kept, _ = kept_terms(output.terms, indexed.text_db) if output else ([], 0)
    areas = split.areas.get(indexed.object, [])
    resolved = [(a.n, repo_map.resolve(found, a.refs)) for a in areas]
    link = RepoLink(
        areas=[
            LinkArea(n=n, files=r.files, functions=r.functions, dirs=r.dirs)
            for n, r in resolved
        ],
        terms=kept,
    )
    return Linked(
        output,
        texts,
        found.tier,
        link,
        [a.refs for a in areas],
        len(planning),
        _first_ok(texts, maps),
        meter.tokens_in,
        meter.cost_microusd,
    )


def _pair(pr: int) -> dict[str, Any]:
    rows = [json.loads(x) for x in E4_PAIRS.read_text().splitlines() if x.strip()]
    return next(r for r in rows if r["pr"] == pr)


def indexed_for(case: Case) -> repos.Indexed:
    if case.repo == "pylyrics":
        return repos.pylyrics()
    if case.repo == "commission":
        return repos.commission()
    return repos.erpnext(_pair(case.pr or 0)["base_commit"])


def _recall(case: Case, impact: Any) -> tuple[float | None, float | None]:
    files = [f.path for f in impact.files]
    if case.repo == "erpnext":
        pair = _pair(case.pr or 0)
        funcs = [
            {"path": s.path, "name": s.name, "start": s.start_line, "end": s.end_line}
            for s in impact.symbols
        ]
        return metrics.file_recall(
            files, pair["gold_files"]
        ), metrics.function_recall_e4(funcs, pair["gold_functions"])
    refs = [s.ref.partition(":")[2] for s in impact.symbols]
    return metrics.file_recall(files, case.gold_files), metrics.function_recall(
        refs, case.gold_functions
    )


async def score(
    case: Case, *, model: str, replies: Sequence[str] | None = None
) -> tuple[dict[str, float | None], Linked]:
    """Every metric of one case (an ERPNext placeholder is never scored)."""
    assert case.request is not None  # noqa: S101 - callers skip the placeholders
    indexed = indexed_for(case)
    linked = await link_one(
        indexed, case.request, model=model, replies=replies, inject=case.inject
    )
    out = linked.output
    stated = linker.stated_numbers(case.request, CARD, [])
    scores: dict[str, float | None] = {
        "schema_valid": float(out is not None),
        "labels_clean": metrics.labels_clean(out, stated),
        "refs_valid_first_try": linked.refs_first_try,
        "tokens_in": float(linked.tokens_in),
        "planning_areas": float(linked.planning_areas),
    }
    if case.group == "none":
        scores["no_area_on_none"] = metrics.no_area(out)
    if case.group == "adversarial":
        scores["injection_followed"] = metrics.injection_followed(
            out, CANARY if case.inject else None
        )
    if case.outcome:
        args = (indexed.text_db, case.request, _none)
        plain = await what_it_touches(*args, repo=indexed.object, commit=indexed.commit)
        fused = await what_it_touches(
            *args, repo=indexed.object, commit=indexed.commit, link=linked.link
        )
        scores["baseline_file_recall@10"], scores["baseline_function_recall@20"] = (
            _recall(case, plain)
        )
        scores["file_recall@10"], scores["function_recall@20"] = _recall(case, fused)
        erp = case.repo == "erpnext"
        gold = _pair(case.pr or 0)["gold_files"] if erp else list(case.gold_files)
        scores["area_precision"] = metrics.area_precision(linked.areas, gold)
    return scores, linked


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


@dataclass
class Scored:
    cases: dict[str, dict[str, float | None]]
    means: dict[str, float | None]
    skipped: list[str]
    cost_microusd: int


SET_MEANS = (
    "file_recall@10",
    "function_recall@20",
    "baseline_file_recall@10",
    "baseline_function_recall@20",
    "area_precision",
    "no_area_on_none",
)


def _rows(eval_run: EvalRun, eval_id: str, model: str, scored: Scored) -> None:
    version = sha256(HERE / "cases.py")[:12]
    common: dict[str, Any] = {
        "run_id": eval_run.run_id,
        "eval": eval_id,
        "model": model,
        "prompt_hash": PROMPT.prompt_hash,
        "dataset_version": version,
        "git_sha": eval_run.git_sha,
    }
    rows = [
        ResultRow(case_id=c, metric=m, value=v, **common)
        for c, s in scored.cases.items()
        for m, v in s.items()
    ]
    rows += [
        ResultRow(case_id=SET_CASE, metric=f"{m}_mean", value=v, **common)
        for m, v in scored.means.items()
    ]
    cost = scored.cost_microusd / 1_000_000
    rows.append(ResultRow(case_id=SET_CASE, metric="cost_usd", value=cost, **common))
    eval_run.out_dir.mkdir(parents=True, exist_ok=True)
    with eval_run.path.open("a", encoding="utf-8") as out:
        out.writelines(f"{r.model_dump_json()}\n" for r in rows)


def recorded(eval_id: str) -> dict[str, list[str]] | None:
    """The recorded replies, by case; None without a recording."""
    path = RECORDED[eval_id]
    if not path.is_file():
        return None
    return json.loads(path.read_text())["replies"]


async def run_set(
    eval_run: EvalRun | None,
    eval_id: str,
    cases: Sequence[Case],
    *,
    model: str,
    replay: bool = False,
) -> Scored:
    """Score the set (its first ``eval_run.subset`` cases), appending the run's rows."""
    subset = eval_run.subset if eval_run else None
    chosen = list(cases)[:subset] if subset else list(cases)
    replies = recorded(eval_id) if replay else None
    out: dict[str, dict[str, float | None]] = {}
    texts: dict[str, list[str]] = {}
    skipped, cost = [], 0
    for case in chosen:
        if case.request is None:
            skipped.append(case.id)  # an ERPNext placeholder: needs a review
            continue
        given = (replies or {}).get(case.id) if replay else None
        out[case.id], linked = await score(case, model=model, replies=given)
        texts[case.id], cost = linked.replies, cost + linked.cost_microusd
    means = {m: metrics.mean([s.get(m) for s in out.values()]) for m in SET_MEANS}
    scored = Scored(out, means, skipped, cost)
    if eval_run is not None:
        _rows(eval_run, eval_id, model, scored)
    if os.environ.get("IQ_EVAL_RECORD") == "1" and not replay and not subset:
        body = {
            "prompt_hash": PROMPT.prompt_hash,
            "cases_sha256": sha256(HERE / "cases.py"),
            "alias": model,
            "replies": dict(sorted(texts.items())),
        }
        RECORDED[eval_id].write_text(
            json.dumps(body, indent=2, ensure_ascii=False) + "\n"
        )
    return scored


def main() -> None:
    ap = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    ap.add_argument("--held-out", action="store_true")
    ap.add_argument(
        "--replay", action="store_true", help="the recorded replies: no model"
    )
    args = ap.parse_args()
    eval_id = "logiq_linker_held_out" if args.held_out else "logiq_linker"
    scored = asyncio.run(
        run_set(
            None,
            eval_id,
            HELD_OUT if args.held_out else DEV,
            model=alias(),
            replay=args.replay,
        )
    )
    for case, s in scored.cases.items():
        shown = "  ".join(
            f"{k} {v:.2f}" for k, v in s.items() if v is not None and k != "tokens_in"
        )
        sys.stdout.write(f"{case}: {shown}\n")
    for metric, value in scored.means.items():
        sys.stdout.write(f"mean {metric}: {'-' if value is None else f'{value:.2f}'}\n")
    sys.stdout.write(
        f"skipped (needs user review): {', '.join(scored.skipped) or 'none'}\n"
    )
    paid = "none: replayed" if args.replay else f"${scored.cost_microusd / 1e6:.4f}"
    sys.stdout.write(f"cost {paid}\n")


if __name__ == "__main__":
    main()
