# 16 · Logging and debugging

## 1. Principles

- **One structured schema everywhere:** API, worker, agents and plugins, plus client errors from the web app (it's a static site, so there's no web server). JSON lines go to stdout, and Cloud Logging parses them.
- **Every log line can be correlated:** `cr_id`, `run_id`, `request_id` and `trace` are bound automatically.
- **Each signal has one job:**

  | Signal | Answers |
  |---|---|
  | Logs | What happened |
  | Traces | The flow and the timing |
  | Metrics | How much and how often |

  Don't use logs as metrics.
- **No secrets and no personal data in logs. Ever.** Prompts and raw model output are artifacts, not log lines.
- **Logs go through the facade** (`core/logging.get_logger`, or `web/lib/log.ts`). `print`, `console.log` and bare `logging.getLogger` are blocked by lint (ruff `T20`, ESLint `no-console`).

## 2. Log record schema

| Field | Type | Example | Notes |
|---|---|---|---|
| `ts` | RFC 3339 UTC | `2026-11-24T09:41:07.312Z` | |
| `severity` | `DEBUG`, `INFO`, `WARNING`, `ERROR` or `CRITICAL` | `INFO` | The field Cloud Logging reads |
| `service` | string | `api`, `worker`, `web`, `plugin:hubspot` | |
| `env`, `version` | string | `dev`, `3f2a91c` | The git SHA |
| `logger` | string | `core.lifecycle.machine` | The module |
| `event` | registered name | `cr.status_changed` | From the event registry (§3) |
| `message` | string | "CR moved to ready_to_explore" | For people |
| `org_id`, `project_id`, `cr_id`, `question_id` | string | `comp-fy27`, `CR-1042` | Bound from contextvars |
| `run_id`, `agent`, `agent_version` | string | `ar_01H…`, `LOGIQ`, `0.4.1` | For agent work |
| `plugin_id`, `tool` | string | `hubspot`, `hubspot.probe` | For tool and plugin calls |
| `request_id` | string | `req_7c1…` | From `X-Request-ID`, generated if missing |
| `logging.googleapis.com/trace`, `…/spanId` | string | `projects/iq-dev/traces/4bf9…` | Lets Cloud Logging link a log line to its trace |
| `user` | string | `person_12` | A pseudonymous ID, never an email |
| `duration_ms` | int | `842` | For timed operations |
| `http` | object | `{method, route, status}` | Use the route template, not the raw path |
| `outcome` | `ok`, `error`, `retry`, `skipped` or `denied` | `retry` | |
| `error` | object | `{kind, message, stack}` | `stack` at ERROR only |
| `attrs` | object | `{"retry_after_s": 10}` | Small, event-specific, and only allowlisted keys |

## 3. Event names

- **Registry:** the families below are the list. Use a name that fits one, and add a new family here first.

**Families:**

