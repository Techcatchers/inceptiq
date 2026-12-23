# 0005 · The code index: keep the clone, find the change by text, map its impact with the graph

**Status:** accepted, 13 Nov 2026
**PRD:** 01 FR-1 AC3, FR-7 AC1, FR-10, FR-15 AC1 · 03 §2.2 · 05 §2, §5, §6 · 06 §1, §1.1, §4 · 08 E4 · 13 §3 · **Builds on** ADR 0003 (a project's connection) and ADR 0004 (the queue, the risk rubric); **supersedes** ADR 0002 §7; takes migration `0004`.

## Context

LOGIQ needs two things for a CR: **where the change lands** (ranked files and functions, with the source to read) and **what that touches** (callers, callees, the containing class). ADR 0004 stops every CR at `ready_to_explore` ("exploration waits for the code graph") and leaves five risk factors unmeasured.

The indexer bench and its addendum (10 ERPNext issue → PR pairs, 1.15M lines, tests dropped) measured file recall@10 / function recall@20:

| Variant | Score |
|---|---|
| Plain BM25 over file text (the baseline) | 0.65 / – |
| Graph only, the best run (`enriched`, CodeGraph) | 0.45 / 0.36 |
| `hybrid`: text seeds, then a graph walk, then fusion | 0.65 / 0.30 |
| **`hybrid-fn`: the baseline's top 10 files, then BM25 over the function bodies inside them** | **0.65 / 0.58** |

- **Text finds the change; the graph doesn't help find it.** Seeding a walk from text and ordering by distance scored below ranking bodies by text.
- **With text-first retrieval all three indexers score identically:** the graph only supplies function spans. The indexer no longer affects finding the change.
- **Dropping test files matters most:** with tests kept, `hybrid-fn` falls to 0.35.
- **The sample is small:** against `enriched`, `hybrid-fn` wins 4 pairs and loses 3 (13 of 32 gold functions against 9), and its file recall can't exceed the baseline's. A direction, not a proof.
- **Cost:** a median of about 60 ms per query, at most about 260 ms; the file index builds in about 2.6 s per commit. CodeGraph indexes 1.15M lines in 69 s at 1.2 GB (a laptop), can't put its index outside the tree, and its `codegraph.db` is 273 MB against 8 MB for our own records.

Constraints: the ten rules; systems of record are read-only; one job at a time per repo; deliberately simple (the production layer is parked in the prod notes).

**Option 1 means we store customers' source code:** the checkout and a text index that holds each file's text. Locally both sit on the worker's disk. In GCP nothing persists on the api or the worker: the text index lives in a per-org bucket with its own key and a TTL (§8). Postgres holds signatures and docstrings, never bodies. Everything is deleted on disconnect (§5).

## Decision

### 1. The workspace: one persistent blobless clone per (connection, repo)

**Replaced by ADR 0018 phase 2:** no clone is kept. Each changed-commit sync makes a fresh blobless clone in a temporary directory (`iq-sync-*`, mode 0700) that it removes on every exit, and a sweep removes what a killed worker left; `IQ_WORKSPACE_DIR` is deleted. The validation, the auth header's path and the safety options below are unchanged.

- **Where:** `IQ_WORKSPACE_DIR/<project_id>/<connection_id>/<owner>__<name>/`, holding `tree/` (the clone) and `text.db` (§3). Locally `.workspace/` (already gitignored), mounted into the worker; only the worker reads or writes it. **This is the local layout; GCP keeps no clone on any server (§8).**
- **`owner/name` is validated before it is a path:** each part matches `^[A-Za-z0-9._-]+$` and is not `.` or `..`; `clone_url` must be `https://`.
- **`core/workspace.py` is the only module that runs git.** First time: `git clone --filter=blob:none --no-checkout`. After that: `git fetch`. Then `git checkout --force --detach <sha>` and `git clean -fdx`. Blobless keeps the history (`git log --name-only` needs commits and trees only) and fetches blobs for one tree.
- **Auth:** the plugin's `checkout(ref)` returns the SDK's existing `Checkout` (`clone_url`, `sha` of the default branch's head, `auth_header`, `owners_paths`), with the header built from `tokens.access_token()` (ADR 0003 §3). Core passes it only as `GIT_CONFIG_COUNT=1`, `GIT_CONFIG_KEY_0=http.<origin>/.extraHeader`, `GIT_CONFIG_VALUE_0=<header>`. Never in a URL, argv or `.git/config`.
- **Safety,** as ADR 0002 §7 wrote it: an environment built from scratch (`GIT_TERMINAL_PROMPT=0`, `GIT_CONFIG_NOSYSTEM=1`, `GIT_CONFIG_GLOBAL=/dev/null`, `GIT_LFS_SKIP_SMUDGE=1`, no `GIT_TRACE*`); every command carries `-c core.hooksPath=/dev/null -c core.symlinks=false -c core.fsmonitor=false -c submodule.recurse=false -c protocol.allow=never -c protocol.https.allow=always -c http.followRedirects=false -c filter.lfs.smudge= -c filter.lfs.required=false`. No hooks, no submodules, no LFS; a symlink is checked out as a text file.
- **Unverified: whether a `ghu_` user token authenticates `git clone`.** Task 0 tries it on the real app. **If it fails, the fallback replaces git, it doesn't sit beside it:** a new SDK verb `fetch_archive(resource, sha, into: Path)` streams the tarball API's archive at that SHA, and core extracts it with `tarfile`'s `data` filter into `tree/`. There is then no history, so `churn_365d` and `fix_commits_365d` stay absent (§6). One path ships.

### 2. The index: CodeGraph over the checkout, our own records in Postgres

- **`core/indexer.py` is the only module that runs the indexer:** `index(tree: Path) -> Iterator[IndexedNode | IndexedEdge]`, in our types. Today it runs CodeGraph v1.2.0 (`codegraph init`, telemetry off, `HOME` set to a temp directory) and reads `codegraph.db` with `sqlite3` (`mode=ro`, `PRAGMA trusted_schema=OFF`).
- **Why CodeGraph, now:** not for finding the change (any indexer's spans do), but for the impact step (§4). It leaves 2.5% of references unresolved against 72% of call sites for tree-sitter's name-only resolver (the bench notes the two counts aren't strictly comparable), so its callers and callees are more complete. **The trade-off:** tree-sitter + SQL is incremental, 7× faster, uses 6× less memory and needs no subprocess, and would be the pick if impact edges didn't matter. Task 7 measures it; only this module changes on a switch.
- **A repo never supplies its own index:** `.codegraph/` is deleted before the run and again after it. So every changed SHA is a full re-index (69 s at 1.15M lines); CodeGraph's incremental `sync` needs its saved 273 MB database and isn't used.
- **CodeGraph's database never reaches Postgres.** We load two tables.

| Table | Columns |
|---|---|
| `node` | `id bigint identity`, `org_id`, `project_id`, `connection_id` → `connection` (cascade), `system` (the plugin ID), `object` (`owner/name`), `kind` (`file`, `symbol`), `ref` (`<object>:<path>` · `<object>:<path>#<qualified_name>`, a repeat in one file gets `~2`, `~3`), `name`, `symbol_kind` (function, method, class…), `path`, `start_line`, `end_line`, `signature`, `docstring`, `language`, `is_test bool`, `attrs jsonb` (§6), `source_version` (the SHA), `observed_at`. Unique (`project_id`, `system`, `ref`); index (`project_id`, `path`). |
| `edge` | `project_id`, `src`, `dst` → `node` (cascade), `kind` (`calls`, `contains`, `imports`, `implements`), `attrs jsonb` (`heuristic: true` for CodeGraph's `fuzzy` and `instance-method` resolutions; no `relation`: the indexer merges each pair's kinds into the mapped one, so CodeGraph's own kind isn't kept), `source_version`. PK (`src`, `dst`, `kind`); index (`dst`, `kind`). |

- **Kinds map as ADR 0002 §7's table did:** `instantiates` → `calls`; `extends`, `overrides` → `implements`; anything else is dropped and counted.
- **Load, one transaction per repo:** `COPY` into temp tables; upsert nodes on (`project_id`, `system`, `ref`), so IDs survive a sync; delete that repo's nodes this load didn't stamp with its `observed_at` (amended 13 Nov: by `source_version` would keep stale nodes when only the indexer string changed); delete and re-insert its edges, one per (`src`, `dst`, `kind`). An edge whose endpoint isn't stored is dropped and counted. **The load holds the connection's row lock** and is skipped when the connection went or the repo left the scope meanwhile.
- **Migration `0004_code_graph`,** reversible, with `down_revision = "0003"` (the request loop's `0003_cr_loop`, provisional until its branch is up).

### 3. The text search: SQLite FTS5 in `text.db`, beside the clone

- **`core/codetext.py`** (standard-library `sqlite3`) builds three FTS5 tables at sync: `file_fts(path, body)` over each code file's text, `symbol_fts(node_ref, path, …, body)` over each of its functions' and methods' own lines, and `model_fts(path, body)` over data-model JSON. Tests and JSON stay out of `file_fts` and `symbol_fts`, so they never shift the code files' word statistics (the bench's `--no-tests` corpus). Identifiers are split on `_` and camelCase before indexing, and the query the same way. Ranking is FTS5's `bm25()`.
- **Built as `text.db.tmp`, then `os.replace`d,** so a query never sees half an index. Files over 1 MB or holding a NUL byte are skipped and counted.
- **`text.db` also keeps each file's original text** (a plain `file(path, kind, text)` table), so slices are read from it, never from `tree/`: one read path locally and in GCP, and a query never sees a half-finished checkout.
- **What is indexed is a small, explicit rule list at the top of `core/codetext.py`,** each file getting a `kind`:
  - `code` and `test`: every file the indexer produced a `file` node for (§6 says which are tests), JSON excepted. `code` goes in `file_fts` and `symbol_fts`; a test's text is kept in the `file` table only.
  - `data_model`: JSON that defines a data model, in `model_fts` only and never in the graph. Include: `**/doctype/*/*.json`, `**/*.schema.json`, `**/schemas/**/*.json`. Exclude, checked first: `**/fixtures/**`, `**/test_records.json`, any path with `test` in a segment or name, `**/node_modules/**`, and files over 256 KB.
- **Each sync records what it included:** `text_files {code, test, data_model, excluded, too_large}` in the repo's status (§5).

| Option | Verdict |
|---|---|
| **SQLite FTS5 next to the clone** | **Chosen.** No dependency; real BM25, which is what the bench measured; the source stays in one place (the worker's disk, which the slices need anyway); isolation is the directory. The bench's in-process BM25 took a median of 60 ms. **Measured as shipped (13 Nov, the 1.15M-line scale corpus):** `text.db` builds in 3 s at 113 MB; `what_it_touches` step 1 takes a median of 157 ms over the 10 dev queries, at most 1.2 s cold; the whole index, CodeGraph included, took 72 s at 1.2 GB peak. |
| Postgres `tsvector` in a `code_file` table | A second copy of customers' source, in the database and its backups. `ts_rank_cd` has no IDF, so the bench's numbers wouldn't carry over. A `tsvector` is capped at 1 MB. |
| BM25 in process over the checkout at query time | Re-tokenises about 50 MB per query: seconds, not milliseconds, unless cached, and the cache is this index. |

### 4. Retrieval: `core/knowledge/impact.py`

`what_it_touches(session, project_id, query: str) -> Impact`, in two steps. Code computes every rank; the model only reads the result.

**Step 1, find the change: `hybrid-fn` exactly. No graph in this ranking.**
1. **Files:** `file_fts` over the query (the CR's text and card slots), test files excluded, the top `K_FILES`.
2. **Functions:** `symbol_fts` over function and method bodies, restricted to those files, the top `K_SYMBOLS`. The spans come from the index; the bodies stay on disk (the clone and `text.db`), never in Postgres.
3. **Slices:** each chosen function's lines `start_line..end_line` (at most `SLICE_LINES`), read from `text.db`.
4. **Data models:** a `model_fts` query, the top `K_MODELS` (5), returned beside the files. They never take one of the 10 file slots, so step 1 stays `hybrid-fn` as measured.

**Step 2, map the impact: the graph, after the ranking.** For each chosen function, one query in `core/db/repos/graph.py` lists its **callers**, its **callees** and its **containing class**, one hop, test nodes left out, each with its `why[]` (`called_by`, `calls` or `contains`, and `via` the chosen function). They are listed, not ranked into step 1's order, and come without source. **The bench doesn't score this step yet** (task 7).

**Output** (pydantic, in `core/knowledge/schemas.py`): `Impact {commit, files: [ImpactFile], symbols: [ImpactSymbol], touches: [ImpactSymbol], data_models: [ImpactFile]}`. `ImpactFile {object, path, rank, why[]}`; `ImpactSymbol {node_id, ref, name, symbol_kind, path, start_line, end_line, signature, rank, why[], source}`, where `rank` and `source` are null in `touches`; `Why {kind: text_hit | contains | calls | called_by, via: <ref or null>, terms[], heuristic}`. LOGIQ gets `source` delimited as data: a repo's text is never an instruction.

| Parameter | Value | From |
|---|---|---|
| `K_FILES` / `K_SYMBOLS` | 10 / 20 | `hybrid-fn` as measured: 0.65 / 0.58 |
| Tests | Excluded from both searches and from `touches` | With tests kept: 0.58 / 0.35 |
| Impact hops | 1: callers, callees, the containing class | Not scored yet (task 7) |
| Query time | Median about 60 ms, at most about 260 ms | The bench's in-process BM25; FTS5 measured in task 5 |

- **One difference from the bench to confirm:** the bench read bodies from the clone and scored them in process; `symbol_fts` scores them with IDF over every function in the repo. The E4 run (task 6) checks the number holds.
- **The scorer and corpus differ from the bench too:** FTS5's `bm25()` uses k1 = 1.2 and clamps a negative IDF, where `BM25Okapi` uses k1 = 1.5 with an IDF floor; and the corpus is CodeGraph's file nodes in any language, with a 1 MB cap and no `cypress/` rule. **So task 6 scores E4 through `core.codetext` itself,** not the bench's ranker. **Checked on the dev split (13 Nov, `evals/code_index/run.py`): 0.65 / 0.55 through the shipped code, against the bench's 0.65 / 0.58;** the same files on every pair, one function fewer on 62630. The held-out E4 run is still task 6.
- **`ImpactSymbol.node_id` arrives with migration `0004`:** until then (no `node` rows) `ref` identifies a symbol, and the built `ImpactSymbol` has no `node_id`.
- **Pre-registered for the 50-pair E4 run, and not tuned on the 10 pairs:** `hybrid-fn+walk`, which fuses step 1's function ranking with the functions a walk reaches from them (reciprocal rank fusion, k = 60, each list's top 20; the walk at depth ≤ 2, at most 200 nodes, ordered by distance, then seed rank). It aims at gold functions outside the top 10 files, which `hybrid-fn` can never return. It replaces step 1 only if it beats `hybrid-fn` on function recall@20 there.
- **Not built:** the bench's `hybrid` and `enriched` variants.

### 5. The sync job

`core/integrations/sync.py`, on ADR 0004's queue:

```python
async def sync_repo(*, project_id: str, connection_id: str, ref: str, request_id: str | None = None, traceparent: str | None = None) -> None
async def purge(*, project_id: str, connection_id: str, ref: str | None = None) -> None
```

- **Enqueued with** `queue.enqueue(sync_repo, key=f"sync:{connection_id}:{ref}", queue="index", timeout_s=1800, heartbeat_s=60, …)`: the key refuses a repo that is already queued or running. **Two queues**: `sync_repo` and `purge` run on their own `index` queue and worker (`IQ_INDEX_CONCURRENCY` at once), beside the CR loop's `inceptiq` queue, in the one worker process, so a 30-minute sync never takes a CR's slot. **Heartbeat and reconcile:** a job whose worker died stops reporting in and is swept as aborted; the worker's `recover` runs at startup and every 5 minutes (a saq cron job on one worker), re-enqueues every repo left `queued` or `running` on a connection that is switched on, and deletes workspace directories no scope holds (a lost purge).
- **Triggers:** "Sync now"; saving the project's scope (each repo newly in it); once per CR before exploration (`core/cr` calls `sync_project(project_id)`, which enqueues every repo in scope, in the request loop's next slice). The push webhook stays with the GCP deploy.
- **Steps:** `require_project` → `checkout(ref)` → **the same SHA and the same `indexer` string as the last `ok` run, with `text.db` still there: `unchanged`, nothing else runs** → git → index → `text.db` → history and owners (§6) → load → status. `ReconnectNeeded` and `AuthError` fail without a retry.
- **Status** per repo in `connection.sync`, one `jsonb_set` each: `{resources: {"<ref>": {status (queued, running, ok, unchanged, failed), sha, indexer ("codegraph@1.2.0"), queued_at, started_at, finished_at, error, files, lines, nodes, edges, seconds, text_files}}}`. Each run logs `plugin.sync` (already registered, 16 §3). **`sha` and `indexer` mean what the index holds**: only `ok` and `unchanged` set them, and a failure clears both, so the next run re-indexes; `queued` and `running` writes leave them, so `unchanged` can still be judged. A repo that left the scope while its job ran stores no status and loses its directory; a switched-off connection's repo is skipped and keeps its index.
- **Route:** `POST /api/projects/{pid}/connections/{cid}/sync`, body `{refs?: string[]}` (default: every repo in scope), admins and editors; 202 with `{queued[], already[]}`; 409 when the connection is disabled or `needs_reconnect`.
- **Deletion:** removing a repo from the scope, or disconnecting, deletes its `node` rows in the request and enqueues `purge`, which removes the directory.
- **UI:** the approved 12 Nov app-screens design already shows each repo's index status and stats on the connection page. It gains nothing new: **Sync now**, the five statuses, the stats, and polling while any repo is queued or running.

```mermaid
sequenceDiagram
    autonumber
    actor E as Editor or core/cr
    participant A as core/api
    participant Q as core/queue (Redis)
    participant W as worker: sync_repo
    participant P as plugin (iq_github)
    participant D as disk: tree/ + text.db
    participant G as Postgres: node, edge
    participant L as LOGIQ
    E->>A: POST …/connections/{cid}/sync
    A->>Q: enqueue(sync_repo, key=sync:<cid>:<ref>)
    A-->>E: 202 {queued, already}
    Q->>W: run (one per key)
    W->>P: checkout(ref)
    P-->>W: clone_url, sha, auth header (never stored)
    alt same sha and indexer
        W->>G: status unchanged
    else changed
        W->>D: git fetch, checkout --detach sha (header in env only)
        W->>D: indexer: nodes and edges, then delete .codegraph/
        W->>D: build text.db.tmp (file_fts, symbol_fts), replace
        W->>D: git log 365 d, CODEOWNERS
        W->>G: COPY, upsert nodes, replace edges, attrs, status ok + stats
    end
    L->>W: what_it_touches(project, CR text)
    W->>D: file_fts: top 10 files, tests excluded
    W->>D: symbol_fts in those files: top 20 functions
    W->>D: read each chosen function's lines from text.db
    W->>G: callers, callees, containing class of the chosen functions
    W-->>L: files and functions with source, plus what they touch, each with why
```

### 6. Risk facts: the contract with `core/risk` (ADR 0004 §5)

Written at sync into `node.attrs` **as raw counts, never scores**; the rubric normalises them. **Unknown or unmeasured means the key is absent, never 0 or null.**

| Node | Key | From | Absent when |
|---|---|---|---|
| File | `churn_365d: int` | Commits touching the file: `git log --since=365.days --no-merges --no-renames --name-only` | No history (the tarball fallback) |
| File | `fix_commits_365d: int` | Those whose subject has the Conventional Commits type `fix`, `hotfix` or `revert`, or starts `Revert "` (what `git revert` and GitHub's Revert button write; such a subject doesn't count as following the convention) | Under half of the window's commits follow the convention; no history |
| File | `owner_teams: list[str]` | CODEOWNERS (at `owners_paths`, last match wins): its teams, or its sorted logins when it names no team | No CODEOWNERS, or no pattern matches |
| File | `top_authors: list[{author_id, commits}]` | The three authors with the most commits to the file in the window, as `code_author` IDs (below) | No history |
| File | `test_files: list[str]` | Test files with an `imports` or `calls` edge into the file. **Empty means a coverage gap.** | The repo has no test file |
| File | `measured_at: datetime`, `commit: str` | The sync | Never |
| Symbol | `call_sites: int` | Incoming `calls` edges (fan-in) from code files; calls from tests don't count | The symbol isn't a function or method |
| Symbol | `commit: str` | The sync | Never |

- **A test file** is one whose path has a `test`, `tests`, `__tests__` or `spec` segment, or whose name is `test_*`, `*_test.*`, `*.test.*`, `*.spec.*` or `conftest.py`.
- **Owners are CODEOWNERS plus commit authors,** and not every author is on the platform. A new org-scoped table, in migration `0004`:

| Table | Columns |
|---|---|
| `code_author` | `id bigint identity`, `org_id` → `org` (cascade), `identity_key` (sha256 of `f"{org_id}:{email}"`, the email trimmed and lowercased; unique per org), `display_name` (git's, for the question), `status` (`unknown`, `member`, `external_accountable`, `external_not_accountable`), `person_id` → `person` (set only for `member`), `decided_by` → `person`, `decided_at`, `decision_id` |

  - **The sync** reads `%an` and `%ae` from the log, upserts one row per top author, and sets `member` at once (`decided_by` null) when the email, or the login inside a hosting no-reply address, matches a person's `identities`. Everyone else starts `unknown`. The raw email is used in memory and never stored or logged.
  - **The question, asked once per author:** "Is `<display_name>` part of the org? If not, are they accountable for this codebase?" `core/cr` raises it through LOGIQ's question-creation path when `impact_facts` returns an `unknown` author on the touched code; ADR 0004's ledger owns the routing. This ADR fixes only: the key `code.author_membership.<author_id>` (dots, since routing is the longest prefix on dot segments); an **org-wide** scope, non-blocking, no expiry, so the decision is reused and never asked again; the authority role `dev-lead` (the request loop adds `code.author_membership` → `dev-lead` to the default authority roles, and an org can repoint it in `org.settings["authority_roles"]`); and the options, whose ID the status mapping parses:

    | Option ID | Shown as | `status` | Effect |
    |---|---|---|---|
    | `member:<person_id>`, one per business-profile person | "Yes, `<name>`" | `member`, with `person_id` | Counted as that person |
    | `external_accountable` | "No, but accountable for this codebase" | `external_accountable` | Named as an owner; nothing is routed to them, since they have no login |
    | `external_not_accountable` | "No, and not accountable" | `external_not_accountable` | The CR still shows the suggested modification; no accountability is ever routed to or shown for this author |

    `core/cr` writes the answer with `repos/graph.set_author_status(...)`. The stored decision and the status mean the question is never asked again.
  - **Only `member` and `external_accountable` authors count as owners:** in `owner_teams` when CODEOWNERS gives nothing (then it is their sorted logins or names), and in People's Responsible. `unknown` and `external_not_accountable` never appear in either.
  - **Personal data:** a display name and an email hash, org-scoped, deleted with the org. No raw email anywhere.
- **One read function,** in `core/db/repos/graph.py`:
  `impact_facts(session, project_id, *, paths: Sequence[str] = (), symbol_ids: Sequence[int] = ()) -> list[FileFacts]`. It returns frozen dataclasses from `core/db/rows.py`: `FileFacts(object, path, churn_365d, fix_commits_365d, owner_teams, authors: list[AuthorFact], test_files, measured_at, commit, symbols: list[SymbolFacts])`, `AuthorFact(author_id, display_name, status, person_id, commits)` and `SymbolFacts(node_id, ref, name, call_sites, commit)`, where an absent key is `None`. `owner_teams` is resolved at read (CODEOWNERS, else the owning authors), because an author's status changes after a sync; `authors` carries every top author with its status, so `core/cr` can raise the question for the `unknown` ones. A symbol ID brings its file. `core/cr` calls it and passes the result to `core/risk`, which stays pure.
- **Import contracts, checked:** `core.db` sits below every domain package, so `core.cr` and `core.knowledge` may import it; `core.integrations` and `core.knowledge` stay independent siblings (the sync never imports the retrieval). `core.workspace` and `core.indexer` join the layer of `core.db` and `core.queue`; `core.codetext` and `core.facts` sit side by side one layer above it, since they read the indexer's records (`core.facts` also the workspace's log). None of the four imports a third-party library.

### 7. The image and settings

- **`docker/api.Dockerfile`** gains `git` (apt, no `git-lfs`) and CodeGraph v1.2.0's Linux bundle, pinned by version and SHA-256, with telemetry off. The bench measured the bundle at about 190 MB (74 MB plus its own 115 MB Node); with git, **expect about +230 MB**. **Measured: about +390 MB** (1.9 GB against the previous local image's 1.51 GB; that image may predate some dependencies, so treat it as an upper bound). The image creates `/workspace` owned by its user, so compose's named `workspace` volume inherits it; the worker checks its tools only when a code plugin is enabled.
- **`Settings.workspace_dir`** (`IQ_WORKSPACE_DIR`). The worker fails at boot when it is unset or not writable, when `git` or `codegraph` isn't on the path, or when `sqlite3` lacks FTS5. Compose mounts `./.workspace` into the worker.
- **`Settings.worker_concurrency`** (`IQ_WORKER_CONCURRENCY`, default 4), passed to `queue.worker(JOBS, concurrency=…)`, so syncs and exploration jobs run in parallel. **`core/worker` is the request loop's file, and this ADR's build owns the change;** this ADR records the setting and its default. It is global: saq can't cap one job type.
- **`Settings.index_concurrency`** (`IQ_INDEX_CONCURRENCY`, default 2): a Redis semaphore in `core/indexer.py` (on the client from `core.redis.connect`, never importing `redis` directly), around the indexer step only, so four workers never run four indexers at about 1.2 GB each. A sync that finds no slot waits inside its job (the 30-minute timeout still applies); a slot's TTL is longer than the job's 1800 s timeout, so a dead worker can't hold it for good. Two at once need about 2.5 GB at 1M lines. Per-org concurrency and fairness are production notes, not this ADR.
- **Dependencies:** none new in Python.

### 8. GCP: no clone and no source on the api or the worker (the deploy target; not built now)

The rule: the backend servers hold no clone and no source, for security and for disk. Locally §1 stands.

**Partly realised by ADR 0018 (23 Nov, phase 1):** `text.db` lives in a bucket with this section's 30-day lifecycle, one immutable object per repo, commit and indexer, keyed by project (not org) and without CMEK, and the worker reads it through a local cache of the 3 most recent commits per repo, locally on `fake-gcs`. The ephemeral job, the git bundle, the per-org prefix and CMEK wait for its phase 2; until then the worker still keeps the clone.

**Phase 2 of ADR 0018:** the per-org prefix (`<org_id>/<project_id>/…/<commit>/<indexer>/text.db`), CMEK (one key per deployment, in Terraform) and a reader cache with a 30-minute idle limit are built, and the worker keeps no clone (a fresh blobless clone per changed-commit sync, in a temporary directory). **The git bundle is rejected on measurement** ("to verify", below: a filtered bundle can't be cloned, a restore saves about 5 s on ERPNext, and it would put every author's email in the bucket). **The ephemeral job is phase 3** of ADR 0018, behind `IQ_INDEX_RUNNER` (`local` today; `job` is refused at boot).

- **Indexing runs in an ephemeral, sandboxed Cloud Run Job,** separate from the api and the worker, one execution per repo sync. The worker's `sync_repo` only starts it and records its result. The job runs the same steps on its own temporary disk, then exits:
  1. Restore the repo's **git bundle** from the bucket, if there is one; fetch the new commits; check out the SHA.
  2. Index, compute §6's facts, build `text.db`.
  3. Write `node`, `edge` and `code_author` rows to Postgres; upload `text.db` and the refreshed bundle.
- **Storage:** one bucket prefix per org, `gs://<bucket>/<org_id>/<project_id>/<connection_id>/<owner>__<name>/{text.db, repo.bundle}`, encrypted with a customer-managed key (CMEK) and expired by a lifecycle rule (30 days after the last write). Both objects contain source. An expired `text.db` makes the next sync a real one (§5's `unchanged` needs it present).
- **At query time** the worker downloads the repo's `text.db` into memory-backed temporary storage, keeps it for a few minutes (keyed by the SHA), then discards it. **Nothing persists on the api or the worker.**
- **The job's identity** may only: read the one connection's token and write the graph rows in Postgres, read and write its own prefix, and reach the code host. No other egress.

| Alternative | Why not |
|---|---|
| Postgres full-text search (a `code_file` table) | Puts customers' source in the main database and its backups, beside every org's ledger, with no per-org key or TTL; and `ts_rank_cd` isn't BM25 (§3). |
| A persistent volume on the worker (Filestore) | A clone on a backend server: what the user ruled out. |
| A fresh clone in every job, no bundle | Simplest, and the fallback if bundles disappoint: a full download on every changed SHA. |

**Deploy to-dos:** the Cloud Run Job and its service account; the bucket, its lifecycle rule and the KMS key; IAM for the worker (start the job, read `text.db`) and for the job; a `core/storage` facade for the bucket and a job launcher behind a facade (both new Google client dependencies, added then); a setting that picks the local or the job runner, failing at boot when unset outside development. **To verify then:** a blobless clone can't be bundled whole, so the job's clone is probably a full one; and the size and download time of `text.db` at 1M lines.

## Rejected / later

| Alternative | Why not, or when |
|---|---|
| **Option 2: no stored source, per-function identifier bags** | **Later.** Parked by the user on 13 Nov with the production layer (the prod notes' README, "Code index"). Not designed here. |
| A full clone | Blobless has the same history for `git log --name-only` at a fraction of the disk. |
| Keeping `.codegraph/` for CodeGraph's incremental `sync` | 273 MB per repo beside the tree, and a repo could then supply an index. A full run is 69 s. |
| tree-sitter + SQL now | Identical to CodeGraph at finding the change, and better operationally (§2). **Kept behind the facade as the switch:** if CodeGraph doesn't win caller and callee recall on the E4 set (task 7), tree-sitter replaces it. |
| The graph in the ranking that finds the change (`hybrid`, `enriched`) | Measured below `hybrid-fn` on functions (0.30 and 0.36 against 0.58). One fused variant is pre-registered for E4 (§4). |
| `person` and `team` nodes with `owns` edges; cross-repo edges; embeddings; SQL and other non-code files in the text search | Later: nothing reads them yet. |
| A push webhook; a periodic sync | After the GCP deploy (05 §6). |

## Consequences and changes

- **We hold customers' source:** on the worker's disk locally, in the CMEK bucket in GCP, until disconnect or the TTL. No audit of code reads yet: a production item, parked.
- **We hold personal data about people who may not be users:** `code_author`'s display name and email hash (§6).
- **The worker runs four jobs at once by default, and at most two indexers** (§7), so a sync no longer holds up a CR's intake; two indexers together need about 2.5 GB.
- **Queue wiring** (`core/queue.py`, from the request loop): a job is a plain `async def job(**kwargs) -> None` with JSON-able kwargs that never use saq's `Job` field names. Enqueue with `await queue.enqueue(sync_repo, key=f"sync:{connection_id}:{ref}", timeout_s=1800, ...)`, which returns False when that key is already queued or running; jobs aren't retried (a failure is recorded, Retry is the caller's). Register by appending `sync_repo` and `purge` to `JOBS` in `core/worker/main.py`, and re-enqueue repos left `queued` or `running` with one awaited `await sync.recover()` inside the existing `recover()`. `queue.worker(JOBS, startup=recover, concurrency=…)` takes the concurrency.
- **A query during a sync** may read `text.db` at the new SHA against the old graph for a few seconds. The per-CR sync finishes before exploration starts, so LOGIQ doesn't see it.
- **Schema:** migration `0004` (§2's `node` and `edge`, §6's `code_author`). **Settings:** `workspace_dir`, `worker_concurrency`, `index_concurrency`. **Default `authority_roles`:** `code.author_membership` → `dev-lead`. **SDK:** `iq_github` implements `checkout`; `fetch_archive` only if task 0 fails. **Contracts (13 §5):** three modules join the layer of `core.db` and `core.queue`. **Log events:** none new.
