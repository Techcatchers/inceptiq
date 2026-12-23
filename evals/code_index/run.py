"""Score the shipped code index on E4's dev split (ADR 0005 §4, task 6).

Each pair's issue text goes through the same path a CR takes: ``core.indexer`` (CodeGraph),
``core.codetext`` (the FTS5 ``text.db``) and ``core.knowledge.impact.what_it_touches``,
on ERPNext at the PR's base commit. No model calls. The repo is untrusted data: trees come
from ``git archive`` through tarfile's ``data`` filter, and nothing in them is executed.

    uv run python -m evals.code_index.run --repo /tmp/iq-bench/erpnext \
        --pairs evals/datasets/e4/dev.jsonl

The issues' text isn't in the dataset (it's its authors'): fetch it once with
``pairs.py --text-for`` (see the README), or this stops and says so.

``--link FILE`` (ADR 0016 §6, E4's non-regression check) fuses LOGIQ's Linker's
areas and terms into the ranking, replaying the replies recorded in ``FILE`` (no model);
with ``--record`` it calls the Linker's alias once per pair (paid: ask first) and
writes them there. ``--link`` needs every pair recorded.
"""

import argparse
import asyncio
import json
import shutil
import subprocess
import sys
import tarfile
from collections.abc import Sequence
from pathlib import Path

from core import codetext, indexer
from core.knowledge.impact import Impact, ImpactSymbol, what_it_touches
from evals.code_index.metrics import func_recall_at_k, mean, recall_at_k
from evals.code_index.pairs import ISSUES, digest


def with_text(rows: list[dict], issues: Path) -> list[dict]:
    """Each pair with its issue's ``text``. Missing text stops the run; text edited since
    the pair was recorded is reported, since the baselines were scored on the old one."""
    texts = json.loads(issues.read_text()) if issues.is_file() else {}
    missing = sorted({str(p["pr"]) for p in rows} - set(texts))
    if missing:
        raise SystemExit(
            f"no issue text for {missing} in {issues}: fetch it with"
            " `uv run python -I evals/code_index/pairs.py --text-for <pairs>`"
        )
    for p in rows:
        if digest(texts[str(p["pr"])]) != p["issue_sha256"]:
            sys.stderr.write(
                f"#{p['pr']}: the issue was edited since it was recorded\n"
            )
    return [p | {"text": texts[str(p["pr"])]} for p in rows]


def export(repo: Path, sha: str, dest: Path) -> Path:
    """``git archive`` → a plain tree: no .git, hooks or submodules, regular files only."""
    dest.mkdir(parents=True)
    git = shutil.which("git") or "git"
    proc = subprocess.Popen(  # noqa: S603 - fixed argv, no shell
        [git, "-C", str(repo), "archive", "--format=tar", sha], stdout=subprocess.PIPE
    )
    assert proc.stdout is not None  # noqa: S101 - stdout=PIPE above
    with proc.stdout, tarfile.open(fileobj=proc.stdout, mode="r|") as tar:
        tar.extractall(dest, filter="data")  # the pipe is closed, never left to the GC
    if proc.wait():
        raise RuntimeError(f"git archive {sha} failed")
    return dest


async def no_graph(_refs: Sequence[str]) -> Sequence[ImpactSymbol]:
    return []  # step 2 (touches) doesn't change step 1's ranking, which is what E4 scores


async def _rank(
    pair: dict, db: Path, nodes: list, replies: dict[str, list[str]] | None
) -> tuple[Impact, list[str]]:
    """The ranking, fused with the Linker's link when ``replies`` is given (a pair's
    recorded replies, or ``[]`` to call it live and record them)."""
    query = pair["text"]
    link, said = None, list[str]()
    if replies is not None:
        from evals.code_link import repos as link_repos  # noqa: PLC0415 - only with --link
        from evals.code_link.run import alias, link_one  # noqa: PLC0415

        indexed = link_repos.Indexed(
            pair["repo"], pair["base_commit"], db, link_repos.map_nodes(nodes)
        )
        given = replies.get(str(pair["pr"])) or None
        linked = await link_one(indexed, query, model=alias(), replies=given)
        link, said = linked.link, linked.replies
    impact = await what_it_touches(
        db, query, no_graph, repo=pair["repo"], commit=pair["base_commit"], link=link
    )
    return impact, said


def score(
    pair: dict, repo: Path, work: Path, replies: dict[str, list[str]] | None = None
) -> dict:
    tree = export(repo, pair["base_commit"], work / "tree")
    try:
        ix = indexer.index(tree)
        db = work / "text.db"
        codetext.build(tree, db, ix.nodes)
        impact, said = asyncio.run(_rank(pair, db, ix.nodes, replies))
    finally:
        shutil.rmtree(work)
    if replies is not None:
        replies[str(pair["pr"])] = said
    funcs = [
        {"path": s.path, "name": s.name, "start": s.start_line, "end": s.end_line}
        for s in impact.symbols
    ]
    return {
        "file_recall@10": recall_at_k(
            [f.path for f in impact.files], pair["gold_files"], 10
        ),
        "func_recall@20": func_recall_at_k(funcs, pair["gold_functions"], 20),
    }


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument(
        "--repo", type=Path, required=True, help="a local clone of frappe/erpnext"
    )
    ap.add_argument("--pairs", type=Path, required=True)
    ap.add_argument("--issues", type=Path, default=ISSUES)
    ap.add_argument("--work", type=Path, default=Path("/tmp/iq-e4/work"))  # noqa: S108 - scratch, outside the repo
    ap.add_argument("--out", type=Path, default=Path("/tmp/iq-e4/results.json"))  # noqa: S108 - outside the repo
    ap.add_argument("--link", type=Path, help="the Linker's recorded replies (JSON)")
    ap.add_argument("--record", action="store_true", help="call the Linker: paid")
    args = ap.parse_args()
    rows = [json.loads(x) for x in args.pairs.read_text().splitlines() if x.strip()]
    rows = with_text(rows, args.issues)
    replies: dict[str, list[str]] | None = None
    if args.link:
        replies = {} if args.record else json.loads(args.link.read_text())["replies"]
        missing = {str(p["pr"]) for p in rows} - set(replies or {})
        if missing and not args.record:
            raise SystemExit(f"--link: no recorded reply for {sorted(missing)}")
    out = {
        str(p["pr"]): score(p, args.repo, args.work / str(p["pr"]), replies)
        for p in rows
    }
    if args.link and args.record:
        args.link.write_text(json.dumps({"replies": replies}, indent=2) + "\n")
    for pr, r in out.items():
        sys.stdout.write(
            f"#{pr}  files {r['file_recall@10']:.2f}  functions {r['func_recall@20']:.2f}\n"
        )
    for k in ("file_recall@10", "func_recall@20"):
        sys.stdout.write(f"mean {k}: {mean([r[k] for r in out.values()]):.2f}\n")
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(out, indent=2))


if __name__ == "__main__":
    main()