| Family | Events |
|---|---|
| `http.*` | `request`, `response` |
| `auth.*` | `login`, `denied`, `vendor_session_error` |
| `cr.*` | `received`, `status_changed`, `fingerprint_changed`, `explored`, `department_mentioned` (ADR 0010, ADR 0014 §5: the requester @mentioned a department in a reply; `attrs.kind` and the count asked, never the text or a name), `person_mentioned` (ADR 0014 §5: the requester tagged a person, in a reply or the composer; the count assigned, and at intake the count of people mentioned, never a login, an email or a name), `title_failed` (LOGIQ's Titler failed or was refused twice and the provisional title stays: `error.kind` only, never the request or a title), `archived` and `unarchived` (the requester archived or unarchived the CR; `cr_id` only), `linked` (ADR 0016 §4: one per explore run's step 2b, LOGIQ's Linker or its reused link: `attrs` the state, `reused`, counts of systems, areas, terms kept, terms dropped and refs dropped, the map tiers, and `plan`, what chose the planning models (ADR 0016 §7 P3: `areas`, `text`, `meaning` or `none`; null with no planning model); a warning with `error.kind` on a provider error; never the request, a label, a term or a path), `follow_up_created` (ADR 0015 §2: Change this made a follow-up; the follow-up's `cr_id` and `attrs.follows`, the parent's ID only) |
| `question.*` | `routed`, `asked`, `answered`, `reused`, `disputed`, `proposed` (ADR 0010), `assigned` (ADR 0014 §3: a sign-off person or the requester's tag handed a department's question to one member; `question_id` only, never the person) |
| `decision.*` | `confirmed`, `superseded`, `stated` (ADR 0010: the requester answered for another department), `retired` (ADR 0017: an admin retired or superseded a decision; `decision_id`, `attrs.superseded` and `attrs.holders_open`, a count; never the reason or the value) |
| `kb.*` | ADR 0017: `reindex_queued` (Sync now with `reindex`; `connection_id`, `attrs.refs`, a count), `purged` (`connection_id`, `attrs` counts of objects, nodes, edges and chunks; `outcome: skipped` at zero). Never a ref, a name or a value |
| `risk.*` | `assessed` |
| `agent.*` | `run_started`, `run_finished` (PROTOLAB's: `attrs.attempts` and `attrs.clipped`, the count of prose fields clipped to their caps), `schema_invalid` (PROTOLAB's: `attrs.agent`, `model`, and per reply `reply_chars`, `empty` and `finish`, the provider's finish reason; counts only, never the reply's text), `retry` (the runtime's one retry of a refused reply, `core/agents/runtime/run.py`, `outcome: retry`: `attrs.agent`, `model` (the alias), `kind` (`schema_invalid` or `check_refused`) and `attempt`; never the problem's text, which can quote the reply) |
| `model.*` | `call`, `budget_exceeded`, `call_failed` (a warning per failed LiteLLM try, from the facade's failure hook, `core/llm/tries.py`: `duration_ms` (null when LiteLLM gives no start and end times), `error.kind` (`timeout`, `rate_limited`, `unavailable`, `bad_request`, `model_auth`, else the exception's class; `deadline` when the call outlived its whole deadline (`llm.deadline_s`: every try's timeout, then 60 s; LiteLLM's timeout bounds each read, never the call), `cancelled` for a try cancelled from outside, such as a job's timeout, Stop, archive or an `asyncio.timeout`, logged by the facade and re-raised, its `duration_ms` since that try began), `attrs.model` (the alias, never a provider model ID) and `attrs.try` (1 to `num_retries` + 1); `cr_id` and `trace_id` when the caller bound them; never a prompt, a reply, a key or a URL. Success logs nothing: each `agent_run` row's `ended_at` is its call's own end. A retry has no event of its own: each failed try is a `call_failed`, and the runtime's retry of a refused reply is `agent.retry`) |
| `tool.*` | `call`, `denied` |
| `plugin.*` | `call`, `rate_limited`, `token_refreshed`, `health`, `connected`, `reconnect_requested`, `sync`, `address_refused` (ADR 0013 §4: the guard refused a database host; `attrs.code` only, never the host or the address), `read_rows` (ADR 0013 §8: one per simulation read, with `connection_id`, `duration_ms` and `attrs` counts of tables, columns, rows and `truncated`, or `error.kind` the fixed reason; never a name, a value or SQL) |
| `queue.*` | `heartbeat_failed` (a running job's heartbeat stamp failed; the beat goes on), `enqueue_refused` (a re-run, reply or edit couldn't be queued because its key was still live; never silent), `pending_failed` (a read of a queued job failed, so the read shows none: `error.kind` only) |
| `ticket.*` | Logged by the CR loop (`core/cr/external.receive`), never by the sync: `ingested` (a matching issue made or updated a CR, ADR 0011: `attrs.kind` opened, edited or comment, `attrs.outcome` and `attrs.reason`), `held` (`attrs.reason`); never an issue's text or a name. The sync's own line is `plugin.sync`, at debug for an unchanged 30-second tick |
| `contract.*` | `waiting` (ADR 0012 §8.3: close found signers still to sign or a stated rule waiting; the count only, and ADR 0015 §3's `stale`, the count of contracts closed since the CR simulated, when any), `built` (one per new version: `attrs` the version and counts of outcomes, excluded scenarios, drafts and systems; ADR 0014 §4 freezes the signers after it), `signed` (a signature: `attrs` the version, the count of departments signed for, `as_person`, and `assigned`, the count of those signed for by assignment; never the person or a department's name), `superseded` (ADR 0012 §8.4: the fingerprint moved, or its signer set grew (ADR 0014 §4), while a version was in sign-off: `attrs.version`), `conformance` (frozen at close or on Run checks: `attrs` counts of pass, fail, not_run and waits_structure), `overlap_found` (ADR 0015: `attrs.baselines`, a count), `replaced` (ADR 0015: `attrs` the count of systems replaced and `whole`, the count of parents wholly replaced). `rederived` (one per act 6 job, ADR 0012 §6: `attrs` the system's kind, whether the commit moved past the one queued, `how` (`ok`, `identical` or `refs_gone`), runs ok, refusal kinds, tokens in and out, cost in micro-dollars, and its cells' counts, and with two runs (ADR 0012 §12.9) `verdict` (`single`, `agree`, `clear` or `close_call`); `outcome: skipped` with `attrs.reason` when it had nothing to do; a warning with `error.kind` `sync_failed`, `index_missing` or `index_unavailable` (the code index at that commit gone, or storage failing; ADR 0018 §4, replacing `unindexed`), `sandbox_unavailable` or `provider_error` when it stored nothing). Never a figure, a statement, a draft's text or a name |
| `notice.*` | ADR 0015 §13, a person's follow-up notices: `seen` (`attrs.count`, the notices newly marked seen; a repeat logs 0), `dismissed` (`cr_id`, the parent's; `attrs.kind`, `follow_up_started` or `contract_replaced`, and `attrs.undone`, true on restore). Counts and IDs only: never a person, a name or a title. Reading notices logs nothing |
| `suggest.*` | `run` (one per suggestion job, ADR 0009: `attrs` count generated, kept and dropped; never a suggestion's text) |
| `sandbox.*` | Logged by `core/sandbox.py` (ADR 0012 §2), never by the service: `run` (one per run: `duration_ms`, `attrs` calls and failed; `outcome: error` with `error.kind` when the service didn't answer), `refused` (the AST check refused the code before sending; `attrs.problems`, a count). Never the code, the records, the params, the outputs or a call's error text |
| `simulation.*` | `run` (one per PROTOLAB job, ADR 0012: `attrs` the outcome, runs ok, cells and cells agreed, the record source, `records_read` (scenarios run on a database row) and `records_fallback` (the fallback reasons, ADR 0012 §3a), claims dropped, sandbox calls, sweep rows and params left unswept, first-attempt refusals, the kinds of check or sandbox limit that refused a run, and `unrounded` (decimal outputs with no rounding rule, PROTOLAB 0.7.0, a count); with two runs (ADR 0012 §12, behind `TWO_RUNS`) also `two_runs`, `frame_swapped`, `cases_accepted` (before check 5), `cases_refused`, `cases_duplicates`, `close_calls`, `single_systems`, `claims_dropped_other`, `evaluation` (the evaluator's state, `ok`, `one_order` or `failed`; null when no system had two passing runs) and `order_flips`, counts and flags only; `plan_basis` (ADR 0016 §7 P4: `link` when the planning line items were read by ref from exploration's stored choice, `search` when there was none and they were searched again, null with no planning model) and `plan_refs_dropped` (stored refs the graph no longer holds, a count); `outcome: skipped` when the CR moved on; never code, a record, text or a figure); `inherited` (ADR 0015: `attrs` counts of inherited cases, left out, changed and unexplained), `interim` (ADR 0012 §12.15: the provisional view stored while the evaluator scores; `attrs` the calls recorded, cells, agreed and differing, counts only; never a record, figure or text), `read_failed` (ADR 0012 §3a: a connected read failed outside `table_read`'s own refusals, such as a malformed answer; `error.kind` the exception's class only, never its message, which may quote a cell) |
| `evaluation.*` | `order_flip` (ADR 0012 §12.6: one per section whose pick flipped with the label order, so it counts as a tie; `attrs.section` only, never a reason, a score's text, a figure or a system's name) |
| `worker.*` | `recover` (the startup and cron re-enqueue; `attrs.half` names which half failed) |
| `index.*` | ADR 0018 §7, logged by `core/index_store.py` (the job binds `project_id` and `connection_id`): `stored` (an upload: `duration_ms`, `attrs.bytes`, `attrs.existed` (the store already held it), `attrs.evicted`; `outcome: error` with `error.kind` the storage kind), `fetched` (a cold download: `duration_ms`, `attrs.bytes`, `attrs.evicted`; `outcome: error` with `error.kind`, `timeout` past the fetch's limit and `unavailable` for the worker's cache; a cache hit logs nothing), `missing` (a warning: a reader found no object), `purged` (a purge of the stored index: `attrs.objects`, a count, `outcome: skipped` at zero; `outcome: error` with `error.kind`). Never an object name, the bucket, a ref, an owner, a path or a file's text |
| `db.*` | `slow_query`, `migration` |
| `areas.*` | `resolve_failed` (ADR 0014 §2: resolving the Matcher's cache failed outside a pick, such as the database; `attrs.kind` only, from `llm.failure_kind`; the job carries on and a miss routes to the requester) |
| `department.*` | `created` (ADR 0014 §7: an admin added a department to the org's list; `attrs.department_id` only, never its name), `matched` (ADR 0014 §2: LOGIQ's Matcher's pick for an area, or the cache's; `attrs.verdict` and `attrs.cached`), `match_refused` (a pick off the list twice, a provider error or the timeout: `error.kind` only; the area reads as no department) |
| `business_user.*` | `added`, `changed`, `removed` (ADR 0014 §7: a project's business user; `project_id`, `attrs.business_user_id` and, for added and changed, counts of `departments` and `signs_off`; never a login, an email or a name) |
| `seed.*` | `loaded` |
| `notify.*` | `sent`, `escalated` |
| `eval.*` | `run_started`, `case_failed`, `run_finished` |
| `ui.*` | `client_error`, `web_vital` |

**ADR 0008 registers no new event:** a re-read after a reply logs `cr.status_changed` (to `reopened`, then `understanding`) and `agent.run_started` / `agent.run_finished`. A cancel (§6) logs `cr.status_changed` (to `on_hold`) and `agent.run_finished` with `outcome: skipped` and `error.kind: cancelled_by_user`; an edit logs `cr.status_changed` (to `reopened`). The request's text is never logged.

## 4. Levels

| Level | Use for |
|---|---|
| `DEBUG` | Local detail. Off in GCP unless a module is switched on with `IQ_LOG_DEBUG=core.agents.tools`. |
| `INFO` | State changes and completed operations. One line per meaningful event; no chatter inside loops. |
| `WARNING` | Something degraded but handled: a retry, a rate limit, a provisional risk because a system couldn't be read, a token close to expiry. |
| `ERROR` | The operation failed, and a person or a retry policy has to act. Includes `error.kind` and the stack. |
| `CRITICAL` | Data integrity or security is at risk: a ledger write rejected, a scope violation attempted, a secret pattern found in output. These page the team. |

## 5. Redaction and data hygiene

- **Attrs are allowlisted.** Unknown keys are dropped and counted, never logged.
- **A filter masks token and key patterns** (JWTs, `ghs_…`, `Bearer …`, long base64) in every string field.
- **Never logged:**
  - bodies from the auth, connect and OAuth-callback routes;
  - credentials;
  - contact names or emails from the CRM.
- **Traces follow the same rule:** names, IDs, counts and timings. An error leaves its class, never its text, which can quote a prompt. `IQ_TRACE_CONTENT=true` adds prompts and replies, and boot refuses it outside `ENVIRONMENT=development`.
- **Prompts and model output** go into run artifacts in Cloud Storage, with access control. Logs carry only `prompt_hash`, `bytes_in` and `bytes_out`.

## 6. Implementation

**Backend:**
- `structlog` with contextvars binding and a JSON renderer, wrapped by `core/logging.get_logger(name)`.
- Locally, a pretty console renderer.
- Standard library and ADK logging are bridged into structlog, so third-party logs share the schema.

**Traces** ([ADR 0020](../adr/0020-tracing.md)):
- `core/tracing` is the only module that imports OpenTelemetry. The worker sends spans to any OTLP backend over HTTP, named by OpenTelemetry's own variables: `OTEL_EXPORTER_OTLP_ENDPOINT`, and `OTEL_EXPORTER_OTLP_HEADERS` for its key. With no endpoint, tracing is off.
- **Locally:** two lines in `.env` (see `.env.example`, Traces) and `make up` start Phoenix at `http://localhost:6006`.
- **What gets one:** each agents' job, agent run and model call (14 §7). Tool calls, syncs and API requests don't yet.
- `make eval` sends its model calls too, when the variable is set.

**Web:**
- **Client errors** go through `web/lib/log.ts` to FastAPI's `POST /api/client-logs`. That endpoint is rate-limited and sampled, and it logs them as `ui.client_error` with `service: web`.

**Correlation:**
- The API takes a caller's `X-Request-ID` (or makes one) and W3C `traceparent`, and passes both to workers in each queued job's arguments. The web app sends neither yet.
- A job's trace has the caller's trace ID when there was a `traceparent`, else a new one. Its log lines (`trace_id`) and `agent_run` rows carry the same ID, tracing on or off.
- Plugins receive the trace context in their tool calls.
- `cr_id` and `run_id` are bound at the start of any CR-scoped or agent operation.

**Where logs go:**
- **GCP:** Cloud Logging holds them for 30 days. A sink to BigQuery (`iq_logs`) keeps them for 90 days, for pattern queries. Log-based metrics feed the dashboards (14 §7).
- **Local:** `docker compose logs`, plus `make logs CR=CR-1042` (a jq filter).

## 7. Debugging guidelines

### Start from the CR, not from the logs
1. Open the CR's **Timeline** tab. Every event has its actor, reason and evidence, including `run_id`s. Each agent step shows its time and outcome; an admin opens a step's calls (`agent_run`'s `purpose`, `run`, `tries`, `refusals`, `timed`) and one call's input, by reference, and its stored output.
2. From the run's `trace_id`, open the **trace** to see each model call with its timing, tokens, cost and tries.
3. From the trace, jump to the **logs** for that trace.
4. For agent behaviour, open the run's **artifacts** (prompt and output) if you have access, and compare `prompt_hash` between a good run and a bad one.

### Query recipes

| Need | Logs Explorer query |
|---|---|
| Everything about one CR | `jsonPayload.cr_id="CR-1042"` |
| Errors in the last hour | `severity>=ERROR` |
| Failing plugin calls | `jsonPayload.event="plugin.call" AND jsonPayload.outcome="error"` |
| Rate limiting | `jsonPayload.event="plugin.rate_limited"` |
| Schema failures by agent | `jsonPayload.event="agent.schema_invalid"` |
| One request end to end | `jsonPayload.request_id="req_…"` |

**Recurring patterns in BigQuery:**
```sql
select json_value(jsonPayload.tool) tool, count(*) n
from `iq_logs.stdout` where json_value(jsonPayload.event)='tool.call'
  and json_value(jsonPayload.outcome)='error' and date(timestamp)=current_date()
group by tool order by n desc;
```

### By layer

| Layer | Tools and habits |
|---|---|
| **Agents** | <ul><li>`adk web` locally, on the same inputs.</li><li>Replay the run's recorded model responses (the cassette) to debug non-model code deterministically.</li><li>Check `agent.schema_invalid` and the tool arguments in the trace.</li><li>Rerun the agent's eval subset: `make eval AGENT=logiq SUBSET=5`.</li></ul> |
| **Plugins** | <ul><li>The health check on the Connections page.</li><li>`plugin.*` events.</li><li>Contract tests against recorded fixtures: `pytest plugins/hubspot -m contract`.</li><li>Live smoke tests only behind `-m live`.</li><li>Check token expiry and refresh events.</li></ul> |
| **Backend (FastAPI)** | <ul><li>The VS Code launch configs: API under debugpy, the worker, and pytest on the current file.</li><li>`pytest -x --lf -vv`, and `--pdb` to drop into the debugger.</li><li>Per-session SQL echo with `IQ_DB_ECHO=1`.</li><li>`EXPLAIN (ANALYZE, BUFFERS)` for slow graph queries; the `db.slow_query` event fires above 500 ms.</li></ul> |
| **Frontend (Next.js)** | <ul><li>The Next.js dev overlay and React DevTools.</li><li>The network tab shows `X-Request-ID` (copy it into the logs query).</li><li>The Playwright trace viewer for e2e failures (`trace: 'on-first-retry'`).</li><li>`vitest --ui` for component tests.</li></ul> |
| **Data and graph** | <ul><li>Snapshot hashes on facts. Diff two snapshots in Cloud Storage to see what changed in a system.</li></ul> |

### Triage

| Symptom | First look | Usual cause |
|---|---|---|
| A CR is stuck in a status | Timeline: the last event and its timer | A scheduled job that never ran, or a question that was never routed |
| "Provisional" risk | `plugin.call` errors for that CR | An expired token or an unreachable system |
| A question was asked twice | `question.reused` missing; the decision's `given_against` | A source version changed (correct), or a key mismatch (fix the key) |
| A wrong number on screen | The evidence link → engine computation | Wrong inputs from a plugin. The engine is deterministic. |
| Cost spike | `agent_run` costs by agent | Whole documents passed instead of slices, or a retry loop |

### Hygiene after debugging

- **Remove debug code.** Ruff `T20` and ESLint `no-console` block it in the hook anyway.
- **Drop throwaway database schemas** created by tests or experiments (`make db-clean`). Stop stray containers.
- **Never commit `.env`** or recorded fixtures that contain real data. Fixtures are synthetic or scrubbed.
