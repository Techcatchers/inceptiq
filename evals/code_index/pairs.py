"""Build E4 issue → PR pairs (dev split) from GitHub's public API and a local clone.

    uv run python -I evals/code_index/pairs.py --repo /tmp/iq-bench/erpnext \
        --out evals/datasets/e4/dev.jsonl 39237 48667 ...

The issues' text belongs to the people who wrote it, so it never goes in the dataset:
the row keeps its sha256, and the text goes to ``--issues``. Fetch the
text alone, for the pairs already in a dataset, with:

    uv run python -I evals/code_index/pairs.py --text-for evals/datasets/e4/dev.jsonl

Read-only: one GraphQL query through `gh api` (no mutation), then `git diff` and
`git show` on the clone. Nothing in the clone is executed.
"""

import argparse
import hashlib
import json
import shutil
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))  # -I drops the script dir

from evals.code_index.gold import is_code, is_test, parse_hunks, touched_functions

ISSUES = Path("/tmp/iq-e4/issues.json")  # noqa: S108 - outside the repo
"""Each PR's issue text, as fetched: ``{"<pr>": "<title>\\n<body>"}``."""

_PR_FIELDS = """number url mergedAt baseRefName
  mergeCommit { oid parents(first: 3) { nodes { oid } } }
  closingIssuesReferences(first: 3) { totalCount nodes { number title body url } }"""


def _run(*args: str, cwd: Path | None = None) -> str:
    exe = shutil.which(args[0])
    if exe is None:
        raise SystemExit(f"{args[0]} not found on PATH")
    return subprocess.run(  # noqa: S603 - fixed argv, no shell
        [exe, *args[1:]], cwd=cwd, check=True, capture_output=True, text=True
    ).stdout


def fetch_prs(owner: str, name: str, numbers: list[int]) -> list[dict]:
    fields = " ".join(
        f"p{n}: pullRequest(number: {n}) {{ {_PR_FIELDS} }}" for n in numbers
    )
    query = f'query {{ repository(owner: "{owner}", name: "{name}") {{ {fields} }} }}'
    data = json.loads(_run("gh", "api", "graphql", "-f", f"query={query}"))
    repo = data["data"]["repository"]
    return [repo[f"p{n}"] for n in numbers]


def issue_text(pr: dict) -> str:
    issue = pr["closingIssuesReferences"]["nodes"][0]
    return f"{issue['title']}\n{issue['body'] or ''}"


def digest(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()


def keep_text(prs: list[dict], path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    texts = {str(pr["number"]): issue_text(pr) for pr in prs}
    path.write_text(json.dumps(texts, indent=2, ensure_ascii=False) + "\n")


def build_pair(repo: Path, owner: str, name: str, pr: dict) -> dict:
    issues = pr["closingIssuesReferences"]
    if issues["totalCount"] != 1:
        raise SystemExit(
            f"PR {pr['number']} closes {issues['totalCount']} issues, not 1"
        )
    issue = issues["nodes"][0]
    merge = pr["mergeCommit"]["oid"]
    base = pr["mergeCommit"]["parents"]["nodes"][0]["oid"]  # the merge's first parent
    changed = _run(
        "git", "diff", "--name-status", "--no-renames", base, merge, cwd=repo
    )
    status: dict[str, str] = {}  # path → A/M/D
    for line in changed.splitlines():
        st, path = line.split("\t", 1)
        status[path] = st
    code = [p for p in status if is_code(p)]
    if not code:
        raise SystemExit(f"PR {pr['number']} changes no .py or .js file")
    gold_files = sorted(p for p in code if status[p] != "A" and not is_test(p))
    diff = _run(
        "git", "diff", "-U0", "--no-renames", base, merge, "--", *gold_files, cwd=repo
    )
    gold_funcs = []
    for path, hunks in sorted(parse_hunks(diff).items()):
        if path.endswith(".py"):
            source = _run("git", "show", f"{base}:{path}", cwd=repo)
            gold_funcs += [
                {
                    "path": path,
                    "qualname": f.qualname,
                    "name": f.name,
                    "start": f.start,
                    "end": f.end,
                }
                for f in touched_functions(source, hunks)
            ]
    base_date = _run("git", "show", "-s", "--format=%cI", base, cwd=repo).strip()
    return {
        "id": f"{owner}/{name}#{pr['number']}",
        "split": "dev",
        "repo": f"{owner}/{name}",
        "issue": issue["number"],
        "issue_url": issue["url"],
        "issue_sha256": digest(issue_text(pr)),
        "pr": pr["number"],
        "pr_url": pr["url"],
        "merged_at": pr["mergedAt"],
        "merge_commit": merge,
        "base_commit": base,
        "base_date": base_date,
        "changed_files": sorted(status),
        "test_files": sorted(p for p in code if is_test(p)),
        "gold_files": gold_files,
        "gold_functions": gold_funcs,
    }


def main() -> None:
    ap = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    ap.add_argument("--repo", type=Path, help="a clone of the repo (data only)")
    ap.add_argument("--slug", default="frappe/erpnext")
    ap.add_argument("--out", type=Path)
    ap.add_argument("--issues", type=Path, default=ISSUES)
    ap.add_argument(
        "--text-for", type=Path, help="a dataset: fetch its issues' text, build nothing"
    )
    ap.add_argument("prs", type=int, nargs="*")
    args = ap.parse_args()
    owner, name = args.slug.split("/")
    if args.text_for:
        lines = args.text_for.read_text().splitlines()
        numbers = [json.loads(x)["pr"] for x in lines if x.strip()]
        keep_text(fetch_prs(owner, name, numbers), args.issues)
        sys.stdout.write(f"{len(numbers)} issues' text in {args.issues}\n")
        return
    if not (args.repo and args.out and args.prs):
        ap.error("--repo, --out and the PR numbers are needed to build pairs")
    prs = fetch_prs(owner, name, args.prs)
    keep_text(prs, args.issues)
    rows = [build_pair(args.repo, owner, name, pr) for pr in prs]
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows))
    for r in rows:
        sys.stdout.write(
            f"#{r['pr']} issue {r['issue']}: {len(r['gold_files'])} files, "
            f"{len(r['gold_functions'])} functions, base {r['base_commit'][:10]}\n"
        )


if __name__ == "__main__":
    main()
