# 0017 · The Knowledge base section: an admin view of the index, decisions, contracts and each source's health, with maintenance actions only

**Status:** accepted, 19 Nov 2026
**PRD:** 01 FR-5, FR-15, FR-16, FR-19 · 02 §6 · 05 §1, §2, §5, §6 · 11 §1, §7 · 13 §4, §7 · 16 §3 · **Builds on** ADR 0003 (connections, one per project), 0005 (the code index, Sync now, `purge`), 0006 (planning models, `chunk`), 0007 (no source text in the browser), 0010 (`routing.reuse`, stated answers), 0012 (contracts), 0013 (tables; samples for admins only, rows not masked), 0014 (departments), 0015 (draft: contract coverage and replacement), 0016 (accepted: `exploration.link`) · **Migration:** `0024_decision_event` (ADR 0015 proposes `0022_contract_lineage` and ADR 0016 takes `0023_exploration_link`; whichever merges later renumbers).

## Context



What was decided:
1. **Admins only:** the menu entry is hidden from everyone else, and the API answers 403. Access roles gate this admin tool and nothing else. They never drive routing, signing or business visibility.
2. **Updates are maintenance actions only:**
   - re-sync or re-index a source;
   - purge stale entries;
   - retire or supersede a decision, with the actor and the reason, audited as an event.

   The graph and chunks stay derived from their sources and are never hand-edited.
3. **Lists plus neighbourhood, not a full canvas.** Today's local data has about 38k nodes (symbol 29k, file 4k, line_item 3.2k, module 367, action 291, list 153, model 7), 120k edges, 3.2k chunks, 54 decisions and 3 contracts. Everything paginates and is searched on the server.
4. **Coverage:**
   - the code and planning index;
   - decisions, which are org-wide;
   - signed contracts;
   - health and diagnostics per source.

   The business profile and people aren't included.

**What exists today:**
- `node`, `edge` and `chunk` in Postgres. Node IDs survive a sync, because `graph.load` upserts on `(project_id, system, ref)`.
- Edges are indexed by their primary key `(src, dst, kind)` and by `(dst, kind)`.
- `node` has unique `(project_id, system, ref)` and `(project_id, path)`. There's no trigram or full-text index on it.
- `connection.sync.resources[ref]` holds each resource's `status`, `sha`, `indexer`, `started_at`, `finished_at`, `seconds`, `error` and `reason`.
- `ConnectionOut(admin=True)` already sends a connection without a token or secret.
- `Registry.line_url` links a path and lines at a commit.
- `routing.reuse` reuses only a `confirmed`, unexpired decision. Any other match gives `asked_again`.
- `IN_FORCE = {confirmed, stated}` is what the fingerprint, the behaviour, the simulation inputs and the contract build read.
- `event.cr_id` is a non-null FK to `cr`.
- `AccountMenu` already has an admin-only Settings section (Business profile).

**Rule check (AGENTS.md):** nothing is broken.
1. **No new library.** The neighbourhood reuses `ui/flow-canvas`, and `useInfiniteQuery` is exported through `lib/query` from the TanStack Query already installed.
2. **No model call.**
3. **Every count is code.**
4. **400 lines:** the modules are split by owner (§10).
5. **The design gate applies:** see §9.
6. **Logs:** three registered events (§8).
7. **No silent fallbacks:** a bad cursor or an unknown kind is 422.
8. **Tests ship** with each step.
9. **No vendor names in core:** kinds are generic, and `plugin_id` is data.
10. **Tidy:** `make check` stays green.

In addition:
- systems of record stay read-only, since Re-index only reads them;
- no agent is involved;
- core and plugins don't import each other;
- `core.knowledge` and `core.integrations` stay independent siblings in the Layers contract, and `core.api` composes them.

## Decision

### 1. Who sees it, and where

