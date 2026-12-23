# E4 code-index eval

E4 (PRD 08 §2) asks: given an issue's text, does INCEPTIQ find where the fix lands? This folder holds the dev split, how it was built, and a runner that scores the **shipped** retrieval (`core.indexer` → `core.codetext` → `core.knowledge.impact.what_it_touches`, ADR 0005 §4). No model calls.

## Results on the dev split

10 issue → PR pairs from `frappe/erpnext`, each scored at the PR's base commit, with tests left out of the gold. "Files" is file recall@10; "functions" is function recall@20.

| Retrieval | Files | Functions |
|---|---|---|
| Text search only (BM25 over file text, the baseline) | 0.65 | — |
| Graph only, CodeGraph (BM25 seeds plus a walk at depth 2 or less) | 0.45 | 0.36 |
| Graph only, tree-sitter | 0.45 | 0.30 |
| Graph only, SCIP | 0.28 | 0.16 |
| **`hybrid-fn` as benched** (file text, then function bodies in the top 10 files) | **0.65** | **0.58** |
| **`hybrid-fn` as shipped**, from `run.py` | **0.65** | **0.55** |

So ADR 0005 finds the change by text and uses the graph (CodeGraph, which leaves 2.5% of calls unresolved against tree-sitter's 72%) only for what the chosen functions touch.
- The shipped version returns the same files as the bench on every pair, and one function fewer on 62630. FTS5's BM25 differs slightly from `rank_bm25`'s.
- Ten pairs give a direction, not a proof. The held-out E4 set decides.
- The comparison bench's adapters were removed once the decision was made.

## Run it

```sh
git -c core.hooksPath=/dev/null clone --filter=blob:none --no-recurse-submodules \
    https://github.com/frappe/erpnext.git /tmp/iq-bench/erpnext
uv run python -I evals/code_index/pairs.py --text-for evals/datasets/e4/dev.jsonl   # once: the issues' text
uv run python -m evals.code_index.run --repo /tmp/iq-bench/erpnext --pairs evals/datasets/e4/dev.jsonl
```

- About 9 minutes on a laptop: one CodeGraph index per pair.
- Results go to `/tmp/iq-e4/results.json`, outside the repo.
- The clone is untrusted data. Each tree comes from `git archive` through tarfile's `data` filter, and nothing in it is executed.

## The dataset: `evals/datasets/e4/dev.jsonl`

Rebuild it with `uv run python -I evals/code_index/pairs.py --repo /tmp/iq-bench/erpnext --out evals/datasets/e4/dev.jsonl <PR numbers>`. It uses one read-only GraphQL query (`gh api graphql`) plus `git diff` on the clone.

**The held-out E4 set must exclude these PR numbers:** 39237, 48667, 64461, 64259, 59947, 59612, 62630, 55102, 57628, 63798.

A pair qualifies only if its PR:
- was merged into `develop`;
- closes exactly one issue;
- changes at least one `.py` or `.js` file.

**The query** is the issue's title and body, never the PR's title. That text is its authors', so it isn't in the dataset: `pairs.py --text-for` fetches it to `/tmp/iq-e4/issues.json`, and each row's `issue_sha256` shows whether an issue was edited since it was recorded.

**The gold:**
- **Files:** the changed `.py` and `.js` files that exist at the base commit, excluding tests.
- **Functions:** the innermost `def` around each hunk's removed lines, found with Python's `ast` (`gold.py`), so the gold doesn't depend on any indexer.
- **A predicted function matches** when it has the same path, the same name and overlapping lines (`metrics.py`).

`uv run pytest evals/code_index -q` tests the gold and the metrics.

## With LOGIQ's Linker (`--link`, ADR 0016 §6)

E4's non-regression check for the fused ranking: the same 10 dev pairs, the issue's text as the request, the Linker's areas and terms fused with the text by reciprocal rank (k = 60). The gate is file@10 ≥ 0.63 and func@20 ≥ 0.53 (text only, minus 0.02); a miss switches to ADR 0016 §2's pre-registered split variant.

```sh
# once, paid (ask first): calls the Linker's alias per pair and records its replies
uv run python -m evals.code_index.run --repo /tmp/iq-bench/erpnext --pairs evals/datasets/e4/dev.jsonl \
    --link evals/code_index/linker.recorded.json --record
# then free: replays them
uv run python -m evals.code_index.run --repo /tmp/iq-bench/erpnext --pairs evals/datasets/e4/dev.jsonl \
    --link evals/code_index/linker.recorded.json
```
