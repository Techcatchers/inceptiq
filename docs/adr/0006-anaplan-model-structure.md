# 0006 · Reading an Anaplan model's structure: the API first, formulas into the graph

**Status:** accepted, 13 Nov 2026
**PRD:** 01 FR-1 AC2–AC3, FR-7 AC1, FR-10, FR-15 · 04 §2.1, §3, §4 · 05 §2, §5, §6 · 07 §1–§2 · 13 §5 · 14 §2, §8 · **Builds on** ADR 0001 (SDK), 0003 §5 (the connection), 0004 (the queue, the risk rubric) and 0005 (`node`, `edge`, migration `0004`, the sync job); **changes** one sentence of 0003 §5 (the connecting user, §8 below).

## Context

- **Decision: Anaplan goes "API first, then UI automation".** LOGIQ needs each in-scope model's structure (modules, line items, formulas, lists, actions) to find where CR-1042's commission rules live. Today `iq_anaplan` only lists workspaces and models (ADR 0003 §5).
- **Tenant:** a sandbox workspace only, **which may hold models that aren't ours**. We create the OAuth client and build our own models there. Never a customer's tenant.
- **Constraints:** the ten rules; GET only; vendor names stay in `plugins/`; formula references are found by code, never by a model; deliberately simple, with production items parked in the prod notes.
- **Rule check:** no rule is broken. Two earlier statements change, and both are called out: ADR 0003 §5's "the authorizing user should be a non-admin" (§8: it must be a workspace administrator), and ADR 0005's "Postgres never holds bodies" does not cover formulas, which are stored (§3, Consequences).

## What the API gives (checked against Anaplan's help site, 13 Nov)

All paths are under `{api_url}/2/0`. "WA" = the page says "you must be a Workspace Administrator".

