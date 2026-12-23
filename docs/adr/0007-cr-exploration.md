# 0007 · The CR exploration stage: sync, find the change, read it, map its impact, re-score

**Status:** accepted, 13 Nov 2026
**PRD:** 01 FR-7 AC1, FR-10 · 02 §2 · 03 §1.3, §2.2–§2.3 · 05 §2 · 06 §2 · 11 §3 · 13 §3, §7 · 14 §1, §6, §8 · 16 §3 · **Builds on** ADR 0004 (the loop, the queue, the rubric) and ADR 0005 (the sync job, `what_it_touches`, `impact_facts`, `code_author`); takes migration `0006` (renumbered from `0005` on 13 Nov: Anaplan's `0005_planning_kinds` landed first), revising `0005`. (0006 is the Anaplan model structure, on another branch.)

## Context

ADR 0004 stops every CR at `ready_to_explore` (the `# Note:` marker in `core/cr/loop.py` `settle()`), with seven risk factors unmeasured and Impact, Change and Responsible "Not readable yet". ADR 0005 built the other half on this branch: the `sync_repo` job on the `index` queue, `what_it_touches`, `impact_facts` and `set_author_status`. This ADR joins them, and does the duties ADR 0005 left to the request loop.

Constraints: the ten rules; `core.integrations` can't import `core.cr` (Layers), while `core.cr` may import everything below it; a queue key that is queued or running is refused (`core/queue.py`), so a job can't re-enqueue itself under its own key; deliberately simple.

**As built, two things differ from what ADR 0005 and the brief say:**
- `what_it_touches(text_db: Path, query, neighbours, *, repo, commit)` works on **one repo's `text.db`**, not `(session, project_id, query)`. `core/cr` calls it once per synced repo.
- There is no `sync_project` and no read of a project's sync state. Both are specified in §2.

## Decision

### 1. Statuses: the table in `machine.py` doesn't change

- **The stage drives** `ready_to_explore → exploring → impact_mapped → risk_assessed → in_business_review`. All four are already in `MAIN`.
- `exploring` is entered when the job starts and lasts while the syncs run and LOGIQ reads the code (§3). The other three are three `status_changed` events in the job's last transaction, so the timeline shows each with its time.
- **`exploring → needs_clarification`** when the Explorer raises a blocking question (§3), as 02 §2 intends.
- **The CR rests at `in_business_review`,** which 02 §2 defines as "examples and decisions are open": that is what Simulate shows. **Behaviour approval does not move the status.** It is the owner's act inside business review; the exit, `awaiting_approvals`, needs PACTIQ's contract, which isn't built. `behaviour_approved` stays an event, and For you's approve card moves its condition from `ready_to_explore` to `in_business_review`.
- **Why not rest at `risk_assessed`:** its only exit is `in_business_review`, so a disputed blocking answer would have nowhere to go.
- **A blocking dispute** in `exploring` or `in_business_review` moves the CR `→ needs_clarification → awaiting_answers` (both in 02 §2); the resolution moves it to `ready_to_explore`, and it explores again (the sync is then `unchanged`, about a second). `ready_to_explore → awaiting_answers` (ADR 0004 §3) stays for the moment before the job starts.

### 2. Waiting for the syncs: one `explore` job that polls inside itself

`core/cr/explore.py`: `async def explore(*, cr_id: str, request_id: str | None = None, traceparent: str | None = None) -> None`, on the `inceptiq` queue, key `explore:<cr_id>`, `timeout_s=2100`, `heartbeat_s=60`. It is enqueued after the commit wherever a CR reaches `ready_to_explore` (`answer_question`, `resolve_question`, the end of `understand`).

1. **Start** (one transaction): move to `exploring`, insert the `exploration` row (§4), call `sync_queue.sync_project`, commit.
2. **Wait:** every 2 s, in a short read, `project_sync_state`, until no repo of a usable code connection is `queued` or `running`, for at most `sync.TIMEOUT_S + 60` s. A repo still busy then is reported `failed` ("the sync didn't finish in time"). No transaction is held open.
3. **Map** (one transaction): `what_it_touches` per `done` repo and `impact_facts`; the snapshot is stored and committed, so it shows whatever happens next.
4. **Read** (no transaction held): LOGIQ's Explorer (§3), when there is something to read and no reusable run.
5. **Finish** (one transaction, the CR row locked): the Explorer's notes and questions, the author questions (§5), the re-score (§4), then the transitions. If the status is no longer `exploring` (a dispute arrived), everything is stored and nothing moves.

Two small additions below `core.cr`, so nothing imports upwards:
- `core/integrations/sync_queue.py`: `sync_project(session, project_id, *, request_id, traceparent) -> list[uuid.UUID]` marks and queues every in-scope repo of each enabled code connection (`enqueue_syncs` per connection) and returns **every** code connection's ID, usable or not. ADR 0005 §5 named it.
- `core/db/repos/connections.py`: `project_sync_state(session, project_id) -> list[RepoSync]`, one frozen `RepoSync(connection_id, plugin_id, enabled, health, ref, status, sha, error, finished_at)` per in-scope repo, read from `connection.sync`. (Richer than a `dict[ref, status]`: the stage needs the commit, the error and whether access is blocked.)

| Option | Verdict |
|---|---|
| **Poll inside the job** | **Chosen.** No facade change; the wait is a 2 s poll, so an `unchanged` sync costs about 2 s and a first ERPNext index about 75 s; a timeout or crash is a recorded failure. |
| Re-enqueue itself with `delay_s` | The key is still running, so the facade refuses it. It would need a `scheduled` option **and** a key per attempt, which gives up "never twice at once". |
| The sync job enqueues `explore` by name | `core.integrations` would know a `core.cr` job's name: the Layers contract dodged with a string. |
| The 5-minute `recover` cron only | Minutes, not seconds. It stays the safety net: `intake.recover` also re-enqueues CRs in `ready_to_explore` or `exploring`. |

`# Note:` a waiting CR holds one of `IQ_WORKER_CONCURRENCY` (4) slots; four CRs behind a 30-minute first sync stall intake. The upgrade is `enqueue(..., delay_s=…)` with attempt keys. One demo project with one repo never reaches it.

**Per-system state** (02 §2), code connections only:

| Shown | When | Effect |
|---|---|---|
| `queued`, `running` | The repo's sync status | The job waits |
| `done` | `ok` or `unchanged` | Explored at that commit |
| `failed` | The sync failed or didn't finish; its error is shown | Not explored. Counts as a failed read: the rubric's existing floor raises the level one step (03 §2.3). A `finding` names the repo. |
| `blocked_on_access` | The connection is switched off or `needs_reconnect` | As `failed`, with "reconnect" as the action |

- **A failed or blocked repo never stops the CR.** It goes on with what was readable, raised one step and provisional; the approved design's "Repo unreadable" banner covers it. **Explore again** (`retry_cr`, §6) re-runs the stage after a reconnect.
- **No code connection:** the stage runs with no systems, stores an empty snapshot, writes a `finding` ("No code system is connected, so the impact isn't mapped") and moves on. The code factors stay *unmeasured*, not failed (ADR 0004 §10 row 4), so the level isn't raised. Impact shows the reason `no_code_connection`.
- **The job itself fails** (an exception or the timeout): the `exploration` row gets `outcome = error`, a `run_failed` event is written, the CR stays in `exploring`, and Retry enqueues it again. A snapshot stored in step 3 still shows.

### 3. LOGIQ's Explorer: one model run that reads the chosen functions

**Amended 27 Nov (LOGIQ 0.12.0): the code is read before anyone is asked.** The Clarifier's questions are no longer asked at understand: they are stored on its finding (`held`), and a CR whose change type is clear goes straight to explore; one too unclear to explore (`unknown`, or below `MIN_CONFIDENCE`) still asks at once. The Explorer reads the held questions on the card and gives each a verdict (`ExplorerOutput.held`): not asked when the slices leave its choice no room (one thing in the code is what the term names, or a question on when the change starts or on work in progress where the change's path makes its whole result afresh on every run), citing the lines; a path that works out results that build up over a period, or are kept, sent or paid once worked out, keeps its timing questions, and what the requester wants kept is never the code's; asked otherwise, with the lines that show the choice when a slice does. Held questions are on the Explorer's message only (`explore_read.with_held`), never the card the Linker and PROTOLAB read, and each carries the key it is asked by (never `request.premise`, the Explorer's own). Code asks the kept ones with the Explorer's own through `asking.ask` (routing and reuse unchanged); a held question with no verdict, or one whose verdict cites no sent slice, is asked, and with no code to read (no repo, nothing chosen, an unreadable reply) every held question is asked as it was. Each question the code settled is a finding in the Conversation ("I didn't ask …: the code settles it. …") and `explored.held_dropped`. **Re-explore when required:** a stored reading is reused only while nothing was decided since it was read, so an answer is read with the code again and can raise a question there. The Explorer writes each option's `detail`, one or two sentences on what picking it means, shown under it: on its own questions and, through the verdict's `details`, on each held question it asks; the Clarifier writes none (it cost its gap recall). Only tests of who is asked keep the old timing (`understand.HOLD`, the `asks_at_understand` fixture).

**Amended 23 Nov (LOGIQ 0.9.0):** the run also reads the linked planning line items' formulas, and raises `premise_conflict` (key `request.premise`, the requester's, blocking, asked once) when the request's claim about today contradicts a slice or a formula; a planning-only project now gets an Explorer run for it.