- **API:** one router, `core/api/kb.py`, with `dependencies=[Depends(require_admin)]`. Every route answers 403 "Forbidden: admin only" to editors and viewers, reads included. Purge and decision retire are admin-only too, and so is Sync now's new `reindex` flag (§4). Sync now itself stays as it is: admins and editors.
- **Web:**
  - **The menu entry:** "Knowledge base" in `AccountMenu`'s Settings section, beside Business profile, shown only where `useCanEdit("Settings")` (admins).
  - **The page:** `/knowledge/`, a static-export page whose client fetches.
  - **A non-admin who opens the URL** gets the 403 as a muted "For admins only" card. The page never renders data it wasn't sent.
- **Project scoping:**
  - The index, sources and contracts belong to a project. The page reads `useCurrentProject`, names the project under its title with **Change on Home** (PRD 11 §1), and shows `NeedsProject` when none is chosen.
  - **Decisions are org-wide.** The Decisions tab lists the org's, with a "This project's requests" filter (resolved question 4).

### 2. Paths: by owner, as the rest of the API

Project data lives under `/api/projects/{project_id}/kb/…`, behind `CurrentProject` (`require_project`, the one gate; ADR 0003 §2). Org data lives under `/api/kb/…`. This is the split `/api/departments` and `/api/projects/{pid}/business-users` already use. A flat `/api/kb?project=` would skip `CurrentProject`, and every handler would have to repeat the gate.

**Pagination:**
- keyset on `(lower(name), id)`, or `(decided_at desc, id)` for decisions;
- `cursor` is opaque base64url JSON, and a malformed one is 422;
- `limit` is 1–200, default 50;
- every page carries `total` (an exact count, which is cheap at this size) and `next_cursor | null`.

**Search:**
- `q` (at least 2 characters, `%` and `_` escaped) is `ILIKE` over `name`, `ref`, `path`, `signature` and a line item's `attrs->>'formula'`;
- `ref=` is an exact lookup.

**Why not the existing indexes:** ADR 0005's FTS5 `text.db` sits on the worker beside the clone, and in GCP the api has no clone at all. ADR 0006's `what_it_reads` embeds the query, which means a model call per search and the query leaving the platform. This view finds entries by what they're called, and that stays in Postgres and in the app.

**Schemas:** every response model is a strict pydantic `Schema` (`extra="forbid"`) in `core/knowledge/kb_schemas.py` (`core/integrations/kb_health.py` for the sources).