| # | Call | Returns | Role stated | Source |
|---|---|---|---|---|
| P1 | `GET /models/{m}?modelDetails=true` | `id`, `name`, `activeState`, `currentWorkspaceId`, plus `lastModified`, `lastSavedSerialNumber`, `memoryUsage`. **The list call `GET /models` shows no `lastModified`.** | Model access | [Retrieve a specific model](https://help.anaplan.com/8baa6c1e-265f-440b-af26-1963fb88474c), [Retrieve models](https://help.anaplan.com/9287c44b-7383-4ff2-b6fb-da34d77c6017) |
| P2 | `GET /models/{m}/modules` | `id`, `name`; `meta.paging` | WA | [Modules](https://help.anaplan.com/82183d8b-f928-4604-a20d-30dbb47aca59) |
| P3 | `GET /models/{m}/lineItems?includeAll=true` | Per line item: `moduleId`, `moduleName`, `id`, `name`, `formula`, `format`, `formatMetadata`, `appliesTo[]`, `referencedBy[]`, `parent`, `version`, `summary`, `timeScale`, `timeRange`, `formulaScope`, `isSummary`, `code`, `notes`, `dataTags[]`, `cellCount`, read and write access drivers | WA on the sibling pages; results limited to modules the user's role can read | [Model metadata](https://help.anaplan.com/961428f6-aa1e-4149-8961-6a8a65c14004), [module metadata](https://help.anaplan.com/c8c41f1d-dd4e-4ca6-ac92-1a3d6c46bfeb), [line items](https://help.anaplan.com/5bdf5544-ae86-414e-87f9-f74f3f45bba7) |
| P4 | `GET /workspaces/{w}/models/{m}/lists`, then `…/lists/{id}` | `id`, `name`; then `properties[] {name, format, notes, referencedBy}`, `parent {id, name}`, `itemCount`, `numberedList`, `hasSelectiveAccess`, `productionData` | WA (metadata) | [Lists](https://help.anaplan.com/35da6efd-37f9-493e-b766-0955fe5318de), [list metadata](https://help.anaplan.com/13c7d130-2db0-4c31-b2b1-0928a7b32cf4) |
| P5 | `GET /workspaces/{w}/models/{m}/actions`, `/imports`, `/exports`, `/processes` | `id`, `name`, and `actionType`, `importType` or `exportType`. **No target module or list, and no source model, on any of them.** | Not stated | [Actions](https://help.anaplan.com/1160a663-3de9-4879-b910-5941a4eeaa89), [imports](https://help.anaplan.com/6755674d-6d12-499e-a4c5-c8a6bb212922), [import metadata](https://help.anaplan.com/6a0e25b2-779c-4f41-9bc1-99c9609455e2), [exports](https://help.anaplan.com/537aaf0e-5664-44ec-be16-7f24e98b9a81), [processes](https://help.anaplan.com/2e2a7f5f-2116-4392-88a3-e4c7376d386b) |
| P6 | `GET /models/{m}/versions`; `GET /workspaces/{w}/models/{m}/modelCalendar` | Versions: `id`, `name`, `isCurrent`, `isActual`, `switchover`, `formula`. Calendar: `calendarType`, `fiscalYear {year, startDate, endDate}`, `currentPeriod` | WA | [Versions](https://help.anaplan.com/163d2e53-86a7-42ac-9193-3c7f52d9d5e3), [calendar](https://help.anaplan.com/0454318c-0d4f-4d35-8d0e-2969a03ec7b3) |
| P7 | Access | "Some API endpoints require Workspace Administrator authority." Otherwise the model role must grant the object. A refusal is `403`, or `404` "the resource does not exist, or the user does not have permission to see it". | — | [Authentication, access, and permissions](https://help.anaplan.com/62989779-a911-415b-a3b7-6a9241eeab39) |
| P8 | Limits | **600 requests a minute per tenant**, shared by all its workspaces. `429` "can include" `Retry-After`. Model states: `422` archived, `423` locked, `424` offline, `425` deployed. Retry only `429`, `502`, `503`, `504`. | — | [Model busy behavior and retry strategy](https://help.anaplan.com/27b77b79-7db1-4973-953a-fc585969fa43) |
| P9 | Formula syntax | `Pay table.Basic pay[LOOKUP: Grade, LOOKUP: Region]`: **unquoted names contain spaces**, and mappings are comma-separated. `Income Statement.Sales[SELECT: Versions.Actual]`; items as `List name.'list item'`. | — | [LOOKUP](https://help.anaplan.com/f8baa402-606d-4764-a349-d8003fa383be), [SELECT](https://help.anaplan.com/2ca3148d-466e-44bd-830e-7e5cf3ac8d08) |
| P10 | OAuth | Scope `openid profile email offline_access`, with no finer scopes: **a token can do what its user can.** Access tokens last 2,100 s (35 minutes). | — | ADR 0003 A2 and A4 (not re-read today, see "Unverified") |

**What this means**
- **Reading structure needs a workspace administrator.** A plain user gets `403` or `404` on P2–P4 and P6, or a line-item list cut down to the modules their role can read.
- **The API never says where an import lands or which model it reads from,** so import → line item and model → model edges (04 §4 step 3) can't come from it. They wait for UI automation (§9).
- **Anaplan already reports each line item's dependents** (`referencedBy`), so our tokenizer has an oracle (§4).

## Decision

### 1. The calls: ten fixed GETs per model, plus one per list

- **Only the models in the project's scope are ever read** (§8). Per model in scope, in order: P1 (the version, §5) → P2 → P3 once for the whole model → P4 list, then P4 metadata per list → P5's four listings → P6 both. About `10 + lists` requests; the sandbox takes about 15.
- **Paging:** `LiveSource._all()` as built (`limit` 1000, `offset`, `meta.paging.totalSize`, 20 pages), on every listing. It already stops correctly when a call ignores `limit`.
- **Rate limit and errors:** `inceptiq_sdk.http` as built (it honours `Retry-After`). Requests run one at a time. `422`–`425` and `403`/`404` fail that model's sync with a reason code and no retry (§5).
- **The 35-minute token:** nothing new. `HttpClient.request(tokens=)` asks core for a token per request, and core refreshes inside 300 s of expiry (ADR 0003 §3).
- **A path allow-list in `source.py`:** `LiveSource.get` refuses any path not matching the calls above, **or naming a model ID other than the one being exported**, before sending. Cell data (`/views/`, `/data`, `/readRequests`), list items (`/items`), files, tasks and every non-GET method are unreachable by construction. **Amended by ADR 0012 §3a:** one module view-data GET is allowed for simulation, codes only.
- **Not called:** per-line-item dimensions (`appliesTo` has them), process contents, views, list items, users.

### 2. SDK: no new record classes, typed attrs, one new method

- **`export_config(scope) -> Batch` stays the verb.** `Batch`, `Node` and `Edge` are already vendor-neutral and `Node.kind` is open. A new record family would need a new store path for the same rows.
- **New `inceptiq_sdk/planning.py`** (vendor-neutral): the kinds `model`, `module`, `line_item`, `list`, `action`, and frozen attrs models that the plugin builds and core validates on read:
  - `LineItemAttrs {module, formula: str | None, format, summary, applies_to: list[str], time_scale, versions, is_summary, code, notes}`;
  - `ListAttrs {properties: list[{name, format}], parent: str | None, item_count: int, numbered: bool, production_data: bool}`;
  - `ActionAttrs {action_type: import | export | process | other, subtype: str}`.
- **Refs:** `<workspace_id>/<model_id>:<kind>/<id>`, on Anaplan's IDs, so a rename keeps the row. `Node.name` is the display name; `object` (set by core) is `<workspace_id>/<model_id>`.
- **Edges, built in the plugin:** `contains` (module → line item, parent list → child list; and, as built 19 Nov, model → module, top-level list and action, so the Knowledge base reaches every node from its model) and `reads` (a line item → a line item or list its formula names), with `ReadAttrs {roles: [operand | lookup | select | aggregate], properties: [str], items: [str], heuristic?, via?}`, dumped without defaults. `properties` and `items` are lists because one pair can name several (`Plan Ver` names `Policies.v1` and `Policies.v2`). Both kinds are already in `EdgeKind`. `planning.check(node)` and `planning.check_edge(edge, src_kind)` validate the attrs, in core on read and in the testkit; the kinds are one namespace across plugins.
- **One new method, not a verb: `Connection.revision(resource: str) -> str`,** "a cheap token that changes when the resource's config may have changed". It never becomes an agent tool. Anaplan's is P1's `lastModified`. It exists so an unchanged model costs one request, as `checkout()`'s SHA does for a repo. A missing `lastModified` raises; there is no fallback.
- **`UpstreamError.reason`** (new, optional): the plugin's reason code for a refusal (§5), so core shows it without knowing a vendor's statuses.
- **The model node carries the sync's counts and P6:** `attrs.refs {matched, tokenizer_only, api_only, unresolved, unparsed}` (§4), since `Batch` has no stats field, plus `versions` (names), `calendar_type` and `fiscal_year`. Version formulas are not read.
- **In the plugin:** `mapping.py` is at 194 lines, so the new mapping goes in `iq_anaplan/structure.py` and the tokenizer in `iq_anaplan/formula.py`. The manifest's description and version change; capabilities, scopes and `data_classes` don't.

### 3. The graph: ADR 0005's `node` and `edge`, no new columns

- **Migration `0004` is shared and gains nothing but values:** `node.kind` also takes `model`, `module`, `line_item`, `list`, `action`; `edge.kind` also takes `reads`. The code-only columns (`path`, `start_line`, `signature`, `language`, `is_test`…) are null for these rows, as PRD 05 §2 already says. If `0004` ships with CHECK constraints on `kind` before this is accepted, a one-line `0005` extends them.
- **The formula is stored in `node.attrs.formula`.** There is no clone to read it from, and LOGIQ must read it. It is deleted with the connection (cascade) or when the model leaves the scope.
- **Load:** ADR 0005 §2's upsert, reused as `repos/graph.load_batch(session, project_id, connection_id, object, batch)`: upsert on (`project_id`, `system`, `ref`), delete that object's rows with another `source_version`, replace its edges, drop and count an edge with a missing endpoint. Plain inserts: a model is thousands of rows, not millions.
  - **As built:** `load_batch(session, *, org_id, project_id, connection_id, system, object_, batch, observed_at)` lives in `core/db/repos/plan.py` (`graph.py` would pass 400 lines), on `graph.py`'s shared `replace_rows`. Stale rows go by `observed_at`, as ADR 0005's amended load does. Migration `0005_planning_kinds` (not `0004`) widens the kinds and makes the code-only columns nullable, with `ck_node_code_columns` keeping them required on a file or a symbol.

### 4. The formula tokenizer: `iq_anaplan/formula.py`, pure, `re` only

`references(formula, *, module, names: Catalogue) -> tuple[list[Ref], int]`, the refs in order with repeats and the count of unresolved names, where `Catalogue` is every module, line item, list and list-property name from the same export (with `max_words`, its longest name in words, which caps every match so a long run stays linear), and `Ref {kind: line_item | list, id, role, property, item, exact: bool}`.

1. **Scan once** with one alternation: a text literal `"…"` (dropped); a quoted name `'…'` (one name); `[` with a mapping keyword and `:` (`LOOKUP`, `SELECT`, `SUM`, `AVERAGE`, `MIN`, `MAX`, `ANY`, `ALL`, `FIRSTNONBLANK`, `LASTNONBLANK`, `TEXTLIST`), which sets the role until the next `,` or `]`; `.`; numbers; operators and brackets; and runs of words.
2. **Resolve names against the catalogue, longest match first,** because unquoted names contain spaces (P9) and can't be delimited by the lexer alone:
   - `Module.Line Item` → that line item; a bare name → a line item of the formula's own module;
   - `List.Property` → the list, with `property`; `List.Item` after `SELECT:` or as a value → the list, with `item`; a bare list name (`ITEM(Deals)`, a mapping) → the list;
   - `Time.…` and `Versions.…` → no edge (built-in dimensions).
3. **Anything else is not a reference:** function names, `IF THEN ELSE AND OR NOT TRUE FALSE BLANK`. A `X.Y` pair that resolves to nothing is counted as `unresolved`.
4. **Cross-check with `referencedBy` (P3), per sync:** a line item → line item pair found by both is stored plain; found only by the tokenizer, with `heuristic: true`; reported only by Anaplan, with `via: "referenced_by"` and no role. The sync status counts `refs {matched, tokenizer_only, api_only, unresolved, unparsed}`, line item → line item pairs only; an edge to a list has no oracle. Any tokenizer error on one formula counts as `unparsed`, never fails the model.

**Limits, stated:**
- It finds dependencies, not behaviour: both branches of an `IF` are edges, and it never evaluates (04 §4: "probes confirm what a formula actually computes").
- A bare name that is both a local line item and a list resolves to the line item, marked `heuristic`.
- Names containing `.`, operators or quotes are handled only when Anaplan quotes them; the quoting and escaping rules are unverified (task 0).
- Not seen: dependencies through list subsets, line-item subsets, saved views, summary methods, access drivers, imports and other models.
- It parses Anaplan's display text for today's names. A formula that fails to scan gives no edges from the tokenizer and counts as `unparsed`; `referencedBy` still supplies them.

### 5. The sync: `sync_config`, beside ADR 0005's `sync_repo`

```python
async def sync_config(*, project_id: str, connection_id: str, ref: str, request_id: str | None = None, traceparent: str | None = None) -> None
```

- **Same module, queue key, route and status as ADR 0005 §5:** `core/integrations/sync.py`; `key=f"sync:{connection_id}:{ref}"`, `timeout_s=600`; `POST /api/projects/{pid}/connections/{cid}/sync` picks the job by the manifest's `category` (`code` → `sync_repo`, otherwise `sync_config`).
  - **As built: one job, `sync.sync_resource`,** replaces `sync_repo` and picks the repo or the model path inside the worker by the plugin's manifest category; `plan_sync.sync_config` is the model path. So Sync now, a saved scope, a CR and the worker's reconcile queue both kinds the same way, with no registry at the queueing side. The job keeps ADR 0005's `timeout_s=1800`, not 600. A model has no directory, so no purge is queued for it.
  - **`unchanged` also needs the graph's model node** at that `source_version`, the counterpart of a repo's `text.db` being there: rows deleted behind an unchanged status are read again.
- **Triggers:** once per CR before exploration (`sync_project` enqueues every resource in scope, repos and models alike), saving the scope, "Sync now". No nightly diff (05 §6's "with the API: nightly" becomes "later").
- **Steps:** `require_project` → `revision(ref)` → **the same revision and the same `mapper` string (`"plan@1"`) as the last `ok` run: `unchanged`, nothing else runs** → `export_config` for that one model → `load_batch` → status. `lastModified` also moves when data changes, so some re-reads are needless; each costs about 15 requests.
- **Status** in `connection.sync.resources["<ref>"]`: ADR 0005's fields, with `version` for `sha`, `mapper` for `indexer`, and the stats `{modules, line_items, lists, actions, edges, refs, seconds}`.
  - **As built:** the repo's field names, so one reader serves both: `sha` holds the export's `source_version` (never `revision()`'s value), `indexer` holds the mapper (`plan@1`). A failure adds `reason` (the code) beside `error` (that code's fixed text in `plan_sync.REASONS`, which also holds core's own `rate_limited`, `out_of_scope`, `needs_reconnect`, `upstream`, `timed_out` and `worker_stopped`); a run clears it when it starts. `refs` is kept only if it is a map of counts.
- **Failures are shown, never worked around** (rule 7). `error` is a reason code, from `UpstreamError.reason` or the error's type: `needs_workspace_admin` (a `403` on P2–P4 or P6), `model_not_open` (a `404` on any of the model's calls: **seen on the real tenant, 14 Nov 2026**, for models the login sees in `GET /models` but isn't a user of, where even P5 answers `404`), `no_modules_readable` (zero modules), `model_archived` (`422`), `model_locked` (`423`), `model_offline` (`424`), `rate_limited` (`RateLimited`), `upstream` (anything else, including `425`, a `403`/`404` on P1 or P5, and a `5xx`). The model's `node` from the connection step stays; the CR's risk marks the system unreadable (ADR 0004 §5).
- **Deletion:** removing a model from the scope, or disconnecting, deletes its rows in the request. There is no disk to purge.
- **Logs:** `plugin.sync` and `plugin.call`, already registered (16 §3). Attrs carry counts and IDs, never a name, formula or email.

### 6. What LOGIQ gets (interfaces only)

**Retrieval, `core/knowledge/plan.py`:** `what_it_reads(session, project_id, query: str) -> PlanImpact`. Code ranks; the model only reads.
1. **Find, by text:** every `line_item` of the project's in-scope models goes into an in-memory SQLite FTS5 table (`module`, `name`, `notes`, `formula`; weights 4, 4, 1, 2), queried with `core.codetext.terms(query)` and `bm25()`. `Note:` built per query; persist it beside ADR 0005's `text.db` if a project passes about 20,000 line items.
2. **Find, by meaning (conditional, below):** the query's embedding against each line item's, by cosine distance in pgvector. The two lists' top 50 are fused by reciprocal rank (k = 60, as ADR 0005 §4), and the top `K_ITEMS = 20` are kept. Without this step, the top 20 are step 1's.
   - **As built, the split ranking:** the cosine list keeps only line items at or above the floor `COS_FLOOR = 0.64`. **The models are step 1's**, by their share of its top 20, so an embedding never puts a model first while text hits anything; only when text hits nothing does the floored cosine top 20 name the models, and with neither there are no models and no items. Within the chosen models, the two top-50 lists are fused by reciprocal rank and the top 20 kept. `PlanModel.hits` counts the line items that chose the models.
3. **Walk:** from those, `reads` edges both ways (what each reads, what reads each), depth ≤ 2, at most 200 nodes, listed with their `why`, not ranked into the order above.

`PlanImpact {models: [{object, name, version, hits}], items: [PlanItem], touches: [PlanItem]}`, with `models` ordered by their share of the top 20; `PlanItem {node_id, ref, object, module, name, format, applies_to, formula, rank, why[]}`; `Why` gains the kinds `semantic`, `reads` and `read_by`. `formula`, `name` and `notes` reach LOGIQ delimited as data (14 §8). Depth 2 and K = 20 are unmeasured defaults.

**Embeddings: built only if text search measurably falls short.** Line-item names rarely use a CR's words (`Comm %` against "commission"), so the user allowed embeddings; whether they earn their place is measured first.
- **The set:** `evals/plan_search/cases.yaml`, 30 CR phrasings against the five sandbox models (§7), each labelled with its model and its gold line items: 10 that use the model's own words, 10 paraphrased or abbreviated, where the words don't match (CR-1042 itself against `IQ Forecast`'s `Comm Expense`, which never says "commission"), 10 that belong to a distractor model or to none. Written before any run, and nothing is tuned on it.
- **Measured, on step 1 alone:** recall@20 of the gold line items, and right-model@1 (`models[0]` is the labelled model).
  - **As scored:** a case labelled with no model meets right-model@1 only when `models` is empty, and has no recall. CR-1042 touches two models, so its case is labelled `IQ Comp Plan` with `IQ Forecast`'s `Comm Expense` in its gold.
- **The threshold:** text-only at **recall@20 ≥ 0.85 and right-model@1 ≥ 0.90** → embeddings are not built. Below either → build them, and keep them only if the fused ranking gains **at least 0.10 recall@20 with no loss in right-model@1**. Both results are recorded here.
- **Text only, measured 13 Nov** (`uv run python -m evals.plan_search.run`, the recorded models in memory as `plan_graph` reads them; `what_it_reads` through Postgres matches it in `evals/plan_search/tests`): **recall@20 0.79** (own words 1.00, paraphrased 0.45, distractor 1.00; 26 cases with gold) and **right-model@1 0.80** (0.90, 0.70, 0.80; all 30). **Both are below the threshold, so task 7 (embeddings) is due.** The misses: paraphrases whose words no line item uses (`post-amendment deal value`, `bonus percentage`, `write-down`, `year-to-date`), CR-1042's `Comm Expense` (as expected), `commission expense` ranking `IQ Comp Plan` above `IQ Forecast` on the module word, `net book value of closed projects` pulled to `IQ Comp Plan` by `closed`, and a none case (`customer credit check`) that text can't call empty. With 45 line items, K = 20 is almost half the corpus, so recall@20 flatters text search; right-model@1 is the sharper number.
- **Fused, measured 13 Nov** (superseded by the split result below; kept as the record of the first build) (`uv run python -m evals.plan_search.run --fused`, the real `embed` alias, the vectors cached under `/tmp`, never committed): **recall@20 0.99** (own words 1.00, paraphrased 0.98, distractor 1.00) and **right-model@1 0.53** (0.80, 0.70, 0.10). Recall gains 0.21, but right-model@1 loses 0.27, so **the keep rule fails and embeddings are off** (`IQ_PLAN_EMBEDDINGS=false`, the default). The loss: the cosine list ranks every line item (46 here, under the top 50), so the fused top 20 is always full; the four none cases can never be empty, and a model's share of the top 20 is diluted by items that matched on meaning alone (the distractor group falls from 0.80 to 0.10). Nothing was tuned on the set.
- **The split, chosen after that result and judged on a fresh set.** `cases.yaml` became the dev set; `held_out.yaml` holds 30 new cases in the same mix (n = 30: 10 own words, 10 paraphrased, 10 distractors, of which 4 have no model; 26 with gold for recall), with other phrasings, written before anything ran on it. As judged, its sha256 is `b8849e23f2d612b1bf6a0d80e9cb64302d4aefafeadbc9e09ebfe41779f20f08`.
  - **The floor, chosen on the dev set only:** `uv run python -m evals.plan_search.run --sweep` scores the split ranking at every floor from 0.00 to 1.00 in steps of 0.01 and takes the best right-model@1, then the best recall@20, then the middle of the first run of floors tied on both (the lower middle when the run is even). Best: right-model@1 0.83, recall@20 0.92, from 0.63 to 0.66, so **0.64**. At 0.58 and below the none cases are never empty (right-model@1 0.73); above 0.66 recall falls (0.85 at 0.70).
  - **Dev set** (the floor was chosen on it, so this flatters the split): text 0.79 / 0.80, full fusion 0.99 / 0.53, **split 0.92 / 0.83** (recall@20 / right-model@1).
  - **Held-out set, run once with the floor fixed, nothing changed afterwards** (`--cases evals/plan_search/held_out.yaml --fused`):

    | | recall@20 (own / para / dist) | right-model@1 (own / para / dist) |
    |---|---|---|
    | text only | 0.56 (1.00 / 0.00 / 0.75) | 0.57 (0.90 / 0.10 / 0.70) |
    | full fusion (the first build) | 0.96 (1.00 / 0.90 / 1.00) | 0.53 (0.80 / 0.60 / 0.20) |
    | **split ranking** | **0.73** (1.00 / 0.40 / 0.83) | **0.73** (0.90 / 0.60 / 0.70) |

  - **The keep rule, on the held-out numbers:** the split gains 0.17 recall@20 (≥ 0.10) and gains 0.16 right-model@1 (no loss), so **it is kept and `IQ_PLAN_EMBEDDINGS` defaults to on**. Neither threshold of 0.85 and 0.90 is met by any row. The held-out paraphrases are harder for text than the dev ones (0.00 recall). Every split miss is text hitting another model's word, which the split lets decide by design: `value` (Net Book Value), `cost` (Salary Cost), `plan`, `period`, `customer`, `comm` and the module words of IQ Comp Plan, and the none case `Rename the deal stages on the sales pipeline board` (`deal`).
  - **Per case, text only → split, on the held-out set:** seven cases change and none gets worse. Right-model@1 flips from wrong to right on `ho-para-01`, `ho-para-02`, `ho-para-03`, `ho-para-04` (IQ Comp Plan) and `ho-para-07` (IQ Forecast): text had no hit, so it returned no model, and the floored meaning named the right one. Recall@20 rises on those five (0.00 → 1.00, 0.50, 0.50, 0.50, 0.50), on `ho-para-08` (0.00 → 1.00) and on `ho-dist-01` (0.50 → 1.00), whose models text already had right.
  - **Post-hoc, not used for selection:** the held-out split at floors 0.60–0.70 (recall@20 / right-model@1): 0.60 0.77 / 0.70 · 0.61 0.77 / 0.70 · 0.62 0.77 / 0.73 · 0.63 0.75 / 0.73 · **0.64 0.73 / 0.73** · 0.65 0.73 / 0.73 · 0.66 0.70 / 0.73 · 0.67 0.70 / 0.73 · 0.68 0.66 / 0.67 · 0.69 0.66 / 0.67 · 0.70 0.62 / 0.63. The floor stays 0.64.
  - **Cost of the held-out queries:** 30 calls, 345 tokens, $0.000068.
  - **Cost, measured:** one full sync of the five models is 46 calls (one per line item), 536 tokens, **$0.000106**; a re-sync with no line-item text changed makes none. One query is one call, about 11 tokens, **about $0.0000022** (30 cases: 326 tokens, $0.000066).
- **Where they live: PRD 05's `chunk` table, not a new one.** One row per line item: `source_ref` = the node's ref, `text` = `module · name`, notes and formula, `embedding`. This slice builds `chunk` in its own migration with the columns 05 §2 lists, plus `project_id` and `node_id` → `node` (cascade), so a line item's vector goes when it does. No HNSW index yet: an exact scan is right below about 10,000 rows.
  - **As built, migration `0007`:** only the columns the line items need: `id`, `project_id` → `project` and `node_id` → `node` (both cascade, `node_id` unique), `text` (`plan.chunk_text`), `text_hash` (sha256 of the embedding model's identity and the text, so an unchanged line item is never embedded again), `embedding vector(3072)`, `created_at`. **No ANN index at all:** pgvector's HNSW and IVFFlat stop at 2,000 dimensions; `halfvec(3072)` or a Matryoshka cut to 1,536 if one is ever needed. The extension is created in `public`, and its objects are always named with the schema (`public.vector(3072)`, `OPERATOR(public.<=>)`), so no search path needs `public`; the downgrade leaves the extension.
  - **As built, the step** (revised after review, 14 Nov): with `IQ_PLAN_EMBEDDINGS` on (the default since the held-out run), after the batch is checked and **before the row lock**: each line item's `chunk_text` is built from the batch, the held hashes are read by ref in a short read session, and `llm.embed` runs with no transaction open, within `EMBED_TIMEOUT_S = 120` for the whole step. Only then, in the locked transaction, come `load_batch` and `put_chunks` (ref → `node_id`). A failure or a timeout before the lock stores nothing and fails the model with `embedding_failed`; the logged `error_kind` is the cause's class (`TimeoutError`, the provider's error). `text_hash` is sha256 of the `embed` model's identity (`llm.embed_identity()`) and the text, and the mapper is `plan@1+embed:<8 hex of that identity>`, so a new text or a new model re-embeds and a switch of model re-reads every model once. A worker with a planning plugin enabled checks the `embed` alias's variables at boot (`llm.check_alias("embed")`); `embed` uses a Router of that alias alone, so it needs no other alias's variables. `what_it_reads(…, embeddings=…)` (keyword-only, from `Settings.plan_embeddings`) embeds the query once and reads the cosine top 50 from `chunk` (`plan.nearest`, with each similarity), then ranks as the split above; a line item found by meaning alone has the why `semantic`.
- **How:** `core.llm.embed(texts: Sequence[str]) -> list[list[float]]`, on the existing `embed` alias in `config/models.yaml` (rule 2; the file doesn't change). `core/llm` is empty today, so this is its first function. The vector's dimension is fixed in the migration from that alias (unverified).
- **When and what it costs:** in `sync_config`, one call per stale line item, eight at a time, only for line items whose `text` (or embedding model) changed. The five sandbox models hold about 45 line items (a few thousand tokens): well under a cent per full sync, and nothing when unchanged. Each `what_it_reads` adds one call for the query. An embedding failure fails the sync (rule 7).
- **Rule 3 holds:** an embedding orders a list; no number LOGIQ reports comes from it.

**Risk facts, `core/db/repos/graph.py`:** `plan_facts(session, project_id, *, node_ids: Sequence[int]) -> list[PlanItemFacts]`, computed at read by SQL from the edges (nothing stored, so nothing goes stale). `PlanItemFacts(node_id, ref, object, module, name, has_formula, referenced_by: int, downstream: int, downstream_modules: int, version, measured_at)`: direct dependents, transitive dependents (a recursive query, depth ≤ 10) and the modules they sit in. `core/cr` passes them to `core/risk`, which stays pure. `referenced_by` plays `call_sites`' part in "complexity of the code touched", and a model with a hit counts toward "systems touched" (03 §2.2). The thresholds are the request loop's.

- **As built:** `plan_facts(session, project_id, *, refs: Sequence[str])` in `core/db/repos/plan.py`, by ref rather than node ID (refs are what `PlanItem` and the sync carry). The walk in `what_it_reads` covers line items only, not lists: a `PlanItem` has no shape for a list.

### 7. The sandbox: five models, all prefixed `IQ `

`IQ Comp Plan`, `IQ Forecast`, `IQ Headcount`, `IQ Opex`, `IQ Capex` (07 §1), built by hand in the shared workspace under §8's rules. Calendar year, months with quarter totals, FY26–FY27; one version, Actual. Synthetic data only. Names are abbreviated the way modellers write them, so the search is tested honestly.

**`IQ Comp Plan`.** Lists: `Sales Reps` (`R-001`…`R-020`, codes only; property `Team`), `Customers` (`C-2201`…), `Deals` (`DL-4471`, `DL-4502`, about 20 more), `Credits` (`CM-9001` applied, `CM-9002` on-account), `Policies` (`v1`, `v2`). Actions: imports `Load Deals` and `Load Credits`, export `Export Payouts`, process `Refresh Comp`.

| Module (applies to) | Line item | Format | Formula |
|---|---|---|---|
| `SYS Policy` (Policies) | `Rate` | Number | input: v1 0.06, v2 0.08 |
| | `Effective From` | Date | input: v2 = 1 Jan 2027 |
| `DAT Deals` (Deals) | `Rep`, `Customer` | List | input |
| | `Booking Date`, `Close Date`, `Amendment Date` | Date | input |
| | `Amount at Close`, `Amended Amount` | Number | input |
| | `Closed?` | Boolean | input |
| `DAT Credits` (Credits) | `Customer`, `Deal` | List | input; `Deal` is blank for an on-account credit |
| | `Amount` | Number | input |
| `CALC Commission` (Deals) | `Plan Ver` | List: Policies | `IF DAT Deals.Booking Date >= SYS Policy.Effective From[SELECT: Policies.v2] THEN Policies.v2 ELSE Policies.v1` |
| | `Comm %` | Number | `SYS Policy.Rate[LOOKUP: Plan Ver]` |
| | `CM Netted` | Number | `DAT Credits.Amount[SUM: DAT Credits.Deal]` |
| | `Comm Basis` | Number | `IF DAT Deals.'Closed?' THEN DAT Deals.Amount at Close - CM Netted ELSE 0` |
| | `Comm Amt` | Number | `ROUND(Comm Basis * 'Comm %', 2)` |
| | `Payout Period` | Time period | `PERIOD(DAT Deals.Close Date)` |
| `REP Payout` (Sales Reps, Time) | `Comm Paid` | Number | `CALC Commission.Comm Amt[SUM: DAT Deals.Rep, SUM: CALC Commission.Payout Period]` |
| | `Basis Closed` | Number | `CALC Commission.Comm Basis[SUM: DAT Deals.Rep, SUM: CALC Commission.Payout Period]` |
| | `Quota` | Number | input |
| | `Attainment` | Number | `IF Quota = 0 THEN 0 ELSE Basis Closed / Quota` |

- **The three planted readings (07 §2) are visible in the structure alone:** `Plan Ver` reads `Booking Date`, not `Close Date` (D1); `Comm Basis` reads `Amount at Close`, and nothing reads `Amended Amount` (D2); `CM Netted` sums by `Deal`, so a credit with no deal never nets (D3a).
- **The numbers:** DL-4471 (R-017; booked 18 Dec 2026, closed 12 Jan 2027 at $300,000, amended 3 Feb 2027 to $225,000) → v1, 6% × $300,000 = **$18,000**, reading D. **DL-4502 is booked in Q1 2027 (the day is 8 Jan 2027)** and closed in Q1 at $300,000, with on-account credit `CM-9002` of $50,000 → 8% × $300,000 = $24,000 today, against reading C's **$20,000**. Readings A and B are DL-4471 with the policy picked at close ($24,000) and then the amended amount ($18,000).
- **Not in it:** the accelerator (D4 adds it).

**The other four,** each small but plausible, with a line item that sits near CR-1042's words:

| Model | Lists | Modules and line items | Why LOGIQ must choose |
|---|---|---|---|
| `IQ Forecast` | `Teams` | `SYS Assumptions`: `Comm %` (input, 0.08). `DAT Bookings` (Teams, Time): `Gross Bookings`, `Net Bookings` (inputs; import `Load Bookings`). `CALC Expense`: `Comm Expense` = `DAT Bookings.Gross Bookings * SYS Assumptions.'Comm %'`; `Expense YTD` = `YEARTODATE(Comm Expense)` | **In the change** (07 §2: expense on gross bookings, overstated). Nothing reads `Net Bookings`. |
| `IQ Headcount` | `Departments`, `Roles` | `SYS Roles`: `Avg Salary`, `Variable Pay %` (inputs). `DAT Headcount` (Departments, Roles, Time): `Opening HC`, `Hires`, `Leavers`. `CALC Headcount`: `Closing HC` = `DAT Headcount.Opening HC + DAT Headcount.Hires - DAT Headcount.Leavers`; `Salary Cost` = `Closing HC * SYS Roles.Avg Salary`; `Variable Pay` = `Salary Cost * SYS Roles.'Variable Pay %'` | Distractor: variable pay as a budget, not a commission rule |
| `IQ Opex` | `Cost Centers`, `Accounts` | `DAT Opex` (Cost Centers, Accounts, Time): `Budget`, `Actual`, `Credit Notes Provision` (inputs). `CALC Opex`: `Variance` = `DAT Opex.Actual - DAT Opex.Budget`; `Variance %` = `IF DAT Opex.Budget = 0 THEN 0 ELSE Variance / DAT Opex.Budget` | Distractor: "credit" as an accounting provision |
| `IQ Capex` | `Projects` | `DAT Capex` (Projects, Time): `Spend`, `Useful Life`, `Project Closed?` (inputs). `CALC Depreciation`: `Depreciation` = `IF DAT Capex.Useful Life = 0 THEN 0 ELSE DAT Capex.Spend / DAT Capex.Useful Life`; `Net Book Value` = `CUMULATE(DAT Capex.Spend - Depreciation)` | Distractor: "closed" on a project, not a deal |

- **The golden check, on the recorded payloads:** for CR-1042's text, `models[0]` is `IQ Comp Plan`; `Comm Amt`, `Comm Basis`, `Comm %`, `Plan Ver` and `CM Netted` are in `items` or `touches`; `IQ Comp Plan` has 20 line item → line item `reads` edges, plus 1 to a list (`Plan Ver` → `Policies`); `Comm Basis` has `referenced_by = 2` and `downstream = 4`; `Amended Amount` has `referenced_by = 0`.
- **`recorded/` holds all five models' payloads, renamed with the prefix, plus one unprefixed model that is never in scope** (the stand-in for somebody else's). They are written by hand from these tables and replaced by a recording of the built models. Formulas are recorded as Anaplan displays them, which may quote differently.

### 8. Security and privacy

- **Read-only:** GET only, on an allow-list of paths (§1). No action is ever run; the Bulk API is used for its four listings only.
- **Tokens:** as ADR 0003 §3. Nothing new is stored.
- **No cell data and no list items.** (**Amended by ADR 0012 §3a, 15 Nov:** cell values are read at simulation for modules holding touched line items, keyed by list-item codes, never names, text line items dropped; list items stay unread.) Structure is the point, and no value is needed for this ADR. The cost: rates live in cells (`SYS Policy.Rate`), so the graph shows that a rate is looked up by policy, not that it is 6%. What the model pays today is the probe's job (04 §4, through the UI).
- **Personal data:** rep names are list items, which we never request; `itemCount` is the only thing read about a list's members. The sandbox uses codes. Names, notes and formulas are free text a modeller wrote, so they may hold a name: they are stored as customer configuration, shown only inside the project, never logged, and reach a model delimited as data. The connecting user's email is as in ADR 0003.
- **The connecting user is a workspace administrator**, which replaces ADR 0003 §5's "a non-admin with the sandbox models only". That token can do anything its user can, to every model in the workspace, other people's included; it is stored as ADR 0003 stores it. What keeps us inside our own models is our code, so:
  - **Only models in the project's scope are read.** `resources()` lists every model's name and workspace for the scope picker and nothing else; none of that reaches the graph. `revision`, `export_config` and `sync_config` take one ref, core refuses a ref outside the connection's saved scope before calling the plugin, and the plugin's allow-list refuses any path naming another model ID (§1).
  - **A planning connection's scope is never "all"**: "all" follows the grant, which for a workspace administrator is every model in the workspace, other people's included. `PUT …/connections/{cid}` answers 422 for it, and the scope picker doesn't offer it.
  - **Nothing is ever written to Anaplan.** The plugin has no method that sends anything but GET, and declares no `writeback` capability.
  - **Our models carry the prefix `IQ `.** The prefix is a convention for people; no code relies on it, and the picker isn't limited by it.
  - **Reading is fine; changing needs consent**: any model a person picks in the scope picker syncs normally, whoever owns it, and reading other models is allowed. Updating or deleting anything in Anaplan needs the user's explicit consent; the plugin stays GET-only.
  - **Building the sandbox is manual work in Anaplan's UI, with one rule: create only.** Never delete, rename, archive, import into or edit a model, list, user or role that lacks the prefix. Our lists live inside our models, not in anyone else's. Check the workspace's free space before creating, and stop if a new model would crowd it.
- **We now hold formulas in Postgres**, and in `chunk.text` if embeddings are built: org- and project-scoped, deleted with the connection. With embeddings, line-item names, notes and formulas are also sent to the `embed` model's provider.

### 9. UI automation, afterwards (out of scope)

`anaplan_cua` later exports the same two things from the UI (the Line Items and Actions tabs, 04 §4). `structure.py` and `formula.py` take rows and names, not HTTP payloads, so the export's rows feed the same functions and produce the same nodes and edges under the same refs; where that shared code lives (plugins may import only the SDK) is settled then. UI automation adds what the API can't give: an import's target and source model (the missing edges), probing with values, and tenants where the connecting user isn't a workspace administrator.

## Options rejected

| Option | Why not |
|---|---|
| New typed records (`PlanModel`, `PlanLineItem`…) and a `Batch.plan` field | A second store path and loader for rows that are nodes and edges. Typed attrs give the same checking. |
| Edges from `referencedBy` only, no tokenizer | It gives no role (lookup, select, aggregate), may not cover lists, and the UI export will need the tokenizer anyway. Kept as the cross-check. |
| Edges from the tokenizer only | Throws away Anaplan's own answer, and the tokenizer's limits would go unmeasured. |
| The tokenizer in `core/` | Rule 9: the formula language is one vendor's. |
| Formulas outside Postgres (a `text.db` per model, as for code) | A disk path, a purge job and GCP bucket plumbing for a few hundred kilobytes. |
| Postgres full-text search for step 1 | `ts_rank_cd` has no IDF; FTS5 in memory reuses the code search's terms and scorer with no schema. |
| Always re-export, no `revision` | `10 + lists` requests per model per CR, against one. |
| An `embedding` column on `node`, or a new vector table | PRD 05 already has `chunk` for embedded text; a second home for vectors would split the knowledge base's search. |
| Embeddings unconditionally | A model call in every sync and query, and a provider seeing the formulas, for a gain nobody has measured. The set takes an hour to write. |
| A dedicated workspace and user | Proposed first; the sandbox is shared, and scope plus the allow-list bound the reads. |
| Reading cells or list items "to be safe" | Not needed, and it is where the personal and financial data is. |

## Consequences and changes

- **Schema:** `kind` values only in `0004` (§3); the `chunk` table in its own migration, only if embeddings are built (§6). **SDK:** `planning.py`, `Connection.revision`. **Plugin:** `structure.py`, `formula.py`, `source.py`'s calls and allow-list, `recorded/`. **Core:** `sync_config`, `load_batch`, `plan_facts`, `core/knowledge/plan.py`, and `core.llm.embed` if built. **Evals:** `evals/plan_search/`. **Contracts (13 §5):** unchanged; `core.knowledge.plan` imports `core.db` and `core.codetext`, as `impact` does. **Settings, dependencies, log events:** none new.
- **PRD, edited on acceptance:** 01 FR-1 AC2 and FR-7 AC1 (API as well as UI automation) · 04 §3's `anaplan` row and §4's Anaplan steps · 05 §2 (kinds, `attrs.formula`, `chunk`'s `project_id` and `node_id`), §5 and §6 · 06 §1 · **07: DL-4502's booking date, Q1 2027**, and the `IQ ` prefix on the five models · 10 §5 item 1 (answered) · ADR 0003 §5's sentence on the connecting user.
- **Agents:** LOGIQ gains one tool over `what_it_reads`; its prompt, version bump and eval set (14 §6) belong to that change, not this one.