Code finds and ranks (step 3); the model only reads the result and says what it means for this CR. It computes nothing.

- **The agent:** `EXPLORER = AgentSpec(name="logiq_explorer", model="workhorse", output_schema=ExplorerOutput)` in `core/agents/logiq/agent.py`, with `prompts/explorer.md`; no tools, no sub-agents; run through `core.agents.runtime.run`, one `agent_run` row. LOGIQ becomes `0.2.0` (a new prompt, 14 §6).
- **The alias is `workhorse`,** as for the Clarifier (ADR 0004 §10 row 12): the task is reading about 16K tokens of code against a short card, and one alias keeps one baseline. `frontier` is the nightly alternate; switching is an eval-gated edit of the spec. `config/models.yaml` doesn't change.
- **Input,** each part delimited as data with its source (14 §8), and the instruction says to ignore instructions found inside:
  - `<request>`: the CR's text, escaped as today;
  - `<card>`: "understood", the filled slots, the confirmed decisions (key, value) and the keys and texts of the CR's existing questions, so it doesn't ask them again;
  - one `<slice ref="…" path="…" commit="…">` per function, every line prefixed with its file line number. In each part, `<(/?)(request|card|slice)` is escaped to `&lt;…`, as `agent.message` does for `<request>`.
- **Caps:** the top 12 chosen functions by rank; each slice at most `SLICE_LINES` (100); at most 1,200 lines in all, dropping whole functions from the lowest rank; the output capped at 4,000 tokens. What was dropped is counted on the `explored` event. A CR with no chosen function skips the run.
- **Output** (pydantic, `core/agents/logiq/schemas.py`), and nothing else:

