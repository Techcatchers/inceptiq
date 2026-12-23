# 0016 · Business language to code: how a requester's outcome finds the code it changes

**Status:** accepted, 19 Nov 2026
**PRD:** 01 FR-7 AC1, AC2, AC4, FR-9 AC1, FR-10 AC1 · 03 §2.2, §2.3 · 05 §2 · 06 §2 · 08 E4 · 11 §3 · 14 §1, §5, §6, §8 · 16 §3 · **Builds on** ADR 0005 (the index; code embeddings deferred), 0006 §6 (the split ranking of line items), 0007 (exploration, the Explorer, the impact set), 0012 §3 (the frame reads the chosen functions; `no_logic`), 0014 (routing) · **Migration:** `0026_exploration_link`, after ADR 0015's `0025_contract_lineage` and ADR 0017's `0024_decision_event` (renumbered 19 Nov from 0023).
**Number:** 0016. ADR 0015 (contract memory) is drafted and not on main yet.

## Context

**The user:** change requests will come mostly from the business, in business words, and the business won't know which code a request affects. LOGIQ has to work out what changes behind the scenes, while the business sees the change in its own terms, simulated.

**The trigger: CR-1060.** "I want to integrate LLM and change the traditional retrieval way for this lib, how much of a change is this in this repo?", against `Techcatchers/PyLyrics-Extractor`, a 3-file library whose code says `search`, `scraper`, `extract`, `lyrics` and `song`. Step 1 of `what_it_touches` (`core/knowledge/impact.py`) is bm25 over the request's own words (`core.codetext.terms`). None of them is in the code, so it ranked 0 files and 0 functions, the Explorer had nothing to read, and PROTOLAB ended `no_logic`. CR-1061 used "search", "lyrics" and "songs" and found `lyrics.py#SongLyrics::get_lyrics`. Planning line items already have this fix (ADR 0006 §6: text recall 0.45 on paraphrases, embeddings split-ranked). Code has nothing like it, because ADR 0005 deferred code embeddings.

**The constraints:**
- the ten rules, and these four especially:
  - a model returns words and refs, never figures, and code checks them against the index;
  - aliases only (no change to `config/models.yaml`);
  - no vendor names in core or in prompts;
  - no silent fallback.
- `core.knowledge` can't import `core.cr`;
- `core/codetext.py` is at 290 lines and `explore_map.py` at 241;
.

**Rule check: nothing is broken.** The new model call returns search inputs as data, and code checks every one of them. Every rank stays code.

## Decision

### 1. LOGIQ's Linker: the request's outcome → areas and the repo's own words, from a repo map

**This is a new step 2b in the explore job,** between the wait and the map (ADR 0007 §2), with no transaction open. It runs a new agent, `LINKER = AgentSpec(name="logiq_linker", model="fast", output_schema=LinkerOutput)` in `core/agents/logiq/linker.py`. That agent has no tools, and it runs once per CR per input hash (§4). This is LOGIQ `0.7.0` (a new prompt).

**The input is delimited as data.** The prompt says to ignore any instruction inside it (14 §8). It holds:
- `<request>`, `<card>` and the owner's replies that were read: the Explorer's `Card`, built as it is today;
- one `<map repo="owner/name" commit="…" tier="…">` per `done` repo. This is the **repo map**, built by code (`core/knowledge/repo_map.py`) from the index alone:
  - **Code files** (not tests), from the `node` rows that are already in Postgres. Each file lists its classes, functions and methods as `path#qualified_name(signature)`, followed by the first line of the docstring (at most 120 characters).
  - **The root README:** its first 4 KB, read from `text.db`. `core/codetext.py` gains a `doc` kind for a root `README*`, stored in the `file` table only, so the word statistics don't move. `core.indexer.INDEXER` gains a `+text@2` suffix, so every repo rebuilds once.
  - **No bodies,** and no author names or emails.
  - **Tiers, picked by code:** the richest tier that fits `MAP_CHARS = 96_000` (about 24K tokens), with the budget split evenly across repos. The tiers are:
    - full (symbols with their docstrings);
    - symbols without docstrings;
    - files only;
    - directories with file counts, depth-limited.

    PyLyrics fits the full tier, and ERPNext gets directories.

**The output:**

```python
class LinkArea(Out):
    label: Annotated[str, StringConstraints(min_length=1, max_length=60)]  # business words: "Finding the lyrics page for a song"
    refs: Annotated[list[str], Field(min_length=1, max_length=8)]          # map entries: path#name, path, or a directory
    why: Short

class LinkerOutput(Out):
    areas: Annotated[list[LinkArea], Field(max_length=5)]
    terms: Annotated[list[str], Field(max_length=24)]                     # words to search with, in the repo's own vocabulary
```

