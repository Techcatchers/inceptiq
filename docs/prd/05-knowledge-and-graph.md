# 05 · Knowledge and graph

## 1. Three stores, one source of truth

| Store | Holds | Role |
|---|---|---|
| **Ledger** (PostgreSQL) | CRs, events, questions, decisions, facts, approvals, risk assessments, and closed contracts, which later CRs inherit (ADR 0015) | **The truth.** Exact lookups, time limits, history |
| **Graph** (PostgreSQL, typed edges) | Code symbols, tables and columns, CRM properties and segments, plan line items, ERP config, people, teams, domains | Impact and ownership |
| **Documents** (an OKF bundle in Git) | `analysis-…`, `answers-…`, `learnings-…`, plus curated domain pages | What people read. Generated from the ledger, plus human narrative. |

## 2. Data model

These are the tables in `core/db`, managed by Alembic migrations (13 §4). Every table has `org_id`. Rows that belong to a project also have `project_id`.

| Table | Key fields |
|---|---|
| `org`, `project` | `id`, `slug`, `name`, `settings` (time limits, risk thresholds). `org` also has `domains[]` (its departments) and `logo`. One org per deployment for the MVP. |
| `person` | `id`, `org_id`, `login` (from auth), `display_name`, `app_role`, `stakeholder_roles[]`, `domains[]`, `identities` (the person's login in each connected system, and their email), `last_seen_at` |
| `plugin_catalog` | `plugin_id`, `version`, `manifest`, `publisher`, `review_status`, `listed_at` |
| `connection` | One per (`project_id`, `plugin_id`) (ADR 0003). `id`, `org_id`, `project_id`, `plugin_id`, `plugin_version`, `external_id` and `account` (the authorizing user in the system), `config`, `scopes[]`, `manage_url`, `access_token`, `refresh_token`, `expires_at`, `refresh_expires_at` (plaintext for now; sealed before production; null on a credentials connection), `secrets` (a credentials connection's secret fields as a JSON object, such as a database password: plaintext for now, sealed before production, read only by `repos/connections.read_secrets` and never in a response; ADR 0013 §2), `details` (admin-only, non-secret connect facts: server version, warnings, who set the password and when, an uploaded file's name and size, the last failed health check's code and privileges; **`details` is also which route a row used**: null for an OAuth sign-in, set for a credentials connect, and each connect writes every column, so switching routes clears the other's tokens or secrets; the API sends it as `ConnectionOut.via`, ADR 0019 §1), `health` (ok, failed or needs_reconnect), `health_detail`, `checked_at`, `resources` (what was granted; a repo's ref is `owner/name` on GitHub and `<org>/<project>/<repo>` on Azure DevOps, so refs may have more than two parts and core treats them as opaque, ADR 0019 §2), `resources_at`, `scope` (repos, Jira projects, models…), `enabled`, `sync` (status and stats per resource), `created_by`. There is no `project_integration` table. |
| `db_file` | ADR 0013 §10, migration `0015_database`: a SQLite connection's uploaded file, kept off `connection` so it never rides along on a connection read. `connection_id` (PK, cascade), `org_id`, `name`, `size` (at most 20 MB), `sha256`, `content`, `uploaded_by`, `uploaded_at`. |
| `cr` | `id` (`CR-1042`), `project_id`, `title`, `text`, `change_type`, `status` (derived and cached), `card_version`, `fingerprint`, `owner_id`, `idempotency_key`, `created_at`; `external_system`, `external_key` and `external_url` (all set or all null, unique per project) for a CR made from a ticket (ADR 0011). `follows_id` and `follows_version` (both set or both null; ADR 0015, migration `0025_contract_lineage`): the contract version a follow-up changes. |
| `event` | `id`, `cr_id`, `type`, `from_status`, `to_status`, `at`, `actor`, `reason`, `evidence[]`, `data` (what the conversation shows). **Insert only.** |
| `card_slot` | `cr_id`, `slot`, `state` (filled, missing or vague), `value`, `label`, `confidence`, `sources[]` |
| `question` | `id`, `cr_id`, `seq` (shown as D1, D2…), `key`, `scope`, `text`, `detector`, `options` (each with its engine `rules` and computed `consequence`), `why`, `blocking`, `authority_role`, `routed_to[]`, `routing_reason`, `status`, `asked_at`, `decision_id`, `given_against` |
| `answer` | `id`, `question_id`, `person_id`, `option_id` or `other_text`, `at`. A changed answer is a new row. No channel or device is stored (ADR 0004). |
| `decision` | `id` (`D-0142`), `org_id`, `key`, `scope`, `value`, `authority_role`, `decided_by`, `decided_at`, `valid_from`, `valid_until`, `superseded_by`, `given_against`, `status` (confirmed, disputed, stated, superseded, or `retired`: an admin retired it, ADR 0017, so it's never reused but stays in force on the CRs holding it), `rules` (the engine parameters the chosen option carried) |
| `decision_event` | ADR 0017, migration `0024_decision_event`: `id`, `org_id`, `decision_id`, `type` (`retired`), `actor`, `reason`, `data` (`{superseded_by}`), `at`. **Insert only.** The audit of an admin's retire or supersede; `event` can't hold it, since its `cr_id` is required |
| `example` | `project_id`, `id` (`DL-4471`), `kind` (normal, boundary or exception), `title`, `inputs` (one engine scenario), `readings` (named rule sets, A–D for CR-1042), `source`. `cr_id` (nullable; ADR 0012 §4). **Seeded projects** (`make seed`, ADR 0004) write project-wide rows (`cr_id` null); the only other writer is a person's Keep, a row with `kind` `kept` for one CR, which the engine paths skip. PROTOLAB's generated and read records live on the `simulation` (ADR 0012). |
| `node` | `id`, `project_id`, `connection_id`, `kind` (symbol, file, table, column, crm_property, segment, model, module, line_item, list, action, issue, component, erp_rule…), `system`, `object`, `ref`, `name`, `domain`, `attrs`, `source_version`, `observed_at`. Code nodes also have `symbol_kind`, `path`, `start_line`, `end_line`, `signature`, `docstring`, `language` and `is_test`; a file's `attrs` hold the raw risk counts (`churn_365d`, `fix_commits_365d`, `owner_teams`, `test_files`) and a symbol's `call_sites`, where an absent key means unmeasured (ADR 0005 §2, §6). No source body is stored here. A planning model's line item keeps its formula in `attrs.formula` (ADR 0006 §3). A database `table` node (`object` = `ref` = `<schema>.<table>`; migration `0015_database`) keeps its columns in `attrs` (types, keys, foreign keys, comments, code `values`) with at most 5 sample rows, as read, for admins only; columns aren't nodes, and samples never reach a model (ADR 0013 §6, §7). |
| `edge` | `project_id`, `src`, `dst`, `kind` (calls, reads, writes, feeds, imports_into, owns, tagged, decided_by, implements, contains, imports), `attrs`, `source_version`, `observed_at` |
| `code_author` | Org-scoped (ADR 0005 §6): `id`, `org_id`, `identity_key` (a hash of the org and the normalised email; no raw email), `display_name`, `status` (unknown, member, external_accountable, external_not_accountable), `person_id`, `decided_by`, `decided_at`, `decision_id` |
| `fact` | `id`, `node_id`, `predicate`, `value`, `label` (observed, stated, inferred or confirmed), `source_system`, `source_ref`, `source_version`, `observed_at`, `extracted_by`, `confirmed_by`, `state` (fresh or needs_reverify) |
| `snapshot` | `id`, `project_id`, `system`, `object`, `gcs_uri`, `sha256`, `taken_at` |
| `notice_state` | ADR 0015 §13, migration `0027_notice_state`: `person_id`, `event_id`, `org_id`, `seen_at`, `dismissed_at`; primary key `(person_id, event_id)`, an index on `event_id`, cascades from person, event and org. The follow-up notices themselves are derived from the parent's `followed_up` and `contract_replaced` events (the notice's ID is the event's); this holds only who has seen or dismissed one. |
| `exploration` | Per CR and run (ADR 0007 §4, migration `0006`): `id`, `org_id`, `cr_id`, `started_at`, `ended_at`, `outcome`, `error_kind`, `systems` (each repo's state, commit and error), `impact` (the impact snapshot per repo, with no source text), `agent_run_id`, `notes` (LOGIQ's reading of each function), `baselines` (the closed contracts it overlapped at the time; ADR 0015), `link` (jsonb, ADR 0016 §4, migration `0026_exploration_link`: LOGIQ's Linker's checked link, `{input_hash, commits, agent_run_id, systems, state, at, query_terms, plan}`; `systems[]` each `{kind, object, label, version, tier, areas[{n, label, refs, resolved, why}], terms, terms_dropped, refs_dropped}`, `kind` `code` or `planning` with `resolved` the line items a planning area's entries name; `commits` each repo's commit and each planning model's version; `plan` (ADR 0016 §7 P3) the planning ranking made at explore time, `{chosen_by: areas, text, meaning or none, variant: A, B or null, models[], items[]}`, null with no planning model). The latest `ok` row is the CR's snapshot. |
| `suggestion` | Per project (ADR 0009 §5): `id`, `org_id`, `project_id`, `text`, `change_type`, `why`, `cites` (the node refs and the names shown), `snapshot` (each resource's commit or revision when generated), `agent_run_id`, `created_at`, `used_at`, `dismissed_at`. Replaced on each run, except used rows (kept for `cr.from_suggestion_id`) and dismissed ones (kept so they don't return). `agent_run.cr_id` is nullable and `agent_run.project_id` is added, for a run with no CR. |
| `risk_assessment` | `cr_id`, `fingerprint`, `phase` (provisional or final), `impact`, `likelihood`, `level`, `drivers`, `floors`, `unmeasured[]`, `duration_estimate`, `at` |
| `simulation` | Per CR and run (ADR 0012 §7, migration `0011_simulation`): `id` (`SIM-0001`), `org_id`, `cr_id`, `fingerprint`, `basis` (the fingerprint without kept rows), `started_at`, `ended_at`, `outcome` (ok, schema_invalid or error), `error_kind`, `frame`, `records` and `record_source` (`generated` or `connection:<id>`), `runs` (each: the model alias, the logic per system with its code hash, outputs per cell, failures), `cells` (agreement and canonical outputs), `canonical`, `guessed`, `agent_run_ids[]`, `refusals` (jsonb, migration `0017_simulation_refusals`: the frame's last problems when it was refused twice, `frame_invalid`; at most 20 lines; admins only through the API). `baselines` (the closed contracts whose scenarios it inherited; ADR 0015). Several rows per fingerprint; never part of it. **Proposed (ADR 0012 §12.10, migration `0018_simulation_evaluation`):** `cases` (Run 2's own cases), `evaluation` (the evaluator's scores and reasons, both orders) and `picks` (per system: the run, the verdict, the scores); `canonical` stays for older rows. **`interim`** (jsonb, ADR 0012 §12.15, migration `0030_simulation_interim`): the provisional view written once both runs and Run 2's cases are in and before the evaluator's calls, `{frame, records, record_source, runs, cells, picks, cases, baselines}`, with those calls' `agent_run_ids`; read only through `core.cr.sim_phase` (Simulate's view and the Timeline's call) while the row is open; cleared at the finish, whatever the outcome; null otherwise. Several rows per fingerprint; never part of it. |
| `contract` | ADR 0012 §7, migration `0011_simulation`: PK (`cr_id`, `version`), `org_id`, `fingerprint` (unique per CR among versions not superseded, a partial unique index), `simulation_id` (ON DELETE RESTRICT), `code_hash` (the canonical run's), `proposed` (new structure per system, with its hash), `drafts` (per system: kind, changes, assertions), `behaviour` (statement, outputs per scenario), `params` (each with its source), `decisions` (the capture), `signers[]`, `consulted[]`, `status` (in_sign_off, signed or superseded), `conformance` (the cells, plus each re-derivation's commit and runs), `conformance_at`, `created_at`, `signed_at`. The scenarios, conformance results and configuration drafts are held in it, not in tables of their own; signatures are `contract_signed` events, with no `approval` table. `inherits` (ADR 0015): the earlier versions and systems it inherited, with each inherited scenario marked same or changed; on its close, they're replaced. |
| `monitor_result` | *Later* (ADR 0012): `contract_id`, `metric`, `value`, `expected_range`, `status`, `at` |
| `notification` | `id`, `person_id`, `cr_id`, `kind`, `level`, `channel`, `sent_at`, `read_at`, `escalated_at` |
| `doc` | `path`, `okf_type`, `status`, `generated_by`, `verified_by`, `stale_after`, `git_sha` |
| `chunk` | `id`, `project_id`, `node_id` (set for an embedded graph node such as a line item, cascade; ADR 0006 §6), `doc_path` or `source_ref`, `text`, `text_hash`, `embedding vector(3072)`, `tsv tsvector`, `acl[]`, `valid_from`, `valid_until`, `created_at`. Built so far (migration 0007): `id`, `project_id`, `node_id`, `text`, `text_hash`, `embedding`, `created_at` |
| `agent_run` | `id`, `cr_id`, `agent`, `version`, `model`, `prompt_hash`, `tokens_in`, `tokens_out`, `cost_microusd`, `trace_id`, `started_at`, `ended_at`, `outcome` (ok, schema_invalid or error), `error_kind`. **Migration `0028_agent_run_timing` (25 Nov, the Timeline):** `purpose` (what the call was for: `read`, `title`, `link`, `explore`, `match`, `suggest`; PROTOLAB's `frame`, `cases`, `logic`, `evaluate`; null on older rows), `run` (PROTOLAB's run, 1 or 2), `tries` (the Router's tries, from `llm.Meter`; a failed call's too), `refusals` (replies our checks refused and asked again inside the run), `timed` (false where `ended_at` is the job's end, not the call's: PROTOLAB before 0.7.0 and the Explorer's rows stamped inside the explore's finish, backfilled; `ended_at` is never rewritten). No prompt or reply text, only `prompt_hash`. **Migration `0029_agent_run_refused`:** `refused` (jsonb, null on older rows): why each refused reply was refused, the last one's too, as our checks or the schema worded it; it can quote the reply, so only the Timeline's call (admins) reads it, never a log. |

**Indexes:**
- `edge(src, kind)` and `edge(dst, kind)`, for recursive impact queries;
- none on `chunk.embedding` yet: pgvector's HNSW and IVFFlat stop at 2,000 dimensions, and an exact scan is right at this size (`halfvec(3072)` or a cut to 1,536 if one is needed);
- GIN on `chunk.tsv`;
- `decision(org_id, key)`.

## 3. Provenance and labels

**Every fact, node, edge and document records:**
- the source system and source reference;
- the **source version** (commit SHA, export hash, schema hash, `updatedAt`);
- when it was observed;
- who extracted it (agent and version);
- its label;
- who confirmed it, if anyone.

**What the labels mean:**

| Label | Means |
|---|---|
| *observed* | Read from a system |
| *stated* | Said by a person |
| *inferred* | Concluded by a model |
| *confirmed* | Accepted by the authority role |

**Only *confirmed* statements reach the curated knowledge pages.**

## 4. Documents in OKF

**OKF (Open Knowledge Format)** is Google Cloud's spec, Apache-2.0, version 0.2. Knowledge is stored as markdown files with YAML frontmatter:
- provenance: `sources`;
- trust: `generated`, `verified`;
- lifecycle: `status` (draft, stable or deprecated) and `stale_after`.

**Pin version 0.2** and match the field shapes in its SPEC.md exactly.

**Layout:** one bundle per org, kept in Git.

```
kb/
  index.md · log.md
  domains/compensation/commission-basis.md    ← curated; learnings land here
  domains/compensation/glossary.md
  systems/anaplan/comp-plan.md
  projects/comp-fy27/business/
    analysis-CR-1042.md                       ← generated; status: draft; indexed as history
    answers-CR-1042.md                        ← generated from the question ledger, with timestamps
    learnings-CR-1042.md                      ← proposed after Verified; merged by PR
```

```yaml
---
type: learning
title: Commission basis, policy at close and accelerator (CR-1042)
status: stable
stale_after: 2027-06-30
sources: [jira:CR-1042, decision:D-0142, decision:D-0177, git:comp-sync@b77d0e1]
generated: {by: "PACTIQ 0.4.1", at: 2026-11-26T14:02:00Z}
verified: [{by: "role:comp-owner", at: 2026-11-26T15:10:00Z}]
---
```

**How documents are maintained:**
- **Docs are generated, never hand-edited for facts.** The narrative sections can be edited.
- **Learnings merge by PR** to the section's owner, with outdated statements struck through and linked to the new decision.
- **The ledger can re-render the docs in any format,** so if the OKF spec changes, we regenerate rather than migrate.

## 5. Retrieval

| Question | How it's answered |
|---|---|
| "Has anyone already decided X for this scope, and is it still valid?" | **Exact lookup** in the ledger (SQL), not RAG |
| "What does this change touch, and who owns it?" | **Text finds the change, then the graph maps its impact** (ADR 0005 §4). BM25 over the clone's file text (SQLite FTS5: `text.db` per commit in the code-index bucket, read through the worker's cache, so a reader gets the commit it names; ADR 0018), test files left out, picks the top 10 files; BM25 over the function bodies inside them ranks the functions. From the chosen functions, the typed edges list callers, callees and the containing class. Each result says why it was picked. The graph is not part of the ranking. |
| "What did we write about credits on amended deals?" | **Hybrid text search**: pgvector plus full-text search, merged with reciprocal rank fusion. Filtered by the person's access and by validity (`valid_until`). |
| "Which line items of a planning model does this change touch?" | **Text first, then the formula references** (ADR 0006 §6). BM25 over each in-scope line item's module, name, notes and formula (FTS5, in memory), and embeddings in `chunk` (cosine, floored at 0.64): the models are chosen by text alone (by meaning only when text hits nothing), and the line items within them are fused by reciprocal rank. Kept on a held-out labelled set (ADR 0006 §6). From the chosen line items, `reads` edges list what each reads and what reads it, two hops. **With LOGIQ's Linker** (ADR 0016 §7): a checked planning area picks the models, and within them text, the Linker's list and the floored cosine list are fused by RRF into the top 20; the models go by their share of those 20, never by the Linker's order (a valid reply with no planning area goes to the pre-registered variant). The ranking is stored as `exploration.link.plan`, and PROTOLAB, the Explorer's premise check and Impact (`ImpactOut.planning`, since 25 Nov) read it by ref (`plan.by_ref`); Impact adds code's counts from the `reads` edges (direct and transitive readers, depth ≤ 10, as `plan_facts`). **As built:** the model maps aren't sent until LOGIQ 0.8.0 (`explore_plan.SEND_MODEL_MAPS`), so the stored ranking is today's split. |
| "Which closed contracts does this change touch?" | **Exact lookup** (ADR 0015): the CR's chosen refs against each closed contract's covered refs, per system, in the project. Not RAG |
| "What does this code or formula actually do?" | **The source itself**, read only for the impact slice |
| "What did INCEPTIQ store, and can it be trusted?" (admins) | **The Knowledge base** (ADR 0017, 11 §7): `ILIKE` over names, refs, paths, signatures and formulas, plus exact ref lookup, in Postgres; one-hop links over the `edge` indexes; each source's stored sync status and index checks. No model call |

**How results are used:**
- **Results cite their source**, and agents must quote the citation.
- **Superseded content is never returned as current** (E8).
- **What we don't use, and why:**
  - **Vertex AI RAG Engine**, for the core: it has no per-document access control (only VPC-SC and CMEK) and no document history.
  - **Agent Engine (now "Agent Runtime") Memory Bank:** it stores memories per user, not facts shared across an org.

## 6. Freshness and invalidation

| Source | Signal | Granularity |
|---|---|---|
| GitHub | MVP: once per CR, when the scope is saved and on "Sync now": a fresh blobless clone in a temporary directory (ADR 0018 phase 2), a checkout of the default branch's head, then a full re-index. An unchanged SHA does nothing (ADR 0005 §5) while the bucket still holds its `text.db`; one expired after 30 days or purged rebuilds (ADR 0018). The push webhook follows the GCP deploy. | Per commit |
| Jira | MVP: polled every 30 s, the in-scope projects' issues updated since the last read (ADR 0011 §3). Webhooks follow the GCP deploy. | Per issue |
| HubSpot | Record webhooks, plus a nightly diff of property and list definitions | Daily, for definitions |
| Microsoft 365 | Graph delta queries | Per file |
| Databases | The schema when the scope is saved, on "Sync now" and on reconnect; no cron. Rows are read fresh per simulation (ADR 0013 §6, §8); a column gone since the sync fails the read as `schema_changed`, which asks for Sync now. | Per table |
| Anaplan | Once per CR, when the scope is saved and on "Sync now": an unchanged `lastModified` does nothing (ADR 0006 §5). The nightly line-item diff is later. | Per model |
| ERP | Nightly config extract | Daily |

**Maintenance (ADR 0017, admins):** **Re-index** is Sync now with `reindex`, which clears the stored `sha` and `indexer` so an unchanged commit or revision loads again. **Purge** deletes the graph entries (nodes, and by cascade their edges and chunks) of resources out of the scope or no longer readable, and then the stored index of those out of scope (there are no clones: ADR 0018 phase 2).

**Invalidation**
- When a source version changes, everything that depends on it is marked `needs_reverify`.
- The marking follows edges, so a changed function flags the facts and decisions built on it.
- Nothing is deleted.

**Exploration shrinks over time**
- A new CR's exploration plan first asks the graph which entities in the impact set already have fresh, confirmed facts.
- Only stale or unknown entities are explored.
- The metrics are exploration tokens per CR, and the share of questions answered from the knowledge base (E10, E3).

**Guarding against locking in a wrong answer:**
- decisions expire or need reconfirming;
- contradictions are surfaced;
- learned policies only change with a person's approval.

## 7. Limitations of per-requirement docs, and the fixes

| Limitation | Fix |
|---|---|
| Docs as the source of truth drift | The ledger is the truth, and the docs are rendered from it |
| Answers age | `given_against` source versions, which trigger *reconfirm* when they change |
| A rep's answer gets treated like the authority's decision | An authority role per key |
| Thousands of analysis docs crowd out retrieval | `analysis-*` is indexed as history and ranked low |
| Two changes merge into the same section at once | PRs to the section owner, with strike-through and links |
| Model guesses become "knowledge" | Labels; only *confirmed* statements are curated |
| Sensitive content (margins, commissions, people's answers) | Access control in the query, PII redaction, retention rules |
| Learning across customers | One knowledge base per org; nothing is shared across orgs |
| Similar isn't the same | Exact lookup first; RAG only for prose |
| A young format (OKF v0.2) | Pin the version and re-render when it changes |
