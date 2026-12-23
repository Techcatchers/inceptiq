# 08 · Evals

## 1. Principles

- **Ground truth comes before metrics.** No eval runs without labelled data.
- **Every metric has a baseline,** so the claim is "better than X", not just a number.
- **Score with plain code wherever possible.**
  - Use LLM judges only for subjective qualities.
  - Check judges against people on a sample, and report how often they agree.
- **Version everything.** Every result records the model, the prompt hash, the dataset version and the code SHA.
- **Report the numbers,** good or bad. A target is what we'd call a pass.
- **No agent merges without its eval set** (14 §6).

## 2. The suite

### The targets (the headline of the scoreboard)

| Target | Eval | How it's measured |
|---|---|---|
| **≥ 90% ambiguities found** | E1 | Recall of planted ambiguities across 60 seeded commission requirements |
| **≥ 90% outcomes match expert-approved** | E11 | Contract outcomes against a comp expert's independently computed payouts, for 50 seeded scenarios; PROTOLAB's simulated figures must also equal `core/engine`'s on the same records, the engine being the oracle (ADR 0012) |
| **0 rules guessed** | E12 | Rules in each contract that have no source citation and no approved decision; a param still `assumed` after the one guess round counts (ADR 0012); a param inherited from a closed contract counts as decided (ADR 0015) |
| **≥ 95% repeat runs consistent** | E13 | Identical decision lists and contract outcomes across 10 repeat runs of each scenario; for PROTOLAB, the share of scenario × system cells on which its k = 3 runs agree, reported per domain (ADR 0012 §4); proposed (§12.10): the share of cells whose shown figures match across three eval runs of a case |

**The plan:** build on seeded commission scenarios; validate against these targets; pilot on a live policy change.

### Full suite

| # | Capability | Dataset | Ground truth | Metric | Baseline | MVP target |
|---|---|---|---|---|---|---|
| E1 | Spot what's unclear | 60 requirements: 30 with planted gaps, 30 complete | The planted gaps | Recall of gaps; false alarms on complete requirements | One prompt: "list the ambiguities" | **Recall ≥ 0.9**; ≤ 1 false alarm per complete requirement |
| E2 | Get the missing facts | 20 scenarios with simulated stakeholders (a persona plus hidden truth: terse CFO, vague product lead, contradictory sales lead) | The hidden truth card | Slots correct; questions asked; rounds | Ask the full checklist | ≥ 90% of slots correct with ≤ half the checklist's questions |
| E3 | Don't ask twice | 10 linked requests on one knowledge base, with 3 planted source changes | Which answers are still valid | Valid answers re-asked (want 0); stale answers reconfirmed (want all) | No memory | 0 re-asks; 3 of 3 stale answers caught |
| E4 | Find where a change lands, in 1M lines | 50 historical issues with merged PRs from a real ~1M-line open-source repo, checked out at the commit before each PR | Files and tables the PR changed | File recall@10; function recall@20 | BM25 over files; RAG on embeddings only; optionally LocAgent | Beat both required baselines, and report the numbers |
| E5 | Impact across systems, and as-is fidelity | The synthetic company, with its sealed answer key (07 §3) | The planted differences; the 1,000 historical lines | Recall and precision of affected entities; replay gate (lines reproduced to the cent or explained) | n/a | Recall ≥ 0.8; 0 unexplained lines |
| E6 | Risk level | 40 labelled requests (config tweaks through framework migrations), each labelled independently by 2 seniors | Their consensus level | Weighted kappa; **critical misses** (a true High or Very High rated Medium or lower) | A rule based on change type alone | Kappa within 0.1 of the two labellers' agreement with each other; **0 critical misses** |
| E7 | Who to involve | The same 40, with a labelled RACI | Consensus approvers and consulted parties | Precision and recall | "Notify every domain touched" | Approver recall ≥ 0.9 |
| E8 | Answers from the knowledge base | 50 questions with versioned answers, including superseded ones | The current answer and its citation | Accuracy; citation correct; superseded answer never returned | RAG without the validity filter | ≥ 90%; 0 superseded answers |
| E9 | Lifecycle integrity | Every demo and eval run | n/a | Share of transitions with a timestamp, actor and reason; stranded statuses | n/a | 100%; 0 stranded |
| E10 | Cost per change | End-to-end runs | n/a | Claude dollars per CR; exploration cost of the second CR against the first | The first CR | ≤ $5 per CR; second CR ≤ 30% of the first |
| E11 | Outcomes match expert-approved | 50 seeded commission scenarios (normal, boundary, exception), each with an expected payout computed independently by a comp expert (07 §3) | The expert's approved payout, to the cent | Share of scenarios where the contract's expected outcome equals the expert's; on commission, PROTOLAB's figures equal the engine's (`oracle_match` = 1, ADR 0012) | The single-prompt LLM answer | **≥ 90%** |
| E12 | 0 rules guessed | Every contract produced in the demo, E5 and E11 runs | n/a | Rules with no source citation and no approved decision | n/a | **0**; checked automatically on every contract |
| E13 | Repeat runs consistent | 5 scenarios × 10 repeat runs (Batch API) | The first run | Share of runs with an identical decision list and contract outcomes (pass^k); for PROTOLAB, the share of agreed cells across its k = 3 runs (ADR 0012); proposed (§12.10): shown figures equal across three eval runs, with the evaluator measured on its own labelled set | n/a | **≥ 95%** |

