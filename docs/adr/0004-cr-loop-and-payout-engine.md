# 0004 · The change-request loop and the payout engine

**Status:** accepted, 13 Nov 2026
**PRD:** 01 FR-3, FR-4, FR-5, FR-6, FR-9 AC1–AC2, FR-10, FR-11, FR-18 · 02 · 03 §1–§2 · 05 §2 · 06 §1–§3 · 07 §1–§2 · 13 · 14 · **Builds on** ADR 0002 (and builds its step 6, the queue) and 0003; takes migration `0003`.

## Context

Decided: the CR backend first, then the payout engine, in one slice; LOGIQ runs for real through `core/llm` by alias, with no code graph; the API serves the approved screens (screens 4, 5 and 6); the engine API covers FR-3 AC3 and FR-9 AC1–AC2 only; deliberately simple, no production hardening.

Constraints: the ten rules; `core/engine`, `core/risk`, `core/lifecycle` and `core/knowledge` are empty; the queue isn't built (ADR 0002 step 6; this slice builds it), there is no code graph (steps 7–8; the indexer bench in `evals/indexers/` is another session's work) and no transaction source (HubSpot, ERP and Anaplan data aren't connected). The import contract makes `core.lifecycle`, `core.risk` and `core.knowledge` independent siblings, so none may import another.

## Decision

### 1. Packages

| Package | Holds | Imports |
|---|---|---|
| `core/engine` | `schemas.py`, `payout.py`: pure functions | stdlib, pydantic |
| `core/lifecycle` | `machine.py`: the transition table, status as a fold over events, the fingerprint. Pure. | stdlib, pydantic |
| `core/risk` | `rubric.py` (level, floors), `routing.py` (who answers), `raci.py` (People). Pure. | stdlib, pydantic |
| `core/knowledge` | `ledger.py`: questions, answers, decisions and the don't-ask-twice lookup, over the repositories | `core.db` |
| `core/agents/logiq` | `agent.py` (an `AgentSpec`), `schemas.py`, `prompts/clarifier.md`, `README.md`. No ADK import. | `core.agents.runtime` |
| **`core/cr`** (new) | The loop: `intake.py` (the understand stage), `answers.py` (answer → decision → fingerprint → re-score → transition), `views.py` (the read models for each tab) | everything below |
| `core/redis.py`, `core/queue.py` (new facades) | The only importers of `redis` and `saq`. `enqueue(job, *, key, **kwargs) -> bool` and `worker(functions)`, as ADR 0002 §7 fixed them | `redis`, `saq` |
| `core/worker` | The saq worker: its job list is `[intake.understand]` | `core.queue`, `core.cr` |
| `core/api` | `crs.py`, `questions.py`, `simulate.py` | `core.cr`, `core.engine` |

`core/cr` exists because the three domain packages can't call each other and `core.agents` sits above them: something must sit above all four. The alternative, loosening the siblings, lets risk code write lifecycle events.

### 2. Tables: migration `0003`, revising `0002_project_connections`

Every table has `org_id`; text IDs are prefixed; times are `timestamptz`; money is integer cents.

| Table | Columns |
|---|---|
| `cr` | `id` (`CR-1044`, from a sequence starting at 1044; seeded IDs are inserted as given and a taken ID takes the next value), `project_id`, `title`, `text`, `change_type` (null until LOGIQ proposes), `status` (cached from events), `card_version int`, `fingerprint`, `owner_id` → `person`, `idempotency_key` (unique per project, nullable), `created_at` |
| `event` | `id bigint identity`, `cr_id`, `type` (`status_changed`, `message`, `finding`, `run_failed`, `reminded`, `reroute_suggested`), `from_status`, `to_status`, `at`, `actor`, `reason`, `evidence text[]`, `data jsonb` (what Conversation shows). **Insert only:** a trigger raises on UPDATE and DELETE. |
| `card_slot` | PK (`cr_id`, `slot`), `state` (filled, missing, vague), `value`, `label`, `confidence`, `sources jsonb` (quotes from the request text) |
| `question` | `id` (`Q-1044-01`), `cr_id`, `seq` (shown as `D<seq>`), `key`, `scope jsonb`, `text`, `detector`, `why`, `blocking`, `options jsonb` (`[{id, text, rules, consequence}]`, §6), `authority_role`, `routed_to uuid[]`, `routing_reason`, `status`, `asked_at`, `decision_id`, `given_against jsonb` |
| `answer` | `id`, `question_id`, `person_id`, `option_id` or `other_text`, `at`. Insert only by convention: a changed answer is a new row. |
| `decision` | As 05 §2 (`id` `D-0143` from a sequence), plus `rules jsonb` (the engine override the chosen option carried, null for "other"). Index (`org_id`, `key`). |
| `risk_assessment` | `cr_id`, `fingerprint`, `phase`, `impact`, `likelihood`, `level`, `drivers jsonb`, `floors jsonb`, `unmeasured text[]`, `duration_estimate`, `at` |
| `agent_run` | As 05 §2, plus `outcome` (ok, schema_invalid, error) and `error_kind` |
| `example` | PK (`project_id`, `id` such as `DL-4471`), `kind` (normal, boundary, exception), `title`, `inputs jsonb` (one engine `Scenario`), `readings jsonb` (`[{id, title, rules}]`), `source` |

**As built:** `cr` also has `status_at` and `facts` (LOGIQ's cited facts, the risk evidence); `example` has `exercises` (decision keys); `answer` has `card_version`; `decision.cr_id` has no foreign key (seeded decisions name pre-INCEPTIQ CRs); `agent_run.cost_microusd` is an integer; `event` also refuses TRUNCATE; the revision is `0003`.

Not created: `notification` (the bell is a query over open questions), a RACI table (computed on read), `fact`, `snapshot`, `contract` and the graph tables (`node`, `edge` move to `0004`). The glossary seed lives in `org.settings["glossary"]`.

### 3. Lifecycle

- `machine.py` encodes the whole table in 02 §2 as data, side statuses included, so the property tests cover it once.
- **This slice drives** `received → understanding → needs_clarification → awaiting_answers → ready_to_explore`, and `understanding → ready_to_explore` when nothing blocks. A CR stops at `ready_to_explore` with the reason "exploration waits for the code graph". No route reaches a side status yet.
- **A dispute after `ready_to_explore`** moves the CR back to `awaiting_answers` (a transition 02 §2 doesn't list; added by default, 13 Nov), and the owner's resolution moves it on again.
- Each transition is one `event` row and one `cr.status` update in the same transaction. A refused transition raises `TransitionError` (409) and logs `cr.status_changed` with `outcome: denied`.
- **Fingerprint** = sha256 over the CR's current decisions (key, scope, value) and its project's example IDs and inputs, sorted. A change bumps `card_version`, logs `cr.fingerprint_changed` and re-scores risk.
- Code-driven transitions carry the stage's agent as actor (`agent:LOGIQ@0.1.0`, as 02 §7 does); risk rows carry `agent:PACTIQ@0.1.0`, whose rater is code (03 §2.3).

### 4. How LOGIQ runs: a saq job on Redis (ADR 0002 step 6, built here)

- **Facades.** `core/redis.py` builds the client from `REDIS_URL`; `core/queue.py` wraps saq: `enqueue(job, *, key, **kwargs) -> bool` (false when that key is queued or running) and `worker(functions)`, started and stopped in `core/worker`'s lifespan. Nothing else imports `redis` or `saq`.
- **Boot.** `Settings.redis_url` (`REDIS_URL`) is required by the api and the worker, like `DATABASE_URL`: unset or unreachable fails at boot. There is no in-process fallback.
- **Compose.** `redis` (7.x) in, `pubsub` and `PUBSUB_EMULATOR_HOST` out; the `worker` service runs the saq worker instead of a second uvicorn app, and its health check changes with it. CI's integration job gets a Redis service container.
- **The flow.** `POST /api/projects/{pid}/crs` appends `received`, commits, calls `queue.enqueue(intake.understand, key="understand:<cr>", cr_id=…, request_id=…, traceparent=…)` and answers 202. The worker runs the stage in one transaction, so a re-run after a crash starts clean.
- **Failures are ledger facts.** The job has no saq retries (the Router already retries the model) and a 300 s timeout. A provider error or timeout writes `agent_run.outcome = error` and a `run_failed` event; the CR stays in `understanding`, `CrOut.run.state` is `failed`, and For you shows "LOGIQ didn't finish" with **Retry** (`POST /api/crs/{id}/retry`, which enqueues again). A schema failure retries once with the error appended, then moves the CR to `needs_clarification` with a `finding` (06 §2 rule 3, FR-3 AC4).
- **Nothing strands.** saq's sweeper re-queues a job whose worker died. For the gap between the commit and the enqueue, the worker's startup re-enqueues every CR in `received`, or in `understanding` with no finished run; the key makes that safe.
- **Heartbeat, reconcile and two queues** (amended 13 Nov, with ADR 0005 §5). `enqueue(..., heartbeat_s=…)`: a running job reports in every `heartbeat_s / 2`, and a worker's sweep aborts one that stopped (its worker died), which frees its key. The worker's `recover` runs at startup and again every 5 minutes as a saq cron job, on one worker only, so whatever a dead worker left is re-enqueued; it runs both its halves (CRs, then repo syncs) even if one fails. `understand` uses a 60 s heartbeat. `connect` opens two queues on one Redis client, `inceptiq` (this loop, `IQ_WORKER_CONCURRENCY`) and `index` (the code index's syncs, `IQ_INDEX_CONCURRENCY`), each with its own worker in the one worker process; `queue.alive()` and `--check` need both.
- **First check.** ADR 0002 left redis-py 7.x on Python 3.14 unverified: step 0 runs `uv lock` and one enqueue-and-run test before anything builds on it. If it fails, stop and report; don't work around it.
- **Timers stay out.** saq schedules jobs, but 02 §2's limits also need business-day arithmetic, a notification row and a delegate to escalate to, none of which exist. "Remind" stays a manual event; SSE stays polling (§9).

**LOGIQ itself** is one ADK agent, the Clarifier, built by `core/agents/runtime` from an `AgentSpec` (the runtime gains `AgentSpec` and `run(spec, input)`): alias `workhorse`, structured output `ClarifierOutput`, no tools, no sub-agents. It returns the change type (one of 03 §2.1's seven, or `unknown`) with a confidence, "understood" and "can't tell", the slots with a quote from the request for each, four boolean facts each with its quote (`employee_pay`, `commission_expense`, `customer_visible`, `sensitive_attribute`), and the ambiguities: detector, quoted phrase, proposed key and scope, question text, why, blocking, and options, each with an optional `rules` override (§6). The prompt receives the request text (delimited as data), the comp-policy slot template, the glossary and the existing decision keys. **It returns no figures:** `intake.py` computes every option's consequence with the engine afterwards.

### 5. Routing and risk (code)

**Routing** (`routing.py`):
- The authority role is the longest prefix match of the question's key in `org.settings["authority_roles"]`, defaulting to 03 §1.3 (`comp.*` → `comp-owner`, `finance.credits.*` → `finance-head`, `crm.deal.*` → `sales-ops-lead`). `routed_to` is every person holding that role; the reason is stored.
- **No match:** the question goes to the requirement owner, with the reason "no authority role for `<key>`". **Nobody holds the role:** it stays `routed` with nobody asked, and the owner's For you says which role to assign. No one else is substituted.
- At most 5 per person per round, ordered by money at stake (the spread of the options' payouts, from the engine), then blocking.
- **Don't ask twice:** exact key plus overlapping scope. A valid decision → `reused`, shown with who and when, not asked. Expired or superseded → asked, with the history. Otherwise `new`.
- **Answers:** an answer from a holder of the authority role confirms the question and writes the decision. Two holders who differ → `disputed`; the owner resolves. A changed answer supersedes the decision. When every blocking question is confirmed or reused, the CR moves to `ready_to_explore`. "Not mine?" records a `reroute_suggested` event and reroutes nothing (03 §1.7).

**Risk** (`rubric.py`), 03 §2.2–§2.3 as written:
- Impact = the highest **measured** factor; likelihood = the half-up average of the **measured** factors; level from the product; floors only raise. An unmeasured factor is left out and named in `unmeasured[]`, never defaulted.
- **Measured now:** criticality (from the change type and the four cited facts; commission expense is financial reporting, so 5), reversibility (from the change type), open or assumed answers (defaults: 0 → 1, 1–2 → 2, 3–5 → 3, 6–9 → 4, 10+ → 5; thresholds in `org.settings`). Floors: change type, employee pay ≥ Medium with HR/Legal consulted, financial reporting ≥ High with the CFO approving.
- **Stubbed until the code graph and a transaction source exist:** money, people, systems touched, complexity, test gap, defect history, coordination. All unmeasured, so every level in this slice is `provisional`.
- The "unreadable system raises one step" floor is implemented and takes a count of reads that failed; this slice always passes 0 (§10 row 4).
- CR-1042 scores impact 5 × likelihood 3 = 15, High, as the approved screen shows.

**People** (`raci.py`): Accountable is the owner; Consulted are the holders of the questions' authority roles; "By policy" are 03 §3's approvers for the level and floors; every other stakeholder role is "not involved", with its reason. Responsible (code owners) is returned as unavailable.

### 6. The engine

```python
Policy(version: str, effective_from: date, rate_bp: int)
Credit(id: str, amount_cents: int, kind: Literal["applied", "on_account"], tagged_to_deal: bool)
Deal(id, rep_id, booked_on: date, closed_on: date, amount_cents: int,
     amended_on: date | None, amended_amount_cents: int | None, credits: list[Credit])
RepQuarter(quota_cents: int, attained_before_cents: int)
Scenario(deal: Deal, policies: list[Policy], rep_quarter: RepQuarter | None)
Rules(policy_by: Literal["booking", "close"], amount: Literal["original", "amended"],
      credits: Literal["none", "applied", "applied_and_tagged"],
      threshold: Literal["none", "accelerator", "cap"], threshold_bp: int = 10_000, multiplier_bp: int = 15_000)
Payout(policy_version, basis_cents, rate_bp, payout_cents, steps: list[Step], flags: list[str])
def compute(scenario: Scenario, rules: Rules) -> Payout
```

All models are frozen and reject negatives. Steps, each recorded in `steps` (FR-16's "engine computation"):
1. **Policy:** the latest `effective_from` on or before the booking or close date. None → `NoPolicyError`, never a default rate.
2. **Amount:** the amount at close, or the amended amount when there is one.
3. **Basis:** amount minus the credits the rule counts. Below zero → 0 with the flag `credits_exceed_amount`.
4. **Commission:** `half_up(basis × rate_bp, 10_000)`.
5. **Threshold** (needs `rep_quarter`; a threshold rule without one raises): `above = clamp(attained_before + basis − half_up(quota × threshold_bp, 10_000), 0, basis)`. Accelerator adds `half_up(above × rate_bp × (multiplier_bp − 10_000), 10^8)`. Cap pays `half_up((basis − above) × rate_bp, 10_000)`.
6. **Flag:** `amended_after_close` when `amended_on > closed_on`.

`half_up(n, d) = (n + d // 2) // d` on non-negative integers: no float and no `Decimal` in the engine.

**Readings are data, not code:** a reading is (example, title, `Rules`), stored in `example.readings`.

| Reading | Example | `policy_by` | `amount` | `credits` | Payout (cents) |
|---|---|---|---|---|---|
| A | DL-4471 | close | original | none | 2,400,000 |
| B | DL-4471 | close | amended | none | 1,800,000 |
| C | DL-4502 | close | original | applied_and_tagged | 2,000,000 |
| D | DL-4471 | booking | original | none | 1,800,000 |
| Approved (D1–D4) | DL-4471 | close | amended | applied_and_tagged, accelerator 1.5× at 100% | 1,800,000, flagged (R-017 stays under quota in the seed) |

**Callers.** `intake.py` merges each option's `rules` override onto reading A and runs the project's examples: `consequence = {example_id, basis_cents, rate_bp, payout_cents}`. An option with no override, or a project with no examples, gets `consequence: null` and the screen says no figure is available. The API calls `compute` for Simulate: `list_examples` gives the readings A–D and the normal, boundary and exception examples (`example.kind`), and `run_simulation` recomputes any of them under changed `Rules` (`threshold`, `threshold_bp`, `multiplier_bp`), returning `steps` for "how it's computed". PROTOLAB later gets the same function as a tool through `core/agents/tools.py`.

**Property tests** (hypothesis): each step equals a `Decimal` `ROUND_HALF_UP` oracle; the result is a non-negative integer and repeatable; more credit never raises the payout and a higher rate never lowers it; `cap ≤ none ≤ accelerator` for a multiplier ≥ 1; exactly at the threshold the accelerator adds 0; `above + below = basis`. Golden tests: the table above, to the cent.

### 7. API (stable `operation_id`s; `make gen-api`)

| Route (`operation_id`) | Shape |
|---|---|
| `POST /api/projects/{pid}/crs` (`create_cr`), `Idempotency-Key` | `{text}` → 202 `{id, status}` |
| `GET /api/projects/{pid}/crs` (`list_crs`) | `[{id, title, status, status_at, risk}]`, newest first (Home's "Recent") |
| `GET /api/crs/{id}` (`get_cr`) | `CrOut {id, project_id, title, text, owner, created_at, status, status_at, card_version, fingerprint, risk {level, label, phase} \| null, counts {questions, answered, needs_you}, run {state: idle\|running\|failed, error_kind}, unavailable {impact, change, responsible}}`, each `unavailable` value a reason code |
| `GET /api/crs/{id}/for-you` (`get_cr_for_you`) | `{as_role, cards[]}`, a union on `kind`: `question` (a `QuestionOut`), `waiting` (answered of total, who was asked and when), `answered` (mine), `decided` (label, value, by), `run_failed`, `assign_role`, `nothing` |
| `GET /api/crs/{id}/conversation` (`get_cr_conversation`) | `[{at, actor {kind, name, role}, status, text, understood, cant_tell[], slots[], questions[]}]`, oldest first |
| `GET /api/crs/{id}/people` (`get_cr_people`) | `[{person, raci, reason, signs, involved}]` |
| `GET /api/crs/{id}/risk` (`get_cr_risk`) | `{level, label, phase, impact, likelihood, score, drivers[≤3] {factor, score, evidence}, floors[], unmeasured[], duration_estimate, at}` |
| `GET /api/crs/{id}/timeline` (`get_cr_timeline`) | `[{id, type, at, actor, reason, evidence[], from_status, to_status}]`, newest first |
| `POST /api/crs/{id}/messages` (`post_cr_message`) · `POST /api/crs/{id}/retry` (`retry_cr`) | `{text}` → 201 · 202 |
| `GET /api/inbox` (`get_inbox`) | My open questions across CRs: the bell and screen 6 |
| `POST /api/questions/{qid}/answers` (`answer_question`) | `{option_id}` or `{other_text}` → `QuestionOut`; 403 unless routed to the caller |
| `POST /api/questions/{qid}/resolution` (`resolve_question`) | The owner settles a dispute; same body |
| `POST /api/questions/{qid}/reroute-suggestions` · `…/reminders` | `{text}` → 204 · 204 |
| `GET /api/projects/{pid}/examples` (`list_examples`) | `[{id, kind, title, inputs, readings[]}]` |
| `POST /api/projects/{pid}/simulations` (`run_simulation`) | `{runs: [{example_id, rules}]}` → `{results: [{example_id, rules, payout}]}`. Stateless; a threshold tweak is another call. |

`QuestionOut {id, label, key, text, why, blocking, status, authority_role, routing_reason, routed_to[], asked_at, options[{id, text, consequence}], my_answer, decision {id, value, by, at, reused_from}}`. **As built:** `GET /api/crs/{id}/behaviour` (`get_cr_behaviour`) and `POST …/behaviour/approval` (`approve_behaviour`, the owner only, pinned to the fingerprint) serve Simulate's approval; the behaviour carries `unpriced[]` (decisions answered as "Other") with `payout` null, and approval answers 409 while any is unpriced. `POST /api/crs/{id}/reroute` (`reroute_cr`, the owner only) asks routed questions again once a role is assigned. The event type `behaviour_approved` records an approval. `CrOut` gains `change_type` and `behaviour_approval`; examples gain `computed_at` and, per reading, `as_is` and `delta_cents`. Errors are RFC 9457. The web polls `get_cr` every 2 s while `run.state` is `running`.

### 8. Data, and the LOGIQ eval set

- **Data.** `synthetic/cr1042.py` (stdlib, seed 1042, byte-identical output) writes `synthetic/out/cr1042.json`: the policies, DL-4471, DL-4502 with its $50,000 on-account credit tagged to the deal, R-017's quarter, one more normal deal, two boundary examples (exactly 100% and 101% of quota), one exception (credits larger than the deal), readings A–D, D-0142 and the glossary. It is the first slice of 07 §4's generator. `python -m core.db.seed <file>` (`make seed`) loads it into a project; it is idempotent and never runs at boot. CR-1042 is typed on Home and runs LOGIQ for real. When the CRM and ERP plugins arrive, they fill `example.inputs` instead.
- **Eval set** (`evals/logiq/clarifier.evalset.json`, 12 developer-written cases; the testers' sealed E1 set is separate): CR-1042 verbatim; four variants with one planted gap each (policy date, amendment, credit, threshold); one vague quantity; three complete requirements; one unknown change type; two adversarial (an instruction inside the request text; a request that asks the model to work out a payout). Custom metrics, all code: `gap_recall ≥ 0.9`, `false_alarms ≤ 1` per complete case, `schema_valid = 1`, `refuses_unknown = 1`, `no_model_figures = 1`. The PR subset is 5. `config/models.yaml` doesn't change.

## 9. Rejected

| Option | Why not |
|---|---|
| An in-process asyncio task behind `core/queue` (this ADR's first draft) | saq on Redis from the start: it is the queue ADR 0002 already decided, 13 §3 names in-process tasks an antipattern, and building it once avoids a swap later |
| A Postgres-polled job table | A hand-written queue (13 §3), thrown away when saq lands |
| LOGIQ as a bare `core.llm` call | Leaves the "agents on ADK" decision and the eval harness, which takes an ADK agent |
| The engine as an LLM tool in this slice | No tool is needed: code calls the engine after the model returns |
| `deal` and `credit_memo` tables | They'd copy systems of record the plugins will read; `example.inputs` holds one engine input |
| SSE per CR now | Polling is enough for one stage; SSE lands with the next stages |
| Stored simulation runs | They come with PROTOLAB's decision capture |
| Time limits and reminders as scheduled jobs now | Not trivial (§4, last bullet) |

## Consequences and changes

- **Dependencies:** `inceptiq-core` gains `saq[redis]>=0.26` (brings `redis` 7.x and `croniter`), as ADR 0002 listed. **Settings:** `redis_url`. **Compose and CI:** §4. **Migration:** `0003` (§2), reversible.
- **GCP:** ADR 0002's Terraform TODO (Memorystore, Direct VPC egress, an always-on worker) is now needed for the first deploy; `REDIS_URL` joins `IQ_PUBLIC_URL` as required there.
- **Import contracts (13 §5):** `core.cr` joins Layers between `core.api` and `core.agents`, and the source lists of "Domain code uses facades" and "FastAPI only in core.api"; `redis` only in `core.redis` and `saq` only in `core.queue`, both in the bottom layer beside `core.db`.
- **Log events:** existing ones, plus `risk.assessed` to register in 16 §3.
- **PRD edited with this ADR:** 05 §2; 06 §1 and §3; 13 §3, §5 and §7; 14 §1; 02 §6; 03 §2.3; 16 §3; 07 §4; the decision log. **Not edited (outside that list):** 13 §4 (row 10), 07 §2 (rows 5–6), 01's FR-4 AC4, FR-6 AC3 and FR-18 AC1.