| Route | Answers |
|---|---|
| `GET /api/projects/{pid}/kb/sources` | `KbSources {totals: {nodes: {kind: n}, edges: {kind: n}, chunks, decisions, contracts}, sources: [KbSource]}` (`decisions` counts those decided or reused on the project's requests). Each `KbSource` is `{connection: ConnectionOut, resources: [KbResource], stale: [{object, why: out_of_scope \| unreadable, nodes, edges, chunks}]}`, where `connection` is the existing admin shape, never a token or secret. Each `KbResource` is `{ref, name, kind (repo, model, tickets or table), status, version (the stored `sha` or revision), synced_at (`finished_at`), seconds, error, reason, missing (in scope but access removed), nodes: {kind: n}, edges: {kind: n}, versions: [{version, nodes}], drift: bool, embeddings: {embeddable, embedded, stale} \| null, checks: KbChecks}` (§3) |
| `GET /api/projects/{pid}/kb/nodes?kind=&q=&ref=&connection_id=&linked_to=&edge=&direction=&cursor=&limit=` | `Page[KbNode {id, kind, name, ref, system, object, path, start_line, end_line, symbol_kind, is_test, source_version, observed_at}]`. `kind` is one of `NODE_KINDS` (422 otherwise). `linked_to` with `edge` and `direction` (`in` or `out`) lists one node's neighbours of one edge kind in full: this is the entry's "Show all" |
| `GET /api/projects/{pid}/kb/nodes/{node_id}` | `KbEntry {node: KbNode, signature, docstring, attrs, source: {connection_id, plugin_id, object, version, path, lines, observed_at, url}, chunk: {text, created_at, stale} \| null, links: [{direction, kind, total, heuristic}], findings: [{kind: name_only \| cross_language, count}], used_in: UsedIn}`. `findings` are code-made and neutral, as Simulate's are: "All 4 calls resolve by name only, 3 of them to TypeScript files". `attrs` is sent as stored: a line item's formula and notes, a table's columns and its 5 sample rows (ADR 0013 §7, admins only), a file's risk counts, an issue's fields. `url` comes from `Registry.line_url` at `source_version`. No source body is sent (resolved question 2). The embedding vector is never sent. 404 "This entry is gone since the last sync" for an unknown ID |
| `GET /api/projects/{pid}/kb/nodes/{node_id}/neighbours?per_group=12` | `{groups: [{direction, kind, total, nodes: [KbNode + heuristic]}]}`: one hop, capped per (direction, edge kind) group, 1–50, default 12. The graph draws 6 a side from it, with an "N more" node |
| `GET /api/kb/decisions?q=&status=&project_id=&cursor=&limit=` | `Page[KbDecisionRow {id, key, scope, value, status, department: DepartmentRef \| null, by: PersonRef \| null, at, valid_until, cr, reuses}]`. `q` matches the key and the value. `project_id` keeps decisions decided or reused on that project's CRs |
| `GET /api/kb/decisions/{id}` | `KbDecision {decision: KbDecisionRow, given_against, rules, decided_on: {cr, question_id, label} \| null, reused_by: [{cr, question_id, at, cr_status}], holders_open: [cr], on_key: [KbDecisionRow + superseded_by], events: [{type, by, at, reason, superseded_by}]}` (§5) |
| `POST /api/kb/decisions/{id}/retire {reason, superseded_by?}` | `KbDecision` (§5) |
| `GET /api/projects/{pid}/kb/contracts?q=&cursor=&limit=` | `Page[KbContract {cr, title, version, status, signed_at, approved_alone, systems: [{id, label, role, refs: [ref]}], decisions, scenarios, signers}]`. The detail is the existing Contract page (`get_contract`, `contractHref`): nothing is rendered twice |
| `POST /api/projects/{pid}/connections/{cid}/sync` (existing) | `SyncIn` gains `reindex: bool = false` (§4) |
| `POST /api/projects/{pid}/connections/{cid}/purge {objects?}` (new, admin) | `PurgeOut {objects: [str], nodes, edges, chunks}` (§4); `objects` omitted means every stale one; one that holds entries and isn't stale is 422, and one that holds none (a repeat) counts zero |

**`UsedIn`** (`core/knowledge/used_in.py`, pure over rows) is a reverse lookup on the entry's `ref`. It reads:
- `contracts`: the project's contract versions whose `systems[].touched` holds it;
- `explorations`: the latest `ok` exploration per CR whose stored impact chose it;
- **`areas`, once ADR 0016 merges:** each Linker area in `exploration.link.repos[].areas` whose `refs` hold it, with its label and CR ("Finding the lyrics page", CR-1060).

It's one query each over a project's few dozen rows, intersected in Python.

ADR 0016's link is what LOGIQ thought a business phrase meant in the code. Seeing it beside the entry is the "validate" use. It's shown read-only and never edited.

### 3. Diagnostics: what "validate the connection" reads

`core/integrations/kb_health.py` builds `KbSources` from the connection rows, `service.in_scope`, the stored sync status and three grouped queries. For each resource:

| Check | From | Says |
|---|---|---|
| Last sync and version | `sync.resources[ref]`: `finished_at`, `sha` (or the revision), `status`, `seconds` | "Synced 2 h ago at `b77d0e1`, 41 s" |
| Failed, refused or stale reads | `status`, `error` and `reason` as stored (`sync_status`'s fixed texts and codes); `missing` from `ConnectionOut` | The stored reason, never a plugin's message |
| Counts by kind | `node` grouped by `(connection_id, object, kind)`; edges joined to their `src` node and grouped by kind | What the index holds |
| Version drift | `node` grouped by `(object, source_version)` | `drift` is true when there's more than one version, or one that isn't the status's `sha`. Re-index clears it |
| Embedding coverage (planning only) | the object's `line_item` nodes left-joined to `chunk`; stale when `chunk.text_hash` isn't `plan.chunk_hash(plan.chunk_text(…))` today | `embeddable`, `embedded`, `stale`; null for kinds with no chunks (code, tickets, tables). `chunk.embedding` is non-null, so "a chunk without an embedding" means an embeddable node with no chunk, or a stale one |
| **Index checks** (`KbChecks`) | `indexer` from the status (the indexer and its version, so a rebuild after an indexer bump is visible); **code:** `name_only`, the edges whose `attrs.heuristic` is true (matched by name only), and `cross_language`, the `calls` edges whose two ends have different `language`s; **planning:** `refs`, the formula-reference counts the sync already stores on the model node and the status (`matched`, `api_only`, `tokenizer_only`, `unresolved`; ADR 0006 §4), summed across the source's models, and `embedded` (the last sync's count) | Whether the links can be trusted. In today's index, `calculate_commission`'s 4 calls all resolve by name only, and 12,160 calls cross languages |
| Stale entries | the connection's node `object`s that are **out of scope** (outside `service.in_scope(row)`), or in scope but **unreadable**: `missing` (access removed) or a last sync whose status is `failed` with a refusal code (`kb_health.UNREADABLE`: `needs_workspace_admin`, `model_not_open`, `no_modules_readable` and `model_archived` for planning, `site_gone` for tickets, `not_found` for tables); with their node, edge and chunk counts. **Amended at build and review:** a transient failure (`rate_limited`, `timed_out`, `model_locked`, `upstream`, `needs_reconnect`), a good sync that kept an old code, a queued retry and `table_read`'s runtime `schema_changed` mark are never stale; a connection whose grant was never read (`resources` null) has nothing stale | What Purge removes |

**Freshness against the source** is the stored version and its age, plus the last sync's own result (`unchanged` means it checked and nothing moved). **Sync now is the live check:** an unchanged commit or revision costs one read and changes nothing. There's no live head probe (resolved question 3).

### 4. Maintenance actions

| Action | Exists? | What it does |
|---|---|---|
| **Sync now** | Yes (ADR 0005, `connection_sync`) | Reused as is, through `features/integrations`' `useSyncNow` |
| **Re-index** | New flag | `SyncIn.reindex = true`, admins only (403 for an editor), clears each ref's stored `sha` and `indexer` before queueing (what `sync_status.failed` already does), so an unchanged commit or revision is read and loaded again and a ticket project's cursor restarts. A ref already queued is cleared too (its job reads the status when it starts); a running one is left to finish, and `kb.reindex_queued` counts only the refs marked. Same `sync_resource` job, same key, so a running sync isn't doubled. Unchanged chunk text still isn't re-embedded (its hash matches) |
| **Purge** | New route; the graph half is new | Today's `purge` job removes only a repo's clone and `text.db`. A scope change deletes the removed objects' nodes (`sync_queue`, through `graph.delete_object`), but nothing removes an unreadable resource's entries, or leftovers a failed scope change missed. **The new route deletes the graph entries itself**, in one transaction under the connection's row lock (`connections.lock_connection`, as a scope change and the planning load take it): <ul><li>it counts each stale object's nodes, edges and chunks, for the answer;</li><li>it runs `graph.delete_object` per object. That deletes the `node` rows; `edge.src` and `edge.dst` and `chunk.node_id` are `ON DELETE CASCADE`, so the edges and chunks go with them;</li><li>for an **unreadable** object still in scope, it clears the status's `sha` and `indexer` (`sync_status.failed`'s fields), so the next good sync loads it whole;</li><li>after the commit, it queues `sync_queue.enqueue_purge` for each **out-of-scope** code object's clone. The `purge` job already keeps the clone of a repo back in scope.</li></ul>Idempotent: a second press finds nothing stale and returns zeros. The scope is never changed: removing a resource from the scope stays on Integrations |
| **Retire a decision** | New | §5 |