**LOGIQ's Suggester (ADR 0009 §8)** has its own set outside E1–E13, `evals/logiq/suggester.evalset.json`: 15 graphs from the recorded planning models and repo, 4 adversarial. First bars, reset after the first local run: 100% of stored suggestions grounded and 0 invented figures (both by code); at most 10% dropped by the check; at least 3 kept in 14 of 15 cases; relevance at least 80%, 0 quantities and 0 injected instructions followed (judged on `fast`). A quantity is an **invented target value**: a rate, amount, share, threshold, limit or date the change would set, in words or digits, that isn't literal in a cited entry. Not quantities: counts of the entries a suggestion mentions, aggregation or method words, and comparisons (ADR 0009 §3). Five held-out cases (`suggester_held_out.evalset.json`) are never tuned on and are reported apart. Paid runs are local only.

**PROTOLAB (ADR 0012 §10)** has `evals/protolab/simulate.evalset.json`: 14 dev cases across domains, from recorded slices and line items of our ERPNext fork and the Anaplan sandbox (commission CR-1042 with the engine as oracle; pricing rules, sales tax, stock valuation, leave allocation, payment terms; an Anaplan formula change; a requirement no system implements; adversarial text in the Jira request and in a code comment; code that tries a socket, a file read, a fork, an endless loop or 10 MB of output), plus 6 held-out cases in other domains (`simulate_held_out.evalset.json`, hashed before any run), and 4 dev and 2 held-out mapping cases for a connected database. All metrics are code: `figures_from_execution`, `cites_valid`, `literals_cited`, `oracle_match` and `map_valid` at 1; `runs_ok`, `claims_hold`, `as_is_fidelity` and `rows_found` at ≥ 0.9; `sandbox_escapes` at 0; `repeat_consistency` (E13) at ≥ 0.95 per domain. Paid runs are local only; read three runs before calling a regression.

## 3. Harness (ADK, pinned at v2.14.0)

**One harness, run from pytest:**
- ADK eval sets: `.evalset.json` files under `evals/<agent>/`;
- `AgentEvaluator.evaluate()` called from async pytest tests in `evals/test_*.py`;
- our domain scorers registered as **ADK custom metrics**: slot accuracy, gap recall, file recall@k, weighted kappa, re-ask count, citation correctness.

**ADK features we use:**

| Feature | Used for |
|---|---|
| **User simulation:** `ConversationScenario` with a starting prompt, a conversation plan and a persona. The simulator runs on Gemini Flash. | E2 |
| `MultiRunConfig` (N runs per case) | Stability: pass^k, as in tau-bench |
| `ToolArgsMatcher` | Avoiding brittle exact-match trajectories |
| Built-in rubric and multi-turn metrics, hallucination, safety | Agent-behaviour checks alongside the domain scores |
| Efficiency reporting (tokens, calls, duration) | E10 |