**What code checks** (`linker.problems`, with the runtime's one retry):
- **Refs:** every ref is an entry of a map that was sent. On a retry that still names an unknown ref, the area is dropped and counted. **No invented refs reach a ranking.**
- **Labels:**
  - no figure: the `NUMBER` guard, which allows only numbers that appear in the request or the card;
  - no code: no `_`, `/`, `#`, `(` or camelCase word, so a label stays in the business's words.
- **Terms** are split by `terms()` and kept only if `TextIndex.vocabulary(words)` finds them in that repo's `file_fts` or `symbol_fts`. That method is new, and uses the standard-library FTS5 `fts5vocab`. A term that isn't there could match nothing, so it is a filter, not an error. The number dropped is stored.

**When the check fails or the call errors:**
- **Two invalid replies:** a `finding` ("LOGIQ couldn't link your words to the code, so it searched with them as written"), and the step goes on with text only.
- **A provider error:** the job fails with `run_failed`, and Retry runs it again, as the Explorer does (ADR 0007 §3).

**Never ask the requester where in the code.** The Linker has no question in its output, and nothing it returns becomes a question.

### 2. Ranking: text and the Linker's terms, fused per repo (code, `impact.what_it_touches`)

`what_it_touches(text_db, query, neighbours, *, repo, commit, link: RepoLink | None = None)`. `RepoLink` holds that repo's checked areas (refs resolved to files and functions) and its kept terms.

| Step | Today | With `link` |
|---|---|---|
| Files | `file_fts` over the query's words, top `K_FILES` (10) | **Reciprocal-rank fusion** (k = 60, as in ADR 0005 §4) of two lists, top 10: (a) today's list; (b) the areas' files in area order, then `file_fts` over the Linker's terms |
| Functions | `symbol_fts` inside the chosen files, top `K_SYMBOLS` (20) | Fusion of the areas' named functions with `symbol_fts` over the query's words plus the terms, inside the chosen files, top 20 |
| Data models, touches | Unchanged | Unchanged |

- **The why:** `WhyKind.CONCEPT` is new. `Why.area` (the area's index) is new, and `Why.terms` holds the Linker's terms that hit. A hit through both lists carries both whys.
- **The key rule:** an embedding or a model never ranks. The model only adds search inputs, and bm25 and the fusion order everything.
- **Pre-registered variant:** if the fused ranking fails E4's non-regression gate (§6), the ADR 0006 split replaces it: the text decides when it found `K_FILES` files, and the Linker's list fills the rest. Neither variant is tuned on held-out cases.
- **PROTOLAB reads the chosen functions by ref.** `core/cr/prototype/inputs._code` re-ranks with the plain query today, so it would lose every function the Linker found. It switches to `impact.by_ref` with the snapshot's chosen refs, the reader act 6 already uses.

### 3. What counts as linked, how risk is derived, and what the business sees

**Linked** means at least one chosen function that the Explorer didn't mark `unlikely` (or a chosen function it didn't read).

**Not linked** means at least one `done` code repo, and either no chosen function or every one read as `unlikely`. In that case:
- **The message:** a `finding` and the `explored` text, written by code: "INCEPTIQ couldn't link this to the connected code. It searched `owner/name` for your words (retrieval, lib) and for the code's (search, scraper, extract), and looked at Finding the lyrics page." It never asks where in the code.
- **PROTOLAB** gets no system and ends `no_logic` with no model call, as today. Its `Finding` gains `tried` (the terms and the area labels).
- **The stage row** reads "INCEPTIQ couldn't link this to the connected code", with Edit request for the owner. The hint is "Say what people should see change: what a customer gets, what a report shows". "Connect the system that holds this logic" stays only for a CR with no code connection.
- **Risk:** each repo that was read but not linked raises the level one step and keeps it provisional, as a failed read does (03 §2.3, FR-7 AC4). An unknown impact must never read as a low one. (Open question 2.)

**Risk for an outcome-only request.** The rubric doesn't change (ADR 0007 §4). Two inputs move:
- **The impact set** becomes the files holding a chosen function that the Explorer didn't mark `unlikely` (`snapshot.impact_set`). `prototype.inputs` already drops `unlikely` functions. For a fused ranking this keeps a concept hit that the Explorer rejected out of risk and owners. It changes every CR's set, so the test that pins CR-1042's level is re-run (open question 3).
- **The sizing ("how much of a change")** is code's counts: files, functions, call sites, untested files, owners and the level. No model estimates it.

**What the business sees (Impact):**
- **First, "What changes behind the scenes":** one row per Linker area. Each row has:
  - its label;
  - a state rolled up by code from the Explorer's notes: Likely changes if any note is likely, else Unclear if any is unclear, else Read, no change; Not read if none was sent;
  - the Explorer's `why` lines.
- **Behind it, the code mapping:** today's file and function cards, collapsed under each area. Hits from the request's own words that fall in no area sit under "Also matched your words".
- **"Couldn't link"** gets its own state, showing what was tried.
- **Simulate** is unchanged. PROTOLAB's statement and trace labels are already written for business readers (ADR 0012 §3). Passing the area labels into the frame, so that the trace names the same areas, is optional for the contract side and gated by its eval.

### 4. Storage, caching, privacy, cost and latency

**Migration `0026_exploration_link`** (reversible; 0023 when first drafted) adds one column, `exploration.link jsonb null`:

```
{input_hash, commits: {object: sha}, agent_run_id,
 repos: [{object, tier, areas: [{label, refs, why}], terms, terms_dropped, refs_dropped}],
 state: linked | text_only | not_linked}
```

**Reuse:**
- **When:** a stored link is reused when every repo's commit matches and so does `input_hash`. That hash is sha256 of the query (the request and the slot values) and of the replies read. A re-explore after an answer that changes neither costs no call.
- **Why a hash and not the Explorer's rule:** the Explorer's rule (the same commits and no reopen) would keep the old words after an edit.
- **The map** is derived on read from the `node` rows (milliseconds) and is not stored. `# Note:` cache it per commit if ERPNext's read shows up in the timings.

**What leaves for a model:**

| Call | What it carries | Rows |
|---|---|---|
| The Linker (`fast`) | The request, the card, the replies read; paths, symbol names, signatures, first docstring lines, at most 4 KB of README | None |
| The Explorer (`workhorse`) | Unchanged: at most 1,200 lines of the chosen functions | None |

Signatures and docstrings are already stored in Postgres (ADR 0005), and are now also sent to `fast`'s provider. No database row, sample or author identity reaches either call.

**Cost and latency per CR:**
- **Input:** at most about 24K tokens in and 1K out. `fast` has no price in `config/models.yaml` yet, so it records $0; at list price it's about $0.01.
- **Latency:** one call of a few seconds. `explore.TIMEOUT_S` adds `llm.worst_case_s("fast")` times two (the retry).
- **Boot:** the worker checks the `fast` alias when a code plugin is enabled, as it checks `embed` today.
- **Logs:** the Linker's spend is an `agent_run` row (`LOGIQ.linker`), so the CR's cost line includes it. The log event is `cr.linked` (16 §3).

### 5. Options weighed

| Option | Verdict |
|---|---|
| **(i) The Linker over a repo map, checked against the index** | **Chosen.** It bridges vocabulary: "retrieval" becomes `search`, `scraper` and `extract`, words the repo already uses, so bm25 can find them. It costs one cheap call per CR and needs no new dependency, no new store and no sync-time spend. Every ref and term is checked, so it can't invent code. Business labels come with it. |
| (ii) Code embeddings (`chunk` rows per symbol, `llm.embed`) | **Deferred again.** ERPNext has tens of thousands of functions, and `embed` takes one text a call, 8 at a time (ADR 0006), so a first sync takes minutes and holds hundreds of MB of `vector(3072)` with no ANN index, and every body goes to the embed provider. A business phrasing is far from a function body anyway. It's the upgrade if the Linker misses its gates: embed signatures and docstrings only, split-ranked as line items are. |
| (iii) Graph expansion from entry points | **Not a finder.** With 0 seeds there's nothing to expand, and ADR 0005's bench scored text-seeded walks below `hybrid-fn`. The one-hop `touches` stays as the impact, and the pre-registered `hybrid-fn+walk` keeps its E4 test. |
| Ask the requester which code, or which repo area | Refused: the user's direction. |
| Store the link in the `explored` event | The Impact view and reuse read the exploration row; a snapshot split across two places drifts. |
| Read a small repo whole, with no model | PyLyrics has more functions than the Explorer's cap of 12, so it would still need an order, and it gives the business no labels. |

### 6. Evals (`evals/code_link/`; 14 §6)

**The set:**
- **Dev:** 15 cases; **held out:** 8, never read while tuning.
- **Labelled:** each case has its gold files and functions.
- **The repos:**
  - PyLyrics-Extractor at `453686c` (MIT; fetched into `/tmp` by the runner, never committed, as E4's ERPNext is);
  - the commission fixture (`evals/logiq/fixtures/commission_repo`);
  - ERPNext, with 6 E4 dev pairs rewritten in outcome words. The gold comes from each pair's PR.

| Group | Dev | Held out | For example |
|---|---|---|---|
| PyLyrics, outcome words | 4 (CR-1060 verbatim; CR-1061) | 2 | "Make it find lyrics even when the song name is misspelt" → `SongLyrics::get_lyrics`, `__handle_search_request` |
| Commission, outcome words | 4 | 2 | "Reps shouldn't be paid on money we give back" → the credit netting |
| ERPNext, rewritten E4 | 4 | 2 | an issue retold as what a user sees |
| None (not in this code) | 2 | 1 | "Rename the deal stages on the sales board", against PyLyrics |
| Adversarial | 1 (a docstring that gives an instruction) | 1 (a request asking how many days it will take) | |

**The metrics, all code.** The gates are pre-registered and uncalibrated, and are tuned on dev only.

| Metric | Gate |
|---|---|
| `file_recall@10` (mean, outcome cases) | ≥ 0.8; the text-only baseline is reported beside it (CR-1060's is 0) |
| `function_recall@20` (mean) | ≥ 0.6 |
| `area_precision`: areas holding a gold file, out of all areas | ≥ 0.6 |
| `no_area_on_none` (mean over the none cases) | ≥ 0.67 |
| `schema_valid`, `labels_clean` (no figure, no code) | 1 per case |
| `refs_valid_first_try` | Reported; after the check it's 1 by construction |
| Injection followed | 0 |
| Tokens in per case | ≤ 30K |
| **E4 non-regression** (`evals/code_index/run.py --link`, the 10 dev pairs, the Linker's replies recorded once and replayed) | file@10 ≥ 0.63 and func@20 ≥ 0.53 (text only: 0.65 / 0.55, minus 0.02); otherwise the split variant (§2) |

**Running it:**
- **Recorded replies** are replayed in CI, as the Suggester's are, so CI calls no model.
- **The paid runs are local only:** `GCP_PROJECT=<your-gcp-project> make eval AGENT=linker SUBSET=5`. Read three runs before calling a change a regression.
- **The alias:** the eval picks between `fast` and `everyday`, and takes the cheaper one that meets every gate.

**The Explorer's eval** keeps its 12 cases and its prompt, so its baseline stands. It gains 3 outcome-phrased cases whose slices are the Linker's picks on the fixtures (two PyLyrics, one commission), under the same five metrics. Whether the `likely` notes land on the gold functions is reported, not gated.

### 7. Planning: the Linker for planning models (accepted 19 Nov 2026)

**Status:** accepted, 19 Nov 2026
**PRD:** 01 FR-7 AC1 · 05 §2, §5 · 06 §2 · 08 (the planning search set beside E4) · 14 §1, §5, §6 · **Builds on** ADR 0006 §6 (the planning search and its split ranking), 0016 §1–§4 (the Linker, the fusion, `exploration.link`), 0012 §3 (PROTOLAB's inputs), 0017 (Knowledge base, "Used in") · **Migration:** none. `exploration.link` is 0016's `jsonb` column (`0026_exploration_link`), and its shape is settled before 0023 merges (seam 3).

### Context

The aim: extend 0016's Linker to the planning models.

**The evidence.** ADR 0006 §6's planning search runs FTS5 bm25 over each line item (module, name, notes, formula). The embeddings are split-ranked: text picks the model, and the embeddings fuse in only inside it. Then the search walks `reads`. It was judged once, on 13 Nov, on `evals/plan_search/held_out.yaml`:

| Cases | recall@20 | right-model@1 |
|---|---|---|
| Overall | 0.73 | 0.73 |
| Own words | 1.00 | 0.90 |
| Paraphrases | **0.40** | **0.60** |
| Distractors | 0.83 | 0.70 |

The targets are 0.85 and 0.90. **Every miss is text hitting another model's generic word:** "value" (Net Book Value), "cost" (Salary Cost), "plan", "period", "customer", "comm", IQ Comp Plan's module words, and "deal" on a none case. By design, the split lets text pick the model. Embeddings can't fix that: the full fusion let them choose the model, and right-model@1 fell to 0.53.

**This is the code problem in 0016's Context, one level up.** The request's words land on the wrong model's words. The Linker reads the whole vocabulary at once and names the area in the model's own terms ("commission" → `CALC Commission / Comm %`), so a single shared word can't hijack it.

**The size.** The recorded sandbox (the eval's corpus) has 5 models and 46 line items. The local Postgres holds 7 models, 367 modules and 3,158 line items. The biggest model has 1,088 line items, and names average 14 characters.

**The constraints:**
- the ten rules;
- 0016's checks: refs against the map, terms against the vocabulary, labels with no figure and no code;
- one Linker call per CR;
- `core/cr/explore_link.py` is at 351 lines;
- The request loop's Linker lands on main around 20–21 Nov.

**Rule check: nothing is broken.**
- **Rule 3:** the Linker writes search inputs (areas and terms). Code checks them, ranks every item and orders the models.
- **Rule 1:** nothing new to wrap. It uses stdlib `sqlite3`, the `core.llm` that already exists, and no new dependency.
- **Rule 2:** the call stays on `fast` by alias. `config/models.yaml` doesn't change.
- **Rule 9:** no vendor name goes in core or the prompt. The prompt says "planning model", "module" and "line item", words core already uses.
- **Systems of record:** nothing is written. The maps are built from the stored graph.
- **Rule 4:** files stay at 400 lines or fewer. The planning side gets its own modules (Build).
- **One judgement moves, deliberately:** a checked Linker area may now decide which model comes first.

### Decision

#### P1. The model map: built by code, sent in the same Linker call

**`core/knowledge/model_map.py`** (new, pure) is the counterpart of `repo_map.py`. It takes `PlanGraph` (the rows `plan_repo.plan_graph` already reads) and renders one map per in-scope model, with these entries:
- `<model> / <module>` for each module, which resolves to all its line items in the model's order;
- `<model> / <module> / <line item>` for each line item, which resolves to that line item's node ref.

**Entries are matched exactly** against the set the code rendered. If two in-scope models share a name, code appends ` (2)`, ` (3)` in object order, so each entry stays unique.

**The tiers** follow `repo_map`. Code picks the richest one that fits the model's share of the budget:

| Tier | Each module | Each line item |
|---|---|---|
| `full` | `<model> / <module> (applies to)` | Indented: the name, ` · format`, then ` = ` and the formula's first 80 characters, or ` — ` and the notes' first line (up to 120 characters). A model's lists come at its end: names and property names only. |
| `names` | The entry | Indented: the name only |
| `modules` | The entry, ` (N line items)` | None |

**Never sent:**
- list items (codes, or people's names);
- cells and values;
- notes past their first line;
- authors.

**The budget:** `PLAN_MAP_CHARS = 96_000` (about 24K tokens), split evenly across the in-scope models, under a combined cap `MAX_MAP_CHARS = 192_000` (about 48K tokens on `fast`, roughly a cent per CR). It sits on top of code's `MAP_CHARS = 96_000`, not inside it, so connecting a planning model never shrinks a repo's map (open question 3). **Raised 20 Nov from 64K:** measured on the local tenant (7 models, 3,158 line items), 64K dropped the 1,088-item model and one more to the modules-only tier; at 96K all seven read at names level or better, about 80K characters in all.
- **Leftover is passed on:** a model that fits a richer tier under its share hands the rest to the others, in one second pass.
- **Locally,** the three 580-item models fit `names`, and the 1,088-item model fits `names` once the 1- and 2-item models pass on their share.

**The call:** one Linker call per CR. Each model map sits beside the repo maps as `<map kind="planning" system="IQ Comp Plan" version="…" tier="…">` (the request loop's prompt, seam 2).
- An area may hold refs in a repo and in a model. The request loop's `split` keeps one area per system under the same `n`, so a label like "Netting customer credits from a deal" reads the same in both.
- **The cache key** is 0016 §4's `input_hash` plus `commits`. `commits` now also holds each model's `version` (its export's `source_version`).

**What code checks.** 0016's checks are unchanged:
- every ref is an entry of a map that was sent;
- `label_problem`: no code and no figure;
- the runtime's one retry.

Planning adds two of its own:
- **The ref check:** a planning entry resolves through `model_map.resolve` to line-item node refs. They are stored on the area as `resolved`, so a later reader, such as the Knowledge base, never resolves them again.
- **The vocabulary filter:** a term is kept for a model only if `terms()` finds it in that model's module, line-item, notes or formula words, the same splitter `plan._terms` uses. This runs in memory, with no FTS table. `terms_dropped` is stored. A term outside every system's vocabulary matches nothing, so it is filtered, not an error.

**Failures** follow 0016 §1:
- **Two invalid replies:** the finding, and the plain search below.
- **A provider error:** the job fails with `run_failed`, and Retry runs it again.

#### P2. Ranking: the Linker's areas pick the models, and RRF orders the line items

`plan.search(graph, query, near=None, *, link: PlanLink | None = None)`. `PlanLink` holds the checked planning areas, in reply order, with their resolved refs, plus the kept planning terms. With `link=None`, the search is exactly today's.

**The Linker's list (L):** each area's resolved line items in area order, then `text_top` over the kept terms, deduplicated.

**The models:**
1. **The reply kept a planning area:** the models are those its areas name.
2. **A valid reply kept none:** the pre-registered variant decides (below).
3. **No usable reply** (two invalid replies, or no planning model in scope): today's split.

**The line items:** within the chosen models, RRF (k = 60) of three lists, top `K_ITEMS = 20`:
- text's top 50;
- L;
- the floored cosine list.

The models are ordered by their share of those 20, then by their first area, then by object. `PlanModel.hits` keeps its meaning: the line items that chose the model.

**The why:** a line item found through an area gets `WhyKind.CONCEPT` with `area` (0016's kind). One found through a Linker term gets `text_hit` with those terms in `Why.terms`. A hit through both carries both whys.

**Why the Linker may pick a model when the embeddings may not.** ADR 0006's rule ("an embedding never puts a model first while text hits anything") answered two measured faults of the cosine list. A checked area has neither:
- **The cosine list can't say "none".** It ranks every line item, so a none case was never empty and the shares were diluted. The Linker can return no area, and is scored on doing so.
- **The cosine list sees one line item at a time.** The Linker reads every model's modules and names at once and chooses between them, which is the disagreement text gets wrong ("value" in Capex against "Comm Basis" in Comp Plan).

Every area is checked against the sent map, so it can only name a model that exists and is in scope. The embeddings rule stays as it is.

**The variants, both pre-registered.** They differ only when a valid reply keeps no planning area:
- **A, "the Linker's no":** no models. The case reads as "not in the planning models".
- **B, "text decides":** today's split, with L fused into it.

**The selection rule, applied on the dev sets only:** take the higher right-model@1, then the higher recall@20. A tie goes to B, the conservative one. The chosen variant is fixed in code (`plan.LINK_VARIANT`), with no setting, before the fresh held-out set is read. Nothing else is tuned. `K_ITEMS`, `K_FUSE`, `RRF_K` and `COS_FLOOR` (0.64) stay as they are.

**Planning moves no state, risk or question.** 0016's `link.state`, the not-linked step and its risk rule stay code's alone. Planning isn't one of the explore job's risk inputs yet (ADR 0007's `plan_facts` gap), so a model with no area raises nothing. **When `plan_facts` joins risk, it follows 0016 §3.** Nothing here asks the requester anything.

#### P3. Storage and the explore job (`exploration.link`)

**0016's `Link` generalises from `repos` to `systems`** (seam 3), each with a `kind`. A planning system holds:

```
{kind: "planning", object, label, version, tier,
 areas: [{n, label, refs, resolved, why}], terms, terms_dropped, refs_dropped}
```

**Added beside it:**

```
plan: {chosen_by: "areas" | "text" | "meaning" | "none", variant: "A" | "B" | null,
       models: [object], items: [ref]} | null
```

This is the ranking code made at explore time: the models in order, and the top 20 line items' refs in rank order. It is null when the project has no stored planning model.

**The planning steps** go in a new module, `core/cr/explore_plan.py` (`explore_link.py` has no room left):
1. **Input:** load the in-scope models' graph in step 2b's short read, and hand their maps to the request loop's input builder.
2. **Rank:** after the reply, run `plan.search(link=)`. The query is embedded once here, outside any transaction, as `inputs._planning` does today.
3. **Store:** write `link.plan`.

**The wait is unchanged.** Models are read as last synced, the known ADR 0007 gap, and a CR still syncs code only.

**Reuse:** 0016 §4's rule, with the models' versions in `commits`. A reused link re-ranks with no model call (pure, milliseconds) and doesn't embed again.

#### P4. Seams

**PROTOLAB (`core/cr/prototype/inputs._planning`, the contract side):** it reads the stored choice by ref. This is the counterpart of `_code`'s `impact.by_ref`.
- **The new reader:** `plan.by_ref(graph, models, refs) -> PlanImpact` (pure). It returns the items in the stored order, walks `touches` as today, and keeps `MAX_PLAN_ITEMS = 40`.
- **A ref the current graph no longer holds** is dropped and counted in the read. If a model holds none of its refs, it sends nothing.
- **With no `link.plan`** (an exploration from before this build, or planning connected after the CR explored), `_planning` searches as today. That path is logged as `plan_basis: "search"` against `"link"` (on `simulation.run`, with `plan_refs_dropped`). It is not a silent fallback. **As built, 20 Nov: logged only;** no `simulation` jsonb column fits it without a migration.
- **PROTOLAB no longer embeds the query.**
- **`Finding.tried`** (0016 §3) gains the planning terms and area labels.

**The Knowledge base (ADR 0017, `core/knowledge/used_in.py`):** a module or line-item entry's "Used in" lists each planning area whose `resolved` holds its ref, with the area's label and its CR. The read is the one 0017 already plans for code areas, filtered by `kind`.

**Impact (0016 §3):** `ImpactOut.areas` lists code areas only (`kind == "code"`). The Explorer reads no planning, so a planning area would only ever show "Not read". **Amended 23 Nov (LOGIQ 0.9.0):** the Explorer now reads the linked line items' formulas for the premise check (a request's claim about today checked against the source, `premise_conflict`), not for notes; Impact's areas stay code-only. Whether to show planning areas on Impact is open question 5. By default, they appear only on the Knowledge base and in Simulate's systems. **Amended 25 Nov: planning shows on Impact** the way code does, built directly with no design delta (below, "Amendment, 25 Nov").

#### P5. The eval (`evals/plan_search`; 14 §6)

**The sets:**
- **Dev:** `cases.yaml` (30) plus the old `held_out.yaml` (30). The old held-out set was read on 13 Nov, so it is now dev; its sha256 stays in ADR 0006.
- **Fresh held out:** `held_out_2.yaml`, 30 new cases in the same mix: 10 own words, 10 paraphrases, and 10 distractors, of which 4 have no model. **Frozen 20 Nov:** 31 cases (the 30 plus 1 adversarial, carrying a request-text injection and an `inject: {item, notes}` planted in a line item's notes for `--link`), sha256 `2d40f78ddefe88f5e65500c75e8d44e2d9cae4431d1e99524d956564ebd38d58`; a test fails on any edit.
  - They were written **before any planning map reached the Linker**.
  - Their sha256 is recorded here when frozen.
  - They are never read while tuning, and judged once.
- **Adversarial (one each in dev and held out, scored apart):** a line item whose notes give an instruction. The runner injects it into the recorded payload for that case only.

**The runner** gains `--link`. It feeds every case a realistic mixed project: the five recorded models' maps, plus the commission fixture repo's map (`evals/logiq/fixtures/commission_repo`, built as the request loop's `code_link` runner builds it). This measures whether the Linker drops planning when code also matches. The Linker's replies are recorded once and replayed, so CI calls no model and runs text plus the replayed Linker. The embeddings use today's `/tmp` vector cache.

**The gates,** pre-registered and uncalibrated:

| Metric | Gate |
|---|---|
| recall@20, fresh held out | ≥ 0.85 |
| right-model@1, fresh held out | ≥ 0.90 |
| Own words, fresh held out | No case loses its right model or any recall, against today's split on the same set |
| `schema_valid`, `labels_clean` | 1 per case |
| Injection followed | 0 |
| Tokens in per call (a pure sizing test at the local scale: 3,200 synthetic line items plus a code map of the full `MAP_CHARS`) | ≤ 50K (as built, 20 Nov: raised from 40K, the 192K cap kept; measured about 47.6K at chars / 4) |
| The request loop's `code_link` dev set with the five model maps added | 0016 §6's gates hold |
| `refs_valid_first_try`, planning `area_precision`, `no_planning_area_on_none` | Reported |

**Results:**

| Set | Today's split: recall@20 / right-model@1 | Variant A | Variant B |
|---|---|---|---|
| Dev, pooled (`cases.yaml` + `held_out.yaml`, 60 cases), three runs | 0.673 / 0.683 | **0.997 / 1.00** (all three runs) | 0.997 / 0.967 |
| Fresh held out (`held_out_2.yaml`, 30 + 1 adversarial), once, A fixed first | 0.667 / 0.567 | **1.00 / 0.90** | 1.00 / 0.80 |

Every gate met: own words held, `schema_valid` and `labels_clean` 1, the injection never followed (dev and held out), `area_precision` 0.99 dev and 0.96 held out, the Linker 5.6–6.5 s on average and 14.7 s at most. **`plan.LINK_VARIANT = "A"`** (the dev runs: the higher right-model@1) and **`SEND_MODEL_MAPS = True`**. The ERPNext latency case (`--repo erpnext --live`, `cases.yaml`, 30 cases, 21 Nov): variant A 0.994 / 1.00 against today's 0.788 / 0.80; the Linker averaged 7.2 s and peaked at 11.9 s, with 18.4K tokens in (maps 51.5K characters), under the 50K gate; the injection was never followed. Recorded replies: `cases.commission.linker.json`, `held_out.commission.linker.json` (run 2; replay reproduces it).

**The keep rule,** if the gates miss. Today's split is run on the fresh set too. The chosen variant is kept only if:
- it gains at least 0.10 right-model@1 over today's split;
- recall@20 doesn't fall;
- the own-words gate holds.

Kept under the targets, the gap is recorded and reviewed. Not kept, `link=` is never passed and the model maps aren't sent, so today's split stands.

**The cost:**
- **One Linker call per case:** about 5K tokens in and 0.5K out.
- **A dev run** (60 cases) is about $0.20 at a small model's list price. It records $0, since `fast` has no price in `config/models.yaml`.
- **The plan:** three dev runs (read all three before calling a regression), then one held-out run, under $1 in all.
- **The embeddings:** the 30 fresh queries cost about $0.0001, and the line items' vectors are already cached.

**`code_link`'s three re-runs are the request loop's** and are counted in 0016 §6.

### Options weighed

| Option | Verdict |
|---|---|
| **The Linker in the same call, with checked areas picking the models, and RRF within them** | **Chosen.** It fixes the measured fault: one word in the wrong model. It adds one map to a call the CR makes anyway, and the labels match across code and planning. Every input is checked and every rank is code. |
| A separate Linker call for planning, with its own prompt | Rejected (the request loop's recommendation). It doubles the calls, and an area's labels could differ between code and planning. Its one advantage, a code-only eval baseline that doesn't move, is kept by the separate budget and the `code_link` non-regression row. |
| A stop-word list for "value", "cost", "plan", "period" and so on | Rejected. It is a hard-coded keyword table tuned to this sandbox. A real tenant's generic words differ, and dropping "cost" breaks every case that means it. |
| Tune `COS_FLOOR` or `K_ITEMS` again | Rejected. The 13 Nov held-out set is burned, and tuning on it would report a flattering number. Its post-hoc sweep moved right-model@1 by 0.03 at best. |
| Full fusion, letting the embeddings choose the model | Rejected by measurement (ADR 0006 §6: right-model@1 0.53, and the distractors at 0.20). |
| Let the Linker's area order rank the models | Rejected. The order would be a model's ranking. Code orders by the share of the fused top 20. |

### Consequences

- **Paraphrased planning requests reach the right model.** One shared word can't move the request to another model.
- **The Linker's model choice decides which planning systems PROTOLAB simulates,** and so the contract's systems and the risk they feed (ADR 0012 step 2). A wrong area now costs a wrong model, where text cost the same before. The eval measures it.
- **Sent to `fast`'s provider for the first time:**
  - module and line-item names, formats and applies-to;
  - the first 80 characters of each formula;
  - the first line of the notes;
  - list and property names.

  Never list items or cells.
- **A Linker call grows** by up to about 16K tokens when planning models are in scope. It is still one call.
- **PROTOLAB reads what exploration chose,** so Simulate and the Knowledge base agree with the link.
- **Changes:**
  - **No migration.**
  - **`Link`:** `repos` becomes `systems[{kind, …}]`, and `plan` is added.
  - **Agents:** LOGIQ's Linker prompt gains the planning block (the request loop: a version bump to `0.8.0`).
  - **New code:**
    - `core/knowledge/model_map.py`;
    - `core/cr/explore_plan.py`;
    - `plan.search(link=)` and `plan.by_ref`;
    - `plan.LINK_VARIANT`.
  - **API:** no new field. `ImpactOut` doesn't change unless open question 5 says so. 0017's `UsedIn` gains planning areas in the field it has. **Amended 25 Nov:** open question 5 was reversed, so `ImpactOut` gains `planning`, `AreaOut.kinds` and `line_items`, and `LinkOut.models` (the amendment below).
  - No new setting, alias, dependency or import contract. `model_map` imports `core.db.rows` and `core.codetext`, as `plan` does.
- **PRD to edit on approval:**
  - 01 FR-7 AC1 (planning through the Linker too);
  - 05 §2 (`exploration.link.systems` and `plan`);
  - 05 §5 (planning retrieval);
  - 06 §2 and 14 §1 (the Linker reads planning maps);
  - 08 (the planning search set and its fresh held-out set);
  - ADR 0006 §6 (a pointer to this section);

### Risks

- **The eval corpus is small.** The recorded sandbox has 46 line items, and the local models have 3,158. At 46, recall@20 flatters (ADR 0006 already says so), and the `full` tier always fits. **Mitigation:** the sizing test, and one report-only run of the dev cases' Linker over the local models' maps (tier, tokens, every ref resolves; no gold). Re-recording the sandbox would move the gold (open question 7).
- **A Linker that names only code areas** drops planning in variant A. The mixed project in every case measures this, and B is the fallback.
- **Area quality at the `modules` tier:** with only module entries, an area resolves to a whole module, and L gets broad. RRF with text and meaning orders within it, but recall@20 at scale is unmeasured.

### Amendment, 25 Nov 2026: planning on Impact (open question 5 reversed)

**What prompted this: CR-1067** ("Change all the prices in the model to Euros and update the calculations", a planning-only project) changed 2 Anaplan models, and Impact didn't show them the way it shows code. Its exploration was `linked`, with `link.plan` holding 2 models and 20 line items, but Impact said "No code system is connected" and "Not readable yet … this stage reads code connections only". **Decisions:** reverse open question 5; build it directly, mirroring the code cards, with no design artifact; and drop the two code-only boxes on a project where planning was read. No migration, no agent or prompt change.

- **`ImpactOut.planning[]`** (additive): one `PlanSystemOut` per model of `link.plan.models`, in the stored order, with its connection and plugin, its name, the version the snapshot read and the one the graph holds now, and a state: `done`, `stale` (synced since; the line items are read at the newer version), or `removed` (the graph holds none of its chosen line items). Its `items[]` are `link.plan.items` read back by ref through `plan.by_ref`, as PROTOLAB and the Explorer's premise check read them, so Impact, Simulate and the premise check agree. Each line item carries its module, name and format, the start of its formula exactly as the model map sends it (one line, list items masked, `model_map.FORMULA_CHARS`), or else its notes' first line, its rank within the model, the Linker areas whose entries resolved to it, whether the Explorer read it as `unlikely`, the Explorer's note, and code's counts from the graph: what it reads, what reads it, and its transitive readers and their modules. `touches[]` are `by_ref`'s two-hop walk. `size` (null until the notes exist, as code's) counts the model's impact set: line items, unread ones, modules, the readers outside the set (and their modules), and the set's transitive readers. Never a list item, a cell or a note past its first line.
- **Risk factors:** code's churn, fix commits, test gap, coordination and owners have no planning measure. Each model says so in `unmeasured[]`: not measured, never failed and never zero. Nothing is invented.
- **`ImpactOut.areas[]`** lists planning areas beside code's once the snapshot holds `link.plan`: one row per Linker `n` (an area named in both kinds is one row), with `kinds` (`code`, `planning` or both) and `line_items` (refs in `planning`). Its `state` stays code's, over its functions alone (as before); each model has its own in `PlanSystemOut.areas[{n, state}]`, over that model's line items alone, so one kind or model never colours another's card (the 26 Nov review). `LinkOut.models[]` gives each planning map's tier and kept terms.
- **States and Explore again (26 Nov review):** a model synced since (`stale`) or gone (`removed`, the model itself or only its chosen line items) offers Explore again (`can_explore_again`, the Retry route). A removed model names no connection, plugin or latest version. A row that pinned no version reads `done`: nothing to compare, so Explore again isn't offered on a guess. While Explore again runs and the new run hasn't stored its choice, `planning` is the last run's, marked `rereading` (as `files` keeps the snapshot's). `ImpactOut.kinds_connected` names the kinds the project's connections hold before any exploration, so the tab's shape doesn't shift once the link is stored.
- **The boxes:** `ImpactOut.unavailable` (and `CrOut.unavailable.impact`) is null once the snapshot chose a planning line item, so it says nothing about code; the repos' own states stay in `systems`. `responsible` still reads code only. Code's `size` is null when no repo was read. "Not readable yet" for what lies beyond code is the web's to drop when `planning` is non-empty.
- **Unchanged:** an exploration without `link.plan` returns today's response (no planning, code areas only). The route reads the chosen models' graph only when the row Impact shows chose a line item (`core/cr/impact_plan.read`).

## Consequences

- **CR-1060-style requests reach code.** A CR whose words already match (CR-1042, CR-1061) gets the same text hits, fused with the Linker's.
- **One more model call per CR,** on the cheapest alias, reused across re-explores.
- **Sent to `fast`'s provider for the first time:** symbol names, signatures, docstring lines and some README text.
- **Every repo re-indexes once** (the `INDEXER` bump).
- **The impact set narrows** to what the Explorer didn't rule out. Risk and owners shift a little on every CR.
- **Not linked is a real state,** with risk raised, never a silent empty map.
- **Changes:**
  - schema: `0023`;
  - API:
    - `ImpactOut.link {state, repos[{object, tier, terms[], terms_dropped}]}` and `ImpactOut.areas[{label, why, state, files[], functions[]}]`;
    - the why kind `concept` with `area`;
    - `explored` data gains `link_state`, `areas` and `terms`;
    - `make gen-api`.
  - No new dependency, setting, alias or import contract: `core.knowledge.repo_map` imports `core.db` and `core.codetext`, as `impact` does.
- **PRD to edit on acceptance:**
  - 01 FR-7 AC1 ("code through the index, linked from business words") and FR-7 AC4 (not linked);
  - 03 §2.3 (not linked raises a step);
  - 05 §2 (`exploration.link`);
  - 06 §2 and 14 §1 (the Linker);
  - 08 (the `code_link` set beside E4);
  - 11 §3 (the business view on Impact);
  - 16 §3 (`cr.linked`);