Re-index and Purge confirm in place (`ui/confirm-in-place`), naming what will happen ("Purge 2 repos left out of the scope: 3,104 entries"). Retire and Supersede confirm in a modal with the required reason, as the design proposes (a second exception to "confirm in place", after Archive; DESIGN.md, pending).

### 5. Retiring or superseding a decision

**The meaning:** a retired decision is **never reused by a new question**. It **stays in force on the CRs that already hold it.**

**Why it keeps that force:**
- The decision was answered or reused on those CRs.
- Their fingerprints, behaviour, simulations and contracts were built on it.
- ADR 0010 says stored routing stands.
- Taking it out of `IN_FORCE` would move the fingerprint of every open CR holding it, superseding versions in sign-off for a change nobody on them made.

**The new status `retired`**, set by `core/knowledge/ledger.retire` (the only decision writer) through a new `repos/decisions.retire`:
- **`IN_FORCE` gains `retired`** (`core/cr/question_states.py`, the request loop's file). The fingerprint and every reader of `IN_FORCE` are unchanged for holders.
- **`routing.reuse` is unchanged.** It already reuses only `confirmed`, so a retired match gives `asked_again`, and the question is routed as new.
- **`decisions.keys()` is unchanged.** It lists only confirmed keys, so a retired key drops out of LOGIQ's key hints. A later CR may phrase the key afresh: it is asked either way.

**Supersede** is retire with `superseded_by`, an existing decision that:
- is in the same org;
- has the same key;
- is `confirmed`;
- was decided after it (as the design draws it);
- has a scope that overlaps (`routing.overlaps`). Otherwise the request is 422.

The pointer is the existing `decision.superseded_by` column. `routing.reuse` then finds the newer decision first (`by_key` is newest first). Superseding never creates a decision or a value: only an authority's answer does that.

**The request:** `POST /api/kb/decisions/{id}/retire {reason: 1–500 chars, superseded_by?}`, in one transaction with `SELECT … FOR UPDATE` on the row.

| The decision is | Answer |
|---|---|
| `confirmed` | 200: status `retired`, `superseded_by` set if given, one `decision_event` |
| Already `retired`, any body | 200, unchanged, no new event (idempotent) |
| `superseded` (by an answer, `ledger.record`) | 409 "Already superseded by D-0177" |
| `stated` (in force for one CR only, ADR 0010 §3) | 409 "A stated answer isn't reused, so there's nothing to retire" |
| `disputed` (in force nowhere until a resolution supersedes it) | 409 "Settle the dispute first: D-0177 is disputed". **Amended at review:** `retired` is in `IN_FORCE` and `disputed` never was, so retiring a disputed decision would put the contested value back in force on its holders |

**The audit: a new insert-only `decision_event` table** (migration `0024`), because `event.cr_id` is a non-null FK to `cr`. An org-wide decision outlives its CR, and a seeded one names a CR from before INCEPTIQ (`CR-0991`).

**The confirmation:**
- The confirmation lists `holders_open`, the CRs before `approved_for_dev` that hold the decision: "CR-1061 keeps it. New requests will be asked again."
- The decision's history shows "Retired by Priya, 19 Nov: <reason>", with the replacement linked.
- The department isn't notified (resolved question 6).

**What it doesn't do:**
- No undo: the next answer on the key makes a new decision.
- No re-ask on open CRs (resolved question 1).
- No change to any CR's fingerprint.

**Every direct status check, and what it does with `retired`** (the request loop's review; `rg '"confirmed"' core` and the `IN_FORCE` readers). Question statuses (`confirmed`, `reused`) are separate from decision statuses, and a retire changes no question.

| Where | Reads | With `retired` |
|---|---|---|
| `core/risk/routing.reuse` | the decision: `status == "confirmed"` and unexpired | Not reused: `asked_again`, the question routed as new. **Changed at review:** the first overlapping match that is `retired` stops the search (`known` is newest first), so an older confirmed decision on the key is never reused in its place; a supersede's replacement is newer, so it is met first and reused. The request loop reviews it |
| `core/db/repos/decisions.keys` | the decision: `status == "confirmed"` | Left out of LOGIQ's key hints. **Unchanged** |
| `core/cr/question_states.IN_FORCE`: `loop.current_fingerprint`, `explore_map`, `simulate`, `contract_build`, `prototype/inputs` | the decision | **Gains `retired`**, so a CR that holds it keeps its fingerprint, behaviour, simulation inputs and contract capture |
| `core/knowledge/ledger.record` → `decisions.supersede` | a new answer on the holding CR's question supersedes the old decision | A retired decision becomes `superseded`, `superseded_by` the new one; its `decision_event` history stays. Unchanged |
| `core/cr/views` (`DecidedCard`, the "decided" counts), `involved`, `answers` (`question.status in {"confirmed", "disputed"}`), `ratify` (`q.status == "stated"`) | the **question** status (`SETTLED`, `stated`) | The question stays `confirmed` or `reused`, so it still shows as **decided** and never vanishes. Unchanged |
| `core/cr/question_view` (`decision.status == "stated"` → `awaiting`) | the decision | `retired` isn't `stated`, so nothing awaits. Unchanged |
| `DecisionOut` (the CR's question card) | new field | **`retired: {at, superseded_by} \| null`**, so the card adds a quiet "Retired 21 Nov" note beside "Decided"; `bundle` loads the held decisions' `decision_event` rows in one query |

**The card on a CR that holds a retired decision**: For you gives the requester an informational `RetiredDecisionCard {label, decision_id, at, superseded_by}`: "D2 was retired on 21 Nov; Change this or re-ask to use the newer rule". It never blocks, adds no action of its own and moves nothing: the CR keeps using the decision by design. Its links:
- **For a question this CR decided** (`confirmed`): change the answer as today. That supersedes the decision on this CR and moves the fingerprint, as any changed answer does.
- **For a `reused` question there's no path today,** because `answers.ANSWERABLE` leaves out `reused`. The request loop adds a small **re-ask**: the question routed again as new through `routing.plan`, which then finds the replacement or asks.
- **Once the CR is approved for development:** Change this (ADR 0015). It shows until the CR is terminal (rejected or withdrawn) or the question no longer holds that decision.

### 6. Personal data

The rule is "PII is the business's choice": nothing is masked in the app, and only what leaves the platform is guarded. **This view stays in the app**:
- it calls no model;
- it logs no value;
- it exports nothing.

What it shows, to admins only:
- names (who decided, who signed);
- an issue's fields;
- a table's samples, as read (ADR 0013 §7).

Secrets never leave `connection` (`ConnectionOut` and `read_secrets` only). The tests assert that no response carries a token, a secret or a key named like one.

### 7. Data and performance: migration `0024_decision_event`

| Table | Shape |
|---|---|
| `decision_event` (new) | `id` bigint identity, `org_id`, `decision_id` (FK `decision.id`, NO ACTION: decisions are never deleted), `type` (check: `retired`), `actor` (FK `person.id`), `reason` text not null, `data` jsonb not null default `'{}'` (`{superseded_by}`), `at` timestamptz default now(); index `(decision_id)`. Insert-only |

- `decision.status` has no check constraint, so `retired` needs no DDL.
- **The downgrade is lossy:** it drops the table and sets `retired` back to `confirmed`, so **retired decisions become reusable again** and their reasons and actors are lost. The migration's docstring says so.
- **No index for nodes.** The list, search and diagnostics queries scan one project's rows: 38k nodes in roughly 10–30 ms, and the edge counts over 120k in under 100 ms. Neighbours and `linked_to` use the edge primary key (`src`) and `ix_edge_dst_kind` (`dst`). Measure p95 on the local data, and the budget is 300 ms per route.
- `# Note:` scans per project. A `pg_trgm` GIN index on `name` and `ref`, and a btree on `(project_id, kind, lower(name), id)`, are the upgrade when a project passes about 200k nodes or the budget fails.

### 8. Logs and events (16 §3)

| Event | When | Attrs (IDs and counts only; never a reason's text, a value, a ref or a name) |
|---|---|---|
| `decision.retired` | a retire that changed something | `decision_id`, `superseded` (bool), `holders_open` (count) |
| `kb.reindex_queued` | Sync now with `reindex` | `connection_id`, `refs` (count) |
| `kb.purged` | a purge | `connection_id`, `objects`, `nodes`, `edges`, `chunks` (counts; `outcome: skipped` at zero) |

A new family, `kb.*`, holds the two KB events. Reads log only `http.*`, and a slow one logs `db.slow_query`.

**One new ledger table** is `decision_event`. No new `event` type is added.

### 9. The web: the design

- **The entry point:** the avatar menu's Settings section, after Business profile, admins only, with one new icon, `Network` (Lucide, through `ui/icons`). Anyone else opening the URL gets a muted "For admins only" card.
- **The page:** `/knowledge/` (`shell`, 80 rem, like Integrations), with the project line and Change on Home. It has four tabs, with the tab in the URL:
  1. **Sources** (the landing): one row per connection with its health as an icon and words; the "What's stored" table by kind, each kind linking to Browse filtered to it; then the Decisions and Signed contracts summaries (`totals`).
  2. **Browse:** the server search, with Kind and Source as anchored popovers (sheets below 55 rem); a row list (system icon, name, one meta line, a fixed links column) with Show more, 50 at a time; a "Called by X" chip arrives from "Show all N" (`linked_to`).
  3. **Decisions:** In force · Superseded · Retired as a toggle (the `status` filter). **Adjust:**
     - the org's decisions with a "This project's requests" filter, not the project's only (resolved question 4);
     - the **Needs reconfirming** group waits for FR-15 AC2's reconfirm, which isn't built, so it's dropped for the first release.
  4. **Contracts:** grouped into Signed and Superseded.
- **Detail views** (`flow`, 66 rem, like the connection page), all inside `/knowledge/` by query string (`?node=`, `?decision=`, `?contract=cr:version`, `?source=`), since the site is a static export:
  - **Entry:**
    - `findings` first;
    - the signature (code) or the formula, with its embedded text behind a disclosure (`chunk`);
    - Where it came from;
    - the Neighbourhood;
    - Links grouped by edge kind;
    - Used in.
  - **Decision:** the decision as the focus card; What it relied on (`given_against`, `rules`); Reused in; History; then Retire or supersede (a modal, §4).
  - **Contract version:** what it covers and its signatures and versions, from the `kb/contracts` row, with "Open contract v2" linking to the real Contract page (`contractHref`). No new detail route.
  - **Health per connection:** the fact strip; the warning banner with Sync now; the resources, problems first; Index checks (`checks`); Stale entries with Purge, confirmed in place.
- **The Neighbourhood** reuses the change flow's node and canvas (`ui/flow-canvas`):
  - what links in on the left, the entry in the middle, what it links to on the right;
  - **solid** edges are resolved links, **dashed** ones matched by name only (`heuristic`), said in a legend and on each node in words;
  - 6 a side, then an "N more" node to Links, or to Browse past 50;
  - below 40 rem it stacks as lists;
  - an empty side takes no column.
- **Freshness, adjust:** "read N ago" with the version and the last sync's result. "Changed since read" goes, since there is no live head probe.
- **Words:** "entry", "source" and "link", never "node" or "edge". Relative times with the exact UTC time on hover; SHAs as they are; no ellipsis labels. Pickers are popovers. 390 px and axe at 0.
- **DESIGN.md after approval:**
  - the Retire modal as a second confirm-in-place exception;
  - the `Network` icon;
  - the Neighbourhood graph, the "What's stored" kind table and the Sources row as component specs.

### 10. Modules (each under 400 lines)

| Module | Holds | Owner |
|---|---|---|
| `core/db/repos/kb.py` | the node page, the entry, neighbours, the grouped counts, stale entries, the contract page | The contract side |
| `core/knowledge/browse.py`, `kb_schemas.py`, `used_in.py` | the browse and entry shapes, the cursor, `UsedIn` | The contract side |
| `core/integrations/kb_health.py` | §3 and Purge | The contract side |
| `core/knowledge/ledger.py` (`retire`), `core/db/repos/decisions.py` (`retire`, `events`, `reused_by`) | §5 | The contract side builds; **the request loop reviews** |
| `core/cr/question_states.py` (`IN_FORCE` += `retired`) | §5 | **The request loop** (a one-line change; the contract side may open it in the same PR with the request loop's review) |
| `core/cr/schemas.py` (`DecisionOut.retired`), `bundle` (the held decisions' events), `for_you.py` (`RetiredDecisionCard`), the re-ask of a `reused` question | §5 | **The request loop** |
| `core/api/kb.py`, `core/api/kb_decisions.py` | the routes | The contract side |
| `core/api/integrations.py` | `SyncIn.reindex`, the purge route | The contract side |

**As built:** the Layers contract moves three things.
- The decision shapes and the retire flow are in `core/cr/kb_decisions.py`: the supersede check needs `core.risk.routing.overlaps`, `holders_open` needs `question_states.DONE`, and `PersonRef` is `core.cr`'s.
- `KbSource` (it wraps `ConnectionOut`) is in `core/api/kb.py`, and the purge route sits there too, since `core/api/integrations.py` was at its limit. `ConnectionOut` moved, unchanged, to `core/api/connection_view.py`.
- `KbDecisionRow` gained `project {id, name} | null` (the deciding CR's) and `superseded_by`; findings are `{kind, direction, count, of}`; a contract's systems carry `roles`.

## Options rejected

| Option | Why not |
|---|---|
| **A full graph canvas** (Cytoscape, Sigma or React Flow over the project) | Lists plus a neighbourhood were chosen. A canvas would add a library, and 38k entries can't be read on one. |
| **Hand-editing entries or chunks** | The index is derived from its sources, and the next sync would overwrite an edit, leaving the knowledge base disagreeing with the system of record. Decisions change only by an authority's answer. |
| **A separate admin app or a database console** (pgAdmin, Metabase) | A second sign-in and deploy, no project gate, and `connection`'s tokens and secrets within reach. |
| **Open to editors or everyone** | The user: admins only. |
| **Search through FTS5 `text.db` or `what_it_reads`** | The first lives on the worker; the second makes a model call per search, and the query leaves the platform (§2). |
| **Source bodies in the entry** | ADR 0007 keeps source text out of the browser, and in GCP the api holds no clone. The entry links to the lines at the commit instead (resolved question 2). |
| **Retire as the existing `superseded` status** | `IN_FORCE` excludes it, so every open CR holding the decision would change fingerprint and lose its version in sign-off. |
| **The audit on the CR ledger's `event`, or a nullable `event.cr_id`** | A decision outlives its CR (seeded ones name a CR that doesn't exist), and every reader of `event` assumes a CR. |
| **Retire columns on `decision`** (`retired_by`, `retired_reason`) | Not an event, and it keeps one change only. |
| **A live head probe per resource for freshness** | A system call on every page load, or a worker round trip. Sync now already answers it (resolved question 3). |

## Consequences

- Admins can see what the index, the decision ledger and the contracts actually hold, and why a read failed, without reading the logs or the database.
- **A retired decision changes org-wide reuse at once,** and for new questions only. Holders keep it. A mistaken retire costs one question asked again.
- `retired` is a new `IN_FORCE` member, so every reader of it treats a held, retired decision as before. A contract built after the retire records `status: retired` in its decision capture, which is accurate.
- Node IDs in links survive syncs. An object removed and re-added gets new IDs, so an old `?node=` link answers "This entry is gone since the last sync", with a search by ref.
- No vendor name, model call or library is added. The scans have a named ceiling (§7).
- **The API changes:**
  - `SyncIn` gains `reindex`;
  - the purge route is new;
  - the `kb` routes are new;
  - `make gen-api`.

## Risks

- **`attrs` sent as stored:** a future plugin that stored something sensitive in `attrs` would show it to admins. No plugin stores one there today, and a test asserts that no response key looks like `token`, `secret` or `password`.
- **The retire seam lands in the request loop's area** while the request loop builds ADR 0016. It is a one-line `IN_FORCE` change plus a new writer in `ledger.py` before merge.
- **Migration numbers:** 0022 (ADR 0015) and 0023 (ADR 0016) aren't on main yet. Whichever merges later renumbers.