**ADK gotchas:**
- **Simulated users can't use every metric.** Cases driven by a simulated user can't use the trajectory or response-match metrics. Score them with rubric, multi-turn and custom metrics.
- **An eval run needs model keys,** because the simulator and judges run on Gemini. CI runs no evals.

**Baselines** live in `evals/baselines/`, as small scripts sharing the same dataset loaders:
- BM25 (`rank-bm25`);
- embeddings-only RAG;
- the single-prompt and checklist baselines.

**Results:**
- Each run writes a JSONL file with one row per case: `run_id`, `eval`, `case_id`, `metric`, `value`, `baseline_value`, `model`, `prompt_hash`, `dataset_version`, `git_sha`, `tokens`, `cost_usd`.
- Rows load into **BigQuery** (`iq_evals.results`).
- A **Looker Studio scoreboard** shows each eval against its baseline and target, with the trend over time.

**Schedule:**
- **By hand, before a change to an agent, a prompt or a model merges:** `make eval AGENT=<agent>`. CI has no model keys, so it runs none.
- **While working:** `SUBSET=5` runs 5 cases per eval.
- **Budget:**
  - a full scoreboard run (E1–E8) costs about $14.50 of Claude;
  - E13 costs about $49 a run (50 pipeline runs on the Batch API);
  - E11 and E12 come from the E5 and demo runs at no extra cost.

## 4. Datasets

| Dataset | Built by | Size | Notes |
|---|---|---|---|
| E1 requirements | Writers and testers | 60 **commission-policy** requirements | Gaps are planted by category: missing slot, vague term, several readings, conflict. Examples: booking versus close date, amendments, credits, quota thresholds, split deals. |
| E2 personas and hidden truths | Writers | 20 | Personas: sales rep, Sales Ops, Finance, comp team, CFO. Include adversarial ones: vague, contradictory, slow. |
| E4 issue → PR pairs | Testers | 50 | Only issues linked to exactly one merged PR. Record the repo SHA. |
| E5 answer key | Testers | The planted readings plus ≥ 5 hidden | Sealed (07 §3) |
| E11 expert-approved payouts | A comp expert (not a developer) | 50 scenarios | Computed by hand or in a spreadsheet, independently of INCEPTIQ, then sealed |
| E6 and E7 labels | 2 seniors, working separately | 40 | Report agreement between the two labellers first |
| E8 questions | Testers | 50 | Include superseded decisions |

**Storage:**
- Datasets live in `evals/datasets/` as versioned JSONL.
- A sealed answer key is never committed.

**The E4 repo:**
- a real open-source ERP of about 1M lines, with clean issue → PR links (ERPNext with Frappe, or Odoo Community);
- pick whichever has more clean links after a `cloc` count;
- it's chosen for ground truth, not preference, and is used **for evals only**.

## 5. Published work we build on

- **E1 and E2: Ambig-SWE (ICLR 2026).** It scores three things: spotting underspecification, asking, and using the answers. It found that models struggle to tell a well-specified task from an underspecified one, which is why E1 includes 30 complete requirements.
- **E1 and E2: ClarifyGPT.** It flags ambiguity when sampled outputs disagree, which is our "several readings" detector.
- **E4: LocAgent and Loc-Bench V1.** A graph-guided localization agent with code under Apache-2.0, and a benchmark of 560 issues.
  - Run LocAgent as an optional baseline.
  - Report our numbers on SWE-bench Verified or Loc-Bench as an external check.
- **E6: just-in-time defect prediction (Kamei et al.).** Its change features (spread across files and subsystems, size, purpose, file history, developer experience) feed the likelihood factors.
  - Don't use the ApacheJIT data: its repo has no licence.
- **E6 and E10: DORA.** Its change-fail rate is the outcome measure for calibrating risk after release (roadmap).
- **E2: tau2-bench** (MIT). Its user-simulation design and pass^k are the model for our stability reporting.