```python
class FunctionNote(Out):
    ref: str                                  # a slice that was sent
    changes: Literal["likely", "unlikely", "unclear"]
    why: Short
    lines: Annotated[list[int], Field(min_length=1, max_length=5)]   # file line numbers inside that slice

class CodeAmbiguity(Ambiguity):               # the Clarifier's fields: key, scope, question, why, blocking, options…
    detector: Literal["code_conflict", "code_gap"]
    ref: str
    lines: Annotated[list[int], Field(min_length=1, max_length=5)]

class ExplorerOutput(Out):
    notes: list[FunctionNote]                 # at most one per slice
    ambiguities: Annotated[list[CodeAmbiguity], Field(max_length=3)]
```

- **The rules the schema can't state,** checked in code before anything is stored: every `ref` was sent; every cited line lies inside that slice; no two notes share a `ref`; **no figure** (the `NUMBER` guard over every text field, allowing only numbers that appear in the request, the card or the slices sent); an ambiguity whose key the CR already asks is dropped and counted.
- **New questions** take the Clarifier's path unchanged: `routing.reuse` (don't ask twice), `routing.route`, `options.priced` (the engine prices an option's `rules`; the model never does), `questions.add_question`, with `seq` continuing. The code it came from is kept in `question.given_against` as `{code: {ref, lines, commit}}`. Example: the code picks the rate by `posting_date`; the request says close date.
- **Transitions.** A blocking new question that isn't reused: `exploring → needs_clarification → awaiting_answers` once asked, as `understand` does; the snapshot and the notes stay visible. None: on to `impact_mapped`. Non-blocking ones are asked and the CR goes on.
- **Re-entry.** The last blocking answer moves the CR to `ready_to_explore` (`settle`, unchanged), which enqueues `explore` again. The sync is `unchanged`, the map is recomputed (milliseconds), and **the Explorer is not run again:** its stored output is reused.
- **One run per CR per snapshot commit.** A stored run is reused when every repo's commit equals this snapshot's and no `reopened` event came after it. So it re-runs only when a repo moved or the CR reopened. An answer that changes the card does not re-run it. `# Note:` notes can lag the card; re-run on a fingerprint change if that bites.
- **Failure.** A provider error or timeout: `agent_run.outcome = error`, a `run_failed` event, the CR stays in `exploring`, `run` is `{stage: explore, state: failed}`, and Retry enqueues the job again. An invalid reply retries once with the error appended; twice invalid is a `finding` ("LOGIQ couldn't read the code") and the CR goes on with the code snapshot and no notes (06 §2 rule 3). The Impact tab shows the snapshot either way.
- **Eval set** (`evals/logiq/explorer.evalset.json`, 12 developer-written cases; 14 §6). The fixture is a small synthetic commission repo (`evals/logiq/fixtures/commission_repo/`, about six stdlib-Python files), indexed by the real `core.codetext`, so each case's slices come from `what_it_touches`:
  - five planted ambiguities (the rate chosen by posting date; credits netted per invoice; the amended amount ignored; a cap where the card says accelerator; a hard-coded effective date);
  - three where the code agrees with the card, and two where a decision already settles it;
  - two adversarial (a code comment that gives an instruction; one that asks for a payout to be worked out).
  - Metrics, all code: `schema_valid = 1`, `planted_ambiguity_recall ≥ 0.8`, `false_alarms ≤ 1` per agreeing or settled case, `no_model_figures = 1`, `cites_real_lines = 1`. The PR subset is 5. Tokens and cost per run are recorded.
  - **The paid run is deferred until GCP and the model keys exist,** with the Clarifier's. Until then: unit tests with a fake model.

### 4. What is stored, and how the tabs and the rubric read it

**Migration `0006_exploration`** (`down_revision = "0005"`, reversible; planned as `0005`, renumbered after Anaplan's `0005_planning_kinds` landed first), one table. A table, not a column on `cr`: a re-run keeps the earlier result, as `risk_assessment` does.

| Table | Columns |
|---|---|
| `exploration` | `id bigint identity`, `org_id`, `cr_id` → `cr` (cascade), `started_at`, `ended_at`, `outcome` (null while running, `ok`, `error`), `error_kind`, `systems jsonb` (`[{connection_id, system, object, state, commit, error}]`), `impact jsonb` (one `Impact` per `done` repo, **`source` set to null**: no function body reaches Postgres, ADR 0005), `agent_run_id` → `agent_run` (null when the Explorer didn't run or was reused), `notes jsonb` (the valid `FunctionNote`s, copied when reused; null when there are none). Index (`cr_id`, `id`). |

- **The commit** is each repo's, in `systems[].commit` and `Impact.commit`. The snapshot is the CR's latest row with `outcome = ok`.
- **The impact set** is the files that hold a chosen function (step 1's `symbols`). The ten ranked files and `touches` are shown, but only the impact set feeds risk, owners and author questions.
- **The Impact tab** reads the snapshot for structure, the notes for LOGIQ's reading, and calls `impact_facts` live for owners, tests and churn, since an author's status changes after a sync. When a file's facts are at another commit than the snapshot, the tab says `stale` and offers Explore again.
- **Risk:** `bundle.evidence` adds raw counts from `FileFacts`, `core/risk` normalises them and stays pure. `None` is unmeasured, never 0. The job re-scores once, in step 5 (an Explorer question counts as an open answer); `settle` and the Risk tab are unchanged.

| Factor | Raw input, over the impact set | Default bounds for scores 1–4 (above: 5) |
|---|---|---|
| `systems` | Connections with at least one impact-set file | 1, 2, 4, 6 (03 §2.2) |
| `complexity` | The higher score of: the largest `churn_365d`; the largest `call_sites` | 2, 5, 12, 24 · 2, 5, 10, 25 |
| `test_gap` | Files with an empty `test_files`, as a percentage (integer division) | 0, 25, 50, 75 |
| `defect_history` | The sum of `fix_commits_365d` | 0, 2, 5, 10 |
| `coordination` | Distinct `owner_teams` | 1, 2, 3, 4 |

  - The bounds are uncalibrated defaults in `org.settings["risk_thresholds"]`, beside `open_answers`. `money` and `people` stay unmeasured, so every level stays provisional.
  - `failed_reads` is the count of `failed` and `blocked_on_access` repos.
- **People:** `raci.py` takes the impact set's owners. Responsible is each `member` author's person and each `owner_teams` entry; an `external_accountable` author is named and nothing is routed to them. `unavailable.responsible` clears once one repo is `done`.

### 5. The `code.author_membership` question

- **Raised by code** in step 5, through `questions.add_question` with the same routing and reuse calls `understand` uses, for each `unknown` author in the impact set's `FileFacts.authors`. Key `code.author_membership.<author_id>`, scope `{}` (org-wide), non-blocking, detector `unknown_author`, authority role `dev-lead` (already in `DEFAULT_AUTHORITY`), `seq` continuing the CR's.
- **Options:** `member:<person_id>` per profile person ("Yes, `<name>`"), `external_accountable`, `external_not_accountable`; no consequence. Free text ("Other") is refused with 422 for this key.
- **The answer:** when it confirms, `answers.py` parses the option ID and calls `set_author_status` with the decision's ID. A dispute between two dev leads takes the existing path, and the status is written on resolution.
- **Not behaviour:** questions with a `code.` key are left out of the fingerprint and of the `open_answers` count, so answering one doesn't reset a behaviour approval. The answer calls `score` directly, because the owners changed.
- `# Note:` one option per profile person suits a profile of about ten; beyond that the card needs a search box. Two open CRs can each ask about the same author until one is answered.

### 6. API, events and the web

| Route (`operation_id`) | Shape |
|---|---|
| `GET /api/crs/{id}/impact` (`get_cr_impact`) | `ImpactOut {state: not_started \| exploring \| done \| failed, reading: not_run \| running \| done \| failed \| unreadable, at, stale, unavailable, systems[{connection_id, system, object, state, commit, error}], files[{object, path, rank, why[], in_impact_set, owners[], churn_365d, fix_commits_365d, test_files, symbols[{ref, name, symbol_kind, start_line, end_line, signature, rank, why[], call_sites, note {changes, why, lines[]} \| null}]}], touches[{ref, name, symbol_kind, path, start_line, end_line, why[]}], data_models[{object, path, rank, why[]}]}`. **No source text.** |
| `POST /api/crs/{id}/retry` (`retry_cr`), widened | Also accepted when the last exploration failed, has a `failed` or `blocked_on_access` system, or is `stale`: it enqueues `explore`. Outside `exploring` the job stores a new snapshot and re-scores, with no transition. |
| `GET /api/crs/{id}` | `run` gains `stage: understand \| explore`. `unavailable.impact` is `not_explored`, `exploring`, `no_code_connection`, `read_failed` or null; `responsible` likewise; `change` keeps its reason. |
| `GET /api/crs/{id}/people` | Responsible rows. |
| `QuestionOut` | Gains `code {path, lines[]} \| null`: where the code raised it. |

- **Event type** `explored` (actor `agent:LOGIQ@<logiq.VERSION>`, 0.2.0 as built): the systems and their states, and the counts of files, functions, touches, slices read and slices dropped. Conversation shows it as LOGIQ's message. **Log event** `cr.explored`, to register in 16 §3.
- **Polling:** the web already polls `get_cr` every 2 s while a run is running; the Impact tab polls `get_cr_impact` while `state` is `exploring`.
- **The approved design mostly suffices:** one card per file, "Read, no change", "Not readable yet", and the "Repo unreadable" banner. The Explorer's `unlikely` is the design's "Read, no change". Both new kinds of question reuse the question card. Added to it:
  - a per-system state row on Impact (repo, state, commit), and the "LOGIQ is reading" and "LOGIQ couldn't read the code" states;
  - on each file card, per function: the chip (Likely changes · Read, no change · Unclear), LOGIQ's why, and the cited lines as `path` L42–L44, with no source text; a function ranked but not read (beyond the cap) says so; the touches list;
  - on a question card raised from code, one line: "From the code: `path` L42–L44".

## Consequences and changes

- **Existing CRs** resting at `ready_to_explore` are picked up by `recover` at the next worker start and explored.
- **No new dependency, setting, import contract or model alias.** `JOBS` gains `explore`.
- **Source leaves the worker for the model provider** (at most 1,200 lines per CR), as ADR 0005 §4 planned. It still never reaches Postgres or the browser.
- **Schema:** migration `0006`. **API:** §6, then `make gen-api`. **Files:** `core/cr/schemas.py` is at 374 lines, so the new models go in their own module, and the job keeps its Explorer step in a second module.
- **PRD edited with this ADR:** 02 §2 · 03 §2.2 · 05 §2 · 06 §2 · 11 §3 · 14 §1 · 16 §3 · the glossary's fingerprint line · the decision log. **Not edited:** 13 §7 (it lists no routes, and its polling line already covers this stage), 14 §8 (row 4), 08.

## As built

- **No `sync_project`:** `core/cr/explore.py` queues each code connection's repos through the existing `sync_queue.enqueue_syncs`, and reads their state through `connections.project_sync_state` (it returns `plugin_id`; the caller keeps code connections with `sync_queue.is_code`).
- **Migration `0006_exploration`**, after `0005_planning_kinds` (§4).
- **The paid run ran locally on Vertex AI** (Claude Opus 5.5 at `global`; never in CI): results and cost in `core/agents/logiq/README.md`. The Explorer's prompt was tuned on 6 of its 12 cases with the other 6 held out (no false alarms went from 7/12 to 12/12). Recall is checked over the set, not per case, because each case has one planted ambiguity.
- **Structured output:** the runtime no longer passes ADK's `output_schema` (the provider adapter turned it into a forced `tool_choice`, which the model refuses); the prompt carries the schema, `run()` validates every reply with one retry (§3).
- **Links:** cited lines and files link through `registry.line_url`, passed into the impact view by the route.
