# 0012 · PROTOLAB and PACTIQ: generic simulation from real logic, the behaviour contract and its sign-off

**Status:** accepted, 15 Nov 2026
**PRD:** 01 FR-9, FR-10 AC1, FR-13 AC1, AC2, AC4 (conformance), AC5, FR-16 · 02 §1, §2, §5 · 03 §2.3, §3 · 05 §2 · 06 §1.1, §2, §4, §6, §7 · 07 · 08 (E11–E13) · 09 · 11 §3, §5 · 14 · 16 §3 · **Builds on** ADR 0004 (the loop; the engine becomes an eval oracle), 0005 and 0007 (the index; exploration's `likely` functions), 0006 (line items and formulas; **amended by §3a:** one cell-read path), 0008 §6 (the edit lock), 0010 (requester-first asking, the stated gate), 0011 (Jira issues as CRs), 0013 (database records, owned and written by the request loop: the plugin and the SDK read capability, `docs/adr/0013-database-records.md`) · **Migration:** `0011_simulation`.

## Context

- **The reset:** "We'll simulate real scenarios from real data. Commission was just an example." A user may type any requirement live. PROTOLAB reads the logic INCEPTIQ already syncs:
  - the indexed ERPNext fork (exploration's `likely` functions);
  - Anaplan line items with their formulas;
  - the Jira issue as the request.

  It simulates by **writing small code that a sandbox runs**, so every figure comes from execution. Variance between runs is **shown, not hidden**. **Nothing is seeded:** records are generated, or read from the business's connected database (ADR 0013) or planning model (§3a), or kept by a person (§4).
- **What the code gives today:**
  - **Exploration:** `explore_read.slices` returns at most 12 functions, 100 lines each and 1,200 in all, each `{ref, path, commit, start_line, lines}`.
  - **Planning:** `plan.what_it_reads` returns `PlanImpact` (models, at most 20 ranked line items with `formula`, and at most 200 `touches`), but **no CR path calls it yet**.
  - **Simulate is commission-only:** `simulate.behaviour` needs a seeded example, otherwise it returns null and `approve_behaviour` 404s. The readings, cases and expense card all run `core/engine`. LOGIQ's options are priced by the engine, and with no engine rule, ADR 0010 sends every question to the requester.
- **Rule check: no rule broken, with one new risk.**
  - **Rule 3:** the model writes code, parameters and records, all inputs. The sandbox's execution produces every output figure, and code refuses an uncited constant.
  - **Rule 1:** the sandbox sits behind `core/sandbox.py`.
  - **Read-only:** systems are only read, and drafts are never applied.
  - **Rule 9:** no system name in core.
  - **The new risk is executing model-written code** (§2).

## Decision

### 1. Scope for the MVP

| In | Later, and why |
|---|---|
| **The sandbox** (§2) and its security tests | **Running the business's own system** (a live ERPNext site): nothing runs; logic comes from code and formulas |
| **Records from a connected database** (§3a), through ADR 0013's plugin, **or a planning model's cells**, or generated when neither has rows; **kept records** (§4) | |
| **PROTOLAB** on any requirement (§3): one frame (record schema, outputs, parameters, scenarios, generated records, statement), then **k = 3 independent derivations** of each system's as-is and to-be logic, all run in the sandbox (**§12, proposed:** two generators, each with its own cases, and an evaluator) | **The FR-8 replay gate,** with the database ADR |
| **Variance shown** (§4): agreement per scenario and system; the canonical run | **Monitors; writeback** (the Jira attachment, the tests PR); **learnings and OKF PRs** and CR-1043's reuse |
| **The contract, decision capture, signatures as events, supersede on a fingerprint change** (from the earlier draft, unchanged) | **Jira as a simulated system**: Jira is the request and its context only |
| **The guess check, made generic** (§5): LOGIQ asks a parameter nobody decided | **Removing the commission Simulate components** (after the MVP) |
| **Conformance** (§6): each system's as-is against the signed to-be; **act 6** re-derives the fixed system from a fix branch in our own fork | **OKF Markdown and the Jira export** |
| **Configuration drafts** on the systems that own the logic only, each with assertions: a code patch, planning formula or model changes, or a database schema change; **proposed structure** simulated (§3b) | |
| **The change flow and its dry run** (§3c), derived by code | |
| **A generic Simulate tab** (a design delta for approval) and the **Contract page** | |

**`core/engine` becomes the oracle, not the path.** CR-1042's simulated figures must equal `engine.compute` on the same records (an eval). Nothing in the demo path imports it. **Seeds:** `make seed`, `example`, `example.readings` and the engine-based Simulate components stay for the existing tests and evals and for seeded projects. Demo projects have no examples, so those components render nothing, and **no new seed is added**.

### 2. The sandbox: a no-egress compose service with one subprocess per run

**Threat model:** the generated code **and the generated records** are untrusted input, because ERPNext comments, Anaplan notes and Jira text can steer what the model writes (prompt injection). The assets are the tokens and secrets in the database and env, the network (exfiltration, the metadata server) and the host. The sandbox holds no secret and has no route out, its output is untrusted data, and a run that misbehaves fails as a finding. The residual risk is a kernel escape from a hardened container, accepted for synthetic data on our own infrastructure. On GCP, Cloud Run's gVisor adds a layer.

- **The service** `sandbox/` is a top-level package, standard library only, with its own Dockerfile.
  - **Container:** `read_only: true`, a `tmpfs` at `/tmp`, a non-root user, `cap_drop: [ALL]`, `no-new-privileges`, `pids_limit: 64`, 1 CPU and 512 MB, **no env file and no volumes**.
  - **Network:** it sits on a compose network marked `internal: true` that only the worker shares, so there's no egress.
  - **GCP (later):** a Cloud Run service with internal ingress and VPC egress to a subnet with no NAT.
- **One run** is `POST /run {code, entry, calls: [{record, params}] ≤ 500}`, answering `{results: [{outputs, trace} | {error}], elapsed_ms}`. Each request is a fresh `python -I -S` subprocess with:
  - an empty env and a temporary working directory;
  - `setrlimit`: CPU 2 s, address space 256 MB, file size 1 MB, no core dump;
  - a 5 s wall clock, then a kill;
  - stdout capped at 256 KB;
  - JSON in and out.

  The preamble's audit hook (`sys.addaudithook`) refuses sockets, subprocesses, `open` outside `/tmp`, and `ctypes`.
- **Before sending,** code checks the AST in core:
  - imports only from an allow-list (`math`, `decimal`, `fractions`, `datetime`, `statistics`, `itertools`, `functools`, `collections`, `re`, `json`, `dataclasses`, `typing`);
  - no `exec`, `eval`, `compile`, `open`, `__import__`, `globals`, dunder attributes or `getattr`;
  - **no numeric literal other than 0, 1 and −1:** every constant is a parameter (§3).
  - **Added as built:** the reflection builtins `locals`, `vars`, `setattr`, `delattr`, `breakpoint` and `input`; frame and traceback attributes; the module attributes `sys`, `os`, `posix`, `builtins`, `modules` and `inspect`; strings that look like numbers (`"0.08"`, `"8%"`), refused like literals; and match-class attribute patterns. `super().__init__()` is refused by the dunder rule, which is acceptable for small logic functions.
- **The facade** is `core/sandbox.py`, the only caller, over `core/http`, with `IQ_SANDBOX_URL`. It's required at boot when the worker runs PROTOLAB. **Its result is untrusted:** it's validated against the declared outputs, and a malformed result is a failed call. It batches more than 500 calls into several requests.
- **Each result also carries `reads`:** the preamble hands `run` the record as a mapping that records which keys were read, so code, not the model, knows which fields (proposed ones included, §3b) each run's logic uses.
- **Rejected:**
  - **WASM (Pyodide):** a JS runtime and new dependencies, and a slower start;
  - **nsjail or gVisor locally:** not on Docker Desktop for Mac;
  - **a subprocess inside the worker:** the worker holds the database credentials and the env.

### 3. What PROTOLAB emits (schemas in `core/agents/protolab/schemas.py`)

**The Frame:** one call on `workhorse`, no tools. It reads:
- the request, the card, the decisions in force, and the **open** questions, each with its options;
- the exploration slices;
- the line items from `what_it_reads`, which `prototype` now calls;
- **the bound params:** every answered `rules.*` decision, passed in as a fixed param `{name, value, source: {decision}}`;
- the connected database's table list and the planning models' line items when connected (§3a);
- the CR's **kept records** (§4), as fixed records delimited as data: never regenerated.

All of it is delimited as data. It returns:

```
Frame {
  record_schema: {entity, fields: [{name, type: int|decimal|str|date|bool|enum, unit, values?, proposed?: ref}]},
  outputs: [{name, type, unit, values?, currency?: output}],
  no_change?: {decision: label} | {request: quote} (amended 25 Nov: the request changes nothing yet, a what-if),
  params: [{name, value, source: {decision: label, by_option: {option_id: value}} | {question: label, by_option: {option_id: value}} | {cite: ref, lines} | {request: quote} | {assumed: [alternative values ≥ 2]}}],
  records: [{id, ...fields}] (≤ 40, generated),
  record_query: {table_map, filters} (a connected database, §3a),
  plan_query: {line_item_map: {field: line_item_ref}, dimension: list_ref, filters} (a connected planning model, §3a),
  proposed: {database: {tables, columns, indexes, alter}, planning: {models, modules, line_items, lists, properties, alter}} (§3b; ≤ 20 objects in all, each with `why` and `decisions: [label]`),
  scenarios: [{id, kind: normal|boundary|exception, title, record_id, exercises: [label|param], sets: {proposed_field: value}}],
  statement, cites: [label],
}
```

**The Logic:** k = 3 independent calls per system: two on `workhorse` and one on `crosscheck`, an independent model. **§12 (accepted 17 Nov)** makes it one call per system on each of two generators, plus Run 2's own cases. Each sees the frame and that system's slices or line items, but **not the other runs**. It returns:

```
Logic {system, as_is: {code, cites}, to_be: {code, cites},
       change: {needed: bool, why, decisions: [label]},
       draft: {kind: code|planning_formula, target_ref, text} | null}
```

Both functions are `def run(record: dict, params: dict) -> {outputs, trace}`. **As-is runs never see proposed fields:** code strips them from the record before an as-is call; only to-be runs get them (§3b).

**The trace** (defined now, since the sandbox already returns it; it feeds the flow view, §3c): `trace: [{step, label, node, value, uses: [step | field | param]}]`, at most 30 steps a call. `node` is a cited function ref, a mapped column, a line item, a proposed object or an output. `value` is whatever the code computed, so every figure comes from execution; `label` is plain language for business readers.

**Code accepts a frame or a logic only if all of these hold** (one retry with the errors, then a finding):
1. **Cites:** every `ref` and line was sent, and a param's literal value appears in its cited lines, its decision's text or its request quote. Code converts units (a percentage to a fraction). This covers each `by_option` value of a `{question}` source too: it must appear in that option's text.
2. **The AST passes** (§2), and records validate against `record_schema`.
3. **Boundaries:** a boundary record has a field equal to a param's value, or that value ± one unit as **code** computes it.
4. **Both functions run** in the sandbox on every record, within limits, and return the declared outputs. **The trace holds:** every `node` resolves to something sent, mapped or proposed (the facade checks it against the frame's node list); every `uses` names an earlier step, a field in that call's `reads`, or a param.
5. **Exercises hold:** a scenario claiming a decision or param must change its to-be output when that param takes another option's value (`by_option`, or `assumed` alternatives). A claim that fails is dropped, and a scenario left with no claim is dropped and logged.
6. **The drafts** (§3b), never applied: each `-` line of a `code` patch appears verbatim in the sent slice; a `planning_formula` targets an existing sent line item and names only sent or proposed line items. `planning_model` and `db_schema` drafts aren't model text: code renders them from `proposed`. A system with `change.needed` but no draft and no proposed object its to-be reads is a finding.
7. **Bound params:** every bound param comes back with the same name and value and `source: {decision}`. A frame that drops one, renames one or re-assumes one is refused, so a later frame can't ask an answered rule again under a new name.
8. **No model-stated figure in text** (rule 3: a signed statement must never carry one): every number in the frame's `statement`, in scenario `title`s, in trace `label`s, and in a draft's added lines or a proposed object's default must equal a displayed param value, a number in the request text or a number in a decision's text; a draft may also use a number from its cited lines. Kept records' titles are a person's words and exempt.
9. **The proposed structure** (§3b): types from a fixed vocabulary (columns: ADR 0013's `ColumnType` without `other`; line items: `number`, `boolean`, `date`, `text` or a list); every foreign key and dimension points at an existing table, column or list that was sent, or at another proposed object; no name clashes with what exists or within `proposed`; every proposed field in `record_schema` names its proposed object with a compatible type; `alter` names sent objects only; `sets` name proposed fields only, with values that pass the record schema and check 8.

**Money and its currency (amended 24 Nov; PROTOLAB 0.6.4 and 0.6.5).** Money is an `int` of whole cents with the unit `<ISO 4217 code> cents`, in the currency a source states (the request, a decision, a cited line or formula, a column or a record field); nothing a model reads names a currency, and none is assumed: with no source, the code is `XXX` (ISO 4217's no currency), shown as a plain amount labelled "currency not stated". A money param from the request, a decision or an option is in cents too: check 1 reads `$50,000` as `5000000` as it reads `8%` as `0.08`. **Each record's own currency** (CR-1055's per-entity local currencies): the money output's unit is `XXX cents` and its `currency` names a sibling `enum` output of the ISO 4217 codes the records hold (`output_checks.currency_problems`); each figure shows in the code its own call returned, and nothing totals across currencies (Finance's card leaves such an output out). There is no business default currency.

**A what-if proposes nothing (amended 25 Nov; PROTOLAB 0.7.1, CR-1065).** When the request, or a decision in force, says to change nothing yet (only what a change would affect), the frame's `no_change` cites where, checked like a param's source; code then drops every run's draft and its `change.needed`, so the to-be shows the what-if and nothing is proposed for any system, whatever a model wrote.

**Amendment, 24 Nov (PROTOLAB 0.7.0; CR-1063's SIM-0048): code rounds the to-be's decimal outputs.** Each `decimal` output in `outputs` carries `rounding: {places, mode}`, naming two frame params: its decimal places (an `int`, 0 to 12) and its mode (`half_up`, `half_down`, `half_even`, `up`, `down`, `ceiling` or `floor`). It is the rule the change asks for. The rounding params are ordinary params: they are sourced, swept, asked by the guess check (§5) when assumed and they move an output, kept by check 10 and pinned in the contract's params. Check 1 reads a rounding param's source only inside a rounding construct: a figure in `round(x, N)`, `ROUND(x, N)`, `quantize(Decimal("0.01"))` or "N decimal places"; the phrases "whole units" and "to the cent"; a code constant read exactly (`ROUND_UP` is `up`, never `ceiling`); and prose after a rounding word ("rounded down"). The to-be's program returns full precision, and code quantizes each to-be call's decimal outputs (the sweep's alternatives under their own params) where the sandbox's results become a cell's, first settling `Decimal`'s last-digit noise half-even ten places past the rule's, and writing them with no exponent. The draft (what a developer ships) applies the rule itself, so following it passes act 6; check 6 doesn't look for a rounding param in the program. **The as-is is never rounded by the rule:** it returns what today's code returns, that code's own rounding included, so "Today" shows figures today's system produces. So the to-be's agreement, the picks (§12.7), check 5, the guess check and pricing compare rounded figures, and a to-be difference below the declared places is no disagreement. Conformance (§6) compares today's real figure with the signed, rounded to-be, so code that forgets the rounding fails at act 6. A contract signed before 0.7.0 (its pinned frame has no rule for the output) has its signed figure rounded by the follow-up's rule before ADR 0015's inherited comparison, so the rounding alone never reads `changed`; a rule this CR's own words change explains the outputs it rounds. The trace keeps the logic's own figures, and Trace one scenario names the rule beside the to-be's output. A frame check requires the rule with the one retry and waives it on the last reply: the output then stays unrounded (only its exponent form written plainly, as on rows stored before), and the problem is kept as the simulation's `refusals`, a Keep's re-run included. There is no default rounding, and approval isn't blocked by a missing rule.

### 3a. Where records come from: one `RecordSource` seam (`core/cr/records.py`)

| Source | When | How PROTOLAB gets records | Provenance on screen |
|---|---|---|---|
| **Connected** | The project has an enabled database connection (ADR 0013, `docs/adr/0013-database-records.md`) | **The frame maps its `record_schema` to the connected tables:** `table_map: {field: {table, column}}` plus filters per scenario as `RowQuery.where` items, chosen from ADR 0013's `table_list` (at most 40 tables: names, types, keys, foreign keys, comments, row estimates, catalog enums and bounded code `values`; never rows or samples), sent to the model as delimited data, since it is business-controlled text. Code builds one `RowQuery` per scenario from the map and validates it with 0013's `table_read.check_query`, so the frame's check and the read agree; `read_rows` caps each read at 200 rows, read-only and masked, and `core/cr/records.py` stops past **500 in all**. A `ReadRefused` or zero rows falls back to the next source, then to generated records for that scenario, logged. Rows never reach a model. The plugin owns the SQL. | "From <connection>": the catalog name and database (`Database · erp_demo`), never the host |
| **Planning** | The project has an enabled planning connection, and its in-scope model holds line items the change touches (`PlanImpact.touches`) | **The frame maps its `record_schema` to line items by name and format only:** `line_item_map: {field: line_item_ref}`, the row `dimension` (a list in their `applies_to`) and filters as `where` items, chosen from the line items `what_it_reads` sent. Code builds one `CellQuery` per scenario and validates it with `plan_read.check_query`, shared by the frame's check and the read; the plugin's `read_cells` returns at most 200 rows a read (below), core applies the filters. Rows never reach a model. | "From <connection>": the catalog name and model (`Anaplan · IQ Comp Plan`) |
| **Kept** | A person kept a record from Try your own (§4) | Always included as given: never regenerated or re-read, and outside the 500-row count | "Added by <person>" |
| **Generated** | No source is connected, or no source returned usable rows for a scenario | **The model writes the records directly** (at most 40), rather than writing a generator: a record is a checkable input, and a generator would be a second executable artifact to secure and replay | "Generated by PROTOLAB" |

**Which source first (code, never a model):**
- A source is **eligible** when its map passes its check. **Relevance** is how much of the change its system holds: a planning model's is the touched line items (`PlanImpact.touches`) its map uses; a database's is the mapped columns whose table a sent code slice names (matched by code).
- **Every eligible source is read.** Per scenario, the more relevant reads first and the other then reads with what's left; `records.py` counts **500 rows in all, across every source**, so the more relevant takes its share of the budget first.
- **Generated** records fill a scenario that no source returned rows for; **kept** records are always in.
- **Tie-break:** planning first.

- **Provenance is per field, not only per record:** a read record's existing fields carry their source, and its proposed fields (§3b) read "Generated for proposed <table>.<column>" or "Generated for proposed <line item>", so one record can mix real and generated values.
- **Stored either way:** the records are stored on the simulation, rows included, so a run replays exactly without the database. Read rows are untrusted input, like generated ones.
- **ADR 0013 owns the SDK shape** of the read capability (the request, the cap, the scoping and the read-only guarantee). 0012 uses it as written there, through the registry, so there's no vendor name in core.
- **Before 0013's plugin lands,** a project with no planning source is generated, with no other code path.
- **Planning cells:**
  - **SDK:** `Connection.read_cells(query: CellQuery) -> Rows` in `inceptiq_sdk/planning.py`, a method, **not a verb**, so it never becomes an agent tool (as 0013's `read_rows`). `CellQuery {model, module, line_items: [ref] ≤ 20, dimension: list ref, limit 1–200}`; `Rows` is ADR 0013's, so `records.py` handles one row type.
  - **Now allowed:** one more GET on `source.py`'s allow-list, a module's view data (`…/models/{model_id}/views/{module_id}/data`), only for the in-scope model being read and only for a module holding a line item `what_it_reads` sent. `/readRequests`, `/items`, files, tasks and every non-GET method stay refused.
  - **What comes back:** rows keyed by the dimension's list-item **code, never its name** (rep names are personal data; an item with no code becomes a `~…` pseudonym); only number, boolean, date and list-formatted line items (lists as codes), with text line items dropped since they may hold a name; numbers as exact decimal text, never floats; one value per line item per row (a time-scaled line item's total; `# Note:` per-period reads later); at most 200 rows a read.
  - **Core:** `core/knowledge/plan_read.py`: `check_query(query, impact)` (the model in scope, sent line items, compatible formats, one dimension shared by the mapped line items) and `read_cells(session, registry, project_id, query)` (the connection enabled and healthy, the check, the read, `plugin.read_cells` logged with counts only). Stored on the simulation as read; never sent to a model.
  - **Fallback and dependency:** a refused or empty read falls back as the database's does (the next source, then generated, logged). The source depends on **ADR 0006's task 0** (the live sandbox check), still unrecorded; the endpoint's paging and time totals are checked there.
- **As built:**
  - **The frame always writes its records,** and adds a `record_query` beside them when `<tables>` was sent (the schema's exactly-one-of is gone): each generated record is its scenario's fallback, so a refused read or a refused map never needs a second frame call, and the simulation never fails for a database (0013 seam 6).
  - **The map's check** (`core/agents/protolab/mapping.py`, pure): every non-proposed field mapped to a sent column of a compatible type (seam 5, plus a `0`/`1` `int` for a `bool`, and a `decimal` money column for a `<ISO 4217> cents` field, times 100 exactly), every scenario's `RowQuery` built by code (the base table and its many-to-one joins along foreign keys between the mapped tables only) and passing `table_read.check_query`. One retry with the problems; a map still refused after it falls back to generated (`fallback: map_refused`), the frame stands.
  - **The read** (`core/cr/records.py`, `Connected`): 5 rows a scenario (the first that converts and fits check 2 runs: one record a scenario, as the matrix is scenario by system), 500 in all (`Budget`, counting the rows asked); a read record is `row:<scenario>`, holds its fallback's proposed fields, and is stored with `source: connection:<id>` and `label` ("Database · erp_demo", or an uploaded file's name; never the host), so the label outlives the connection. A generated record standing in carries `fallback`: `not_mapped`, `map_refused`, `budget`, `no_rows` or the `ReadRefused` reason. `SimScenarioOut` gains `source_label` and `fallback`; `simulation.run` logs `records_read` and `records_fallback`.
  - **Rows never reach a model.** There are two paths, and both are closed. The prompts are guarded: the Logic runs get the frame as the Frame wrote it, and `agent.logic_message` drops every `row:` record anyway, for any later caller with a stored frame (act 6's re-derivation). **Keep is refused**: a kept record reaches the next frame as `<kept>`, so Simulate hides Edit a copy on a read scenario and `keep_record` answers 422 "That record came from the connected database; type your own" when a record's non-proposed values equal a stored `row:` record's (check 2's comparison). Typed values stay the person's own input.
  - **Amended in review:** a map still refused on the **last** reply falls back, even when the first reply was schema-invalid (the runtime's `run(..., last=)` check); the retry's problems go as a delimited `<problems>` block; a source-wide refusal (`timeout`, `unreachable`, `auth_refused`, `not_in_scope`) stops reading that source and gives the remaining scenarios its reason; any other read failure is `unreachable`, logged `simulation.read_failed` with its kind only; a decimal fills a non-money `int` never; an `int` column fills a cents field only when its name or comment says cents; at most 50 columns and 4 tables, each with its own message; decimal values are exact text in every record (check 2, `logic.md`); unfiltered scenarios take different rows among the 5 read (the SDK has no offset).
  - **Priority:** `gather(frame, kept, sources)` reads the sources in the order given, the more relevant first; one source today. The planning source joins as a second `RecordSource`, and the relevance ranking (code) orders the list.
  - **An unhealthy database** sends no table list: records are generated, and its connection page says why.

### 3b. Drafts by kind, the owning system, and proposed structure

**Draft kinds,** one per target, any mix per CR; suggestions only, never applied:

| Kind | Target | Changes written by | Assertions, in the app's own terms |
|---|---|---|---|
| `code` | cited functions in a connected repo | the Logic run: a patch (check 6) | unit tests for the patched function: the scenario's inputs → its executed outputs |
| `planning_formula` | a changed formula on an existing line item | the Logic run (check 6) | expected cell values per list-item code ("Net Price for C-2201 on O-881 = <run value>"), and Boolean check line items |
| `planning_model` | new or changed models, modules, line items (name, format, dimensions), lists and list properties, with the formula wiring | **code**, rendered from `proposed.planning` as a readable change list | as `planning_formula` |
| `db_schema` | new or altered tables, columns, keys, foreign keys, indexes and constraints on a connected database | **the plugin**, rendered from `proposed.database` in its dialect through a new SDK method, `Connection.render_schema(proposed) -> {ddl, checks}` (pure, no connection; SQLAlchemy's `CreateTable`, `CreateIndex` and `AddConstraint`, with `ADD COLUMN` from the dialect's quoting) | check queries the plugin renders from the same structure (a `SELECT` that must return 0 rows) |

- **Code renders the structural drafts,** so a draft and what was simulated can't diverge, and no model writes SQL (06 §7), even SQL that never runs. Core says only "database" (rule 9).
- **Assertions are rendered by code from the contract's scenarios and their executed outputs,** so every expected value is a run figure (rule 3). The model writes only the app-specific wrapper text (a test's call, a check line item's formula), and code checks that every figure in an assertion equals a run input or output. **A system's conformance cells are its assertions run** (§6).

**Change where the logic lives, and nowhere else**:
- **The owner of a decision** is the system that computes it today: the canonical to-be's trace uses the decision's param at a node that computes in that system (a cited function, or a line item with a formula), not one that reads the value from elsewhere. Code derives it from the trace and the cites.
- **Drafts target owners only.** A draft for a system that owns no decision is refused, with one exception: the to-be needs data that system must newly hold (a field only the database can supply gets a `db_schema` draft, its `why` saying so). Every other system is a **consumer** in conformance, expected to match, never a change target. So when planning owns the rule, the CR gets planning drafts only.
- **Proposed structure follows the owner:** new line items, not new tables, when planning owns the rule.

**Proposed structure is first class.** When the to-be needs structure that doesn't exist, the frame's `proposed` declares it, typed (check 9): for a database, tables and columns with types, keys and foreign keys to existing or proposed tables; for planning, a new model, or modules, line items (format, dimensions), lists and list properties.
- **One rule for a field no source holds:** it is a proposed object in the owning system that reads it (above), drafted as `planning_model` or `db_schema`; never left generated-only without a draft. Its **values are generated:** a scenario's `sets` give its read rows their value; otherwise the proposed default (null unless declared), as the migration or revision would leave them. A generated record carries it like any field. A foreign key to an existing table takes a key from the read rows; one to a proposed table, a generated key.
- **As-is runs never see proposed fields** (§3); only to-be runs do.
- **Variance on structure:** the structure is one per frame, so the k runs share the records and their cells compare. The runs differ in **which proposed objects their to-be reads** (the sandbox's `reads`): the same set in all 3 reads "agreed", otherwise "the runs disagree on the structure", shown per system. **The contract pins** the canonical run's set as `proposed` (the objects, their rendered drafts and the sha256 of their canonical JSON) beside `code_hash`; proposed objects no canonical run reads are listed "Not used" and drafted nowhere.
- **Caps** (`# Note:`): 20 proposed objects; `alter` changes structure only, and records keep their values as read (no type conversion simulated).
- **As built:** the Logic writes `code` (a unified diff against the sent slice, `target_ref` its ref) and `planning_formula` (the sent line item's whole new formula) drafts; check 6 is `core/agents/protolab/draft_check.py` (pure; split from `checks.py` for the 400-line cap).
  - **Owners only, at check time:** a draft needs `change.needed`, a target that is a sent piece of its own system and of its kind, cited by the to-be, and a to-be that names a param the change brings (from a decision, a question, the request or an assumption; a cited param is today's value). The trace-based owner (the canonical run's trace using the decision's param at a computing node) needs every run, so it isn't built; `# Note:` it goes in `contract_drafts.drafts` if a consumer's draft ever slips through.
  - **A patch** reads by one grammar, `core/agents/protolab/patch.py`, which `web/ui/text-diff.ts`'s `parsePatch` matches (shared fixtures: `core/agents/protolab/tests/patch_fixtures.json`): lines break on `\n` or `\r\n` only; `--- `/`+++ ` are file headers only before the first hunk header or body line, each naming the target's path (`a/` or `b/` allowed); a hunk header is exactly `^@@ -\d+(,\d+)? \+\d+(,\d+)? @@`, and any text after it is **figure-checked** like an added line (the page doesn't show it); `\` only as `\ No newline at end of file`; every other line, a blank one too, starts with `-`, `+` or a space. Each `-` and context line is a line of the slice exactly (indentation kept, no line number), and the patch removes or adds at least one line. The `@@` numbers and hunk contiguity aren't checked.
  - **A formula:** each word, quoted or bare, is part of a sent or proposed line item, module, list or property name, or of a sent formula, or a function in capitals; double-quoted text is a literal. Words, not a grammar: core holds no formula parser (`# Note:` a plugin's reference parser, when one exists).
  - **Rule 3:** a number in a patch's added lines (and hunk-header text), or in a formula, is a param's value (or it × 100, a cents conversion, as check 3), a number in the request or a decision (as check 8), a number in the **code of a line the patch removes** (comment-only lines, `#`, `//`, `--`, `/*`, `*`, and trailing `#` or `//` comments dropped; never a kept line), the target's formula today, or 0 or 1 of either sign (as §2's AST rule). So neither a kept line nor a comment lends a figure; a removed code line can still carry its own (that is the value it replaces). Numbers read whole and unsigned (`1e1` is 10, `0.0_8` is 0.08, `0x0F` is 15); a new name's digits are a number (`x2` states 2), a name the target already uses isn't; and two numbers joined by an arithmetic operator are refused, as `core.sandbox` refuses a constant operation.
  - **A failing draft costs no second call** (no tokens spent on code changes beyond the one the CR needs). Only the logic earns the one retry. A draft that check 6 refuses is dropped (null), with a `draft_refused` failure that doesn't count against `run.ok`, so the run keeps its cells, votes and figures.
  - **The size cap:** check 6 refuses a draft over 4,000 characters (`MAX_DRAFT`, about 1,000 tokens), dropping it like any other refused draft. The prompt asks for the smallest patch, with at most 3 kept lines around each change and never a rewrite of the function.
  - **The runtime:** it still keeps a first reply that failed only the waivable rules; the database map's fallback uses that.
  - **A system with `change.needed` but no draft** isn't refused: `draft_kinds` measures it in the eval.

### 3c. The change flow and its dry run (derived on read; nothing stored)

- **The graph is code's, never a model's:** `core/cr/flow.py` (pure) builds it from the simulation row on read. Nodes: the request, each system and the objects the canonical run touches (cited functions, mapped columns, line items, proposed objects marked new), the params and the outputs. Edges: the trace's `uses`, the maps, the proposed foreign keys and dimensions, and the request to each system the change touches. Two layers, today and after, with the differences marked.
- **The dry run:** pick a scenario and step through it. Each step shows its label and both runs' values, today and after side by side, ending at the outputs that differ. Values come only from the sandbox trace.
- **Where:** a Flow view on Simulate and on the Contract page, labelled in plain language; an image or JSON in Export later.
- **Checked by code:** every trace node is in the graph, and every node is reachable from the request (`flow_valid`, §10).
- **The cut line:** first to go (§ Tasks); the trace format stays, since it costs nothing extra.
- **G9, the flow shape the Contract page expects** (the page renders it once `ContractOut.flow` carries it, and an empty state until then):
  - `flow: {nodes, edges, steps}`, the flow of the simulation the contract pins.
  - **A node:** `{id, label, kind: request | data | logic | output, system_id: <contract system id> | null, system: <where it lives, in words, e.g. "ERPNext · pricing_rule.py">, object: <its name in the app> | null, shape: <e.g. "Boolean, by Customer"> | null, column: 1–4, row: ≥ 1, change: new | changed | null}`. Columns are the request and its data, the system logic, the planning objects, and what changes; `system_id` is null for the request and the outputs.
  - **An edge:** `{from, to, new}`, where `new` is a path only the change adds.
  - **The dry run:** `steps: [{scenario, steps: [{node, today, after}]}]` in dry-run order, `today` and `after` display strings built by code from the as-is and to-be runs' trace values and outputs, formatted as the outputs are (money from integer cents), never model-written.

### 4. Variance, shown; the canonical run; pinning

**§12 (accepted 17 Nov)** replaces the vote and the canonical run with per-system picks (§12.7) and a close call asked as a question (§12.8). Pinning, re-runs, the fingerprint and Keep are unchanged.

- **The k runs execute on the same frame and records,** so each scenario × system cell has k outputs. A cell reads **agreed** (3 of 3), **majority** (2 of 3, the dissent shown) or **models disagree** (no majority).
- **The canonical run** is the one that matches the majority on the most cells, then the first that passes every check. Simulate shows the agreement per cell, the share of agreed cells (E13's figure), and each run's code behind Show more.
- **The contract pins** `simulation_id`, the canonical run and the sha256 of its code. The owner's `behaviour_approved` gains `simulation_id`, so the owner approves what they saw.
- **A re-run** (`rerun_simulation`) makes a new `simulation` row for the same fingerprint. It changes nothing once a contract exists for that fingerprint, because the build is idempotent on the fingerprint.
- **The fingerprint stays deterministic:** `current_fingerprint` hashes the decisions in force plus `example.inputs`, unchanged.
  - **Kept out of it:** sandbox outputs, generated records and PROTOLAB's code. They're pinned to the fingerprint (simulation rows per fingerprint), never the reverse, so variance never supersedes a contract.
  - **On a CR with no `example` rows** (every demo CR until a keep), the fingerprint covers the decisions alone.
  - **Generated and read records never write `example` rows;** they live only on the simulation. Only a person's explicit Keep writes one (below).
  - **A changed decision moves the fingerprint,** and that reruns PROTOLAB.
- **Keeping a record** (a user's record from Try your own can join the contract's scenarios):
  - **Try your own** (`POST …/simulation/try`) runs every run's code on one record the person types, validated against the frame's `record_schema` (422 otherwise). No model call; nothing stored.
  - **Keep this scenario** (`POST …/simulation/records`) stores it as an **`example` row for this CR**, PRD 02 §4's examples slot ("the business picks or corrects"). Migration `0011` adds a nullable `example.cr_id` (FK `cr`, ON DELETE CASCADE; null is a seeded, project-wide example); `list_examples(project_id, cr_id)` returns `cr_id IS NULL OR cr_id = :cr` and `bundle` passes `cr.id`, so a keep moves only its own CR's fingerprint. The row: `id = kept:<cr_ref>:<sha256 of the record's canonical JSON>` (`put_example`'s upsert makes a double click a no-op), `kind = "kept"`, `inputs` the record, `readings = []`, `exercises = []`, `source = "kept:<simulation id>"`, and the person's title (≤ 80 characters). Every engine path skips `kind = "kept"`.
  - **The fingerprint moves through the existing path:** `current_fingerprint` already hashes `example.inputs`, so `settle` supersedes a contract in sign-off and resets its signatures, and signers re-sign what changed. Nothing in `current_fingerprint`, `settle` or `reopen` changes.
  - **Who and when:** any editor on the project, so anyone signed in as an editor keeps a record; the confirm says a keep resets signatures; in `in_business_review` or `awaiting_approvals` with the current simulation `ok`. After `approved_for_dev`, 409 "The contract is signed; open a new request to change it". **At most 10 kept records per CR** (409 past it). `# Note:` no removal; a `DELETE` would move the fingerprint the same way.
  - **Untrusted input:** validated against `record_schema`, and sent to later frames delimited as data.
  - **The re-simulation reuses the code, with no model call.** A simulation row carries `basis`, the fingerprint computed without kept rows. When the latest `ok` simulation's `basis` equals the current one (only kept records changed), `prototype` copies its frame and runs, appends the kept records as scenarios ("Added by <person>"; checks 3 and 5 skip them, and they're never dropped), runs every run's code on them, and recomputes the cells, the canonical run, the guess sweep and pricing by code. **A keep costs sandbox time only,** and the judge sees the figures Try your own showed; a full re-simulation per keep (about $0.90 each, $9 at the cap) would break E10's $5. No debounce is needed: the job key `prototype:<cr_id>` collapses keeps made while one is queued. When a decision changes as well, the full re-simulation takes the kept records as fixed records.
- **As built:**
  - **Remove exists** (design gap G6): `DELETE …/simulation/records/{example_id}`, any editor, with Keep's states and 409s plus 404, and a `record_removed` event; it moves the fingerprint through `settle` as a keep does. The "no removal" ponytail above is gone.
  - **Who kept it:** the `example` row has no person column, so a `record_kept` event (`data: {example_id, simulation_id, kind}`, by `person:<id>`) carries the person and the scenario kind; `core/cr/kept.from_bundle` reads it. A kept scenario is code's: ID `K-` plus 8 hex digits of the example's hash, the person's title, no claims, so check 5 never drops it.
  - **The re-run with no model** is `core/cr/prototype/reuse.py`: when the CR's latest `ok` simulation has the current `basis` and another fingerprint, its frame takes the current kept records in place of the earlier ones (`kept.with_kept`) and every run's code runs again; Run again at the same fingerprint stays a full run. Migration `0014_simulation_basis` adds `basis` (0011 didn't). The job logs `simulation.run` with `reused`.
  - **A full run** sends kept records as `<kept>`; check 2 no longer requires the frame to copy them back, since code adds them and their scenarios after the frame. The frame's cap of 40 counts only its own records; a stored frame may hold up to 10 more.
 listed with its reason and visible to every signer. It never blocks signing.

### 5. The guess check, generic (code; `core/cr/guess.py` is the request loop's)

**§12.9 (proposed 17 Nov)** changes the noise rule (each run against its own baseline), and §12.8 adds close calls to the same one round.

- **When:** at the end of `prototype.simulate`, with the CR in `in_business_review`.
- **What counts as a guess:** a to-be param with source `assumed` is a guess when one of its alternatives changes an output **beyond the noise**.
  - **The sweep:** the job runs every k-run's to-be code with each alternative value, on every scenario.
  - **Numeric outputs:** a change counts only when the alternative's range across the k runs doesn't overlap the baseline's range. Noise alone never asks a question.
  - **Other outputs:** a change counts only when all 3 runs agree on a value other than the baseline's majority. A 2-of-3 majority is noise.
- **A hard cap, so the demo can never loop:** at most **one guess round per CR**. After it, a still-assumed param that matters becomes a finding naming it (the cut-line behaviour), and the contract lists it as "assumed, not decided". Bound params (§3, check 7) stop renames from re-asking.
  - A param that changes nothing is listed "Not exercised".
- **What LOGIQ asks:** the sweep runs **in the simulate job before `asking.ask`**, which stays synchronous and network-free. Each guess becomes one `asking.Draft`:
  - `key="rules.<param>"`, which is stable, so asking once dedupes it;
  - its alternatives as options, each carrying its consequence from the sweep: the scenario, the figure, and its spread across the runs;
  - `needs_authority=True`, `blocking=True` and `detector="guess_check"`;
  - a `why` naming the scenario and its outputs.

  It's asked through `asking.ask` as `agent:LOGIQ@<version>`, and `loop.reopen` moves the CR to `awaiting_answers` in the job's transaction.
- **The answer closes the loop:** `settle`, then `ready_to_explore`, then `explore` (its readings are reused when no commit moved), then `in_business_review`, then `simulate` again.
- **Approve's 409 is only a backstop:** it reads `simulation.guessed`, with no sandbox call in the request. A cite to the as-is code means "unchanged from today", not a guess.
- **As built:**
  - **Where:** `core/cr/prototype/guess.py`, not `core/cr/guess.py`. It needs only the sweep's rows, which exist in the job, so no sandbox call happens outside `core.cr.prototype`.
  - **The sweep:** `sweep_plan` puts assumed params beside open questions' params, after the claimed ones. `sweep_rows` emits their rows keyed `rules.<param>`, with option `"0"` being the value the frame simulated.
  - **Comparing to the baseline:** each output, scenario and system is compared with option `"0"`. A run that failed on either side counts as noise.
  - **In `store.finish`'s transaction** (the CR locked, still simulating at the started fingerprint):
    - the check asks the round's guesses;
    - `simulation.guessed` is stored;
    - `options.price` prices every open question from the sweep, a guess question under its new label (the request loop's §8.7 call, now wired);
    - `loop.reopen` runs when a guess was asked.
  - **Who answers: the requester for now.** The question has `needs_authority=False`, not `True`: ADR 0014 replaces the fixed roles with departments and routes it then.
  - **The round:** it counts as used once the CR has any `guess_check` question.
    - A param counts as `not_exercised` only when every comparison had all k values. A failed run, or the sweep's cap, leaves it `unresolved`.
    - A base with no strict majority is noise.
  - **Typed answers:** each option stores its typed `value`, and `inputs.decided` binds the chosen one, or a number typed into "other". Check 7 stays exact on the typed value.
  - **Scope:** a guess question's scope is `{"cr": <id>}`. The model named the param, so its answer is never reused by another CR.
    - A question that still lands `reused` (a decision in force on the same key with an open scope) runs `loop.settle`.
    - PROTOLAB is then queued again.
  - **Locking:** `finish` locks the CR before writing the ledger rows. A CR with no stored fingerprint gets the run's fingerprint, so the options are priced.

### 6. Conformance and act 6 (`core/cr/conformance.py`, pure)

- **A cell** is a scenario × system: that system's canonical as-is output against the contract's to-be output, which is that system's draft assertion for the scenario (§3b). Owners and consumers are checked alike. Its status is pass or fail; a failing cell names the decisions whose params differ. A cell is `not_run` when that system's runs disagree, or its sandbox call failed.
- **Proposed structure:** a system whose canonical to-be reads a proposed object is `not_run` ("waits for proposed <object>") instead of failing, until a later read shows the object: the table list after Sync, a model revision's structure, or a fix branch's commit. Then code compares what exists with what was proposed (name, type or format, keys, dimensions): a difference fails the cell with the diff; a match runs it as usual.
- **Every cell's evidence:** the cited lines or formulas, and both execution traces.
- **The matrix** is computed when the simulation runs, shown on Simulate before signing, frozen into the contract at the close step, and re-run on Run checks. No model runs at close.
- **As built:** a cell's figures are the ones Simulate showed: the matrix's shown outputs (the majority's), even where the canonical run dissents; a `not_run` cell carries `reason` (`disagree`, `failed` or `left_out`). **Run checks** (`run_conformance`) answers **200 with `ContractOut`**, synchronously, from the stored simulation; step 5's re-derivation at a newer commit will answer **202**, and the page polls `get_contract`.
- **Act 6:** a fix commit lands on a branch of **our own ERPNext fork**, and its connection's scope follows that branch. **Run checks** sees a newer indexed commit and enqueues `rederive(cr, system)`: it syncs, takes the same symbols at the new commit, makes k as-is derivations on the contract's frame, and re-runs the cells. The fixed system turns green.
- **No separate reader:** PROTOLAB's as-is derivation is the reader, and `crosscheck` is one of its k runs (two runs under §12.9).
- **As built:**
  - **Detection** (`rederive.stale`, pure half in `core/cr/rederive_checks.py`): a signed contract's code or planning system whose resource the index holds (`connection.sync`, status `ok` or `unchanged`, on a switched-on connection that needs no reconnect) at another commit or revision than the one last read (its latest re-derivation's, else the pinned simulation's). Nothing new answers 200 from stored data, as before; a later 200 keeps every re-derived system's cells (`rederive_checks.overlay`).
  - **Run checks** answers **202 `ContractOut`** while any system is stale or its job is pending: the contract as it stands, `conformance.rederiving: [{system, commit}]` (the commit the pending job reads, from the queue; never stored); `get_contract` reads the same from the queue, whatever the job's own sync says, so the page polls until it's empty. A queue that can't be read gives `[]` and a `queue.pending_failed` warning, never a 500. Still 409 before `approved_for_dev`; editors and above.
  - **The job** (`core/cr/rederive.py` and `rederive_read.py`, key `rederive:<cr>:<system>`, one at a time per system so an older commit never lands after a newer one, the commit an argument, on the main queue): `enqueue_syncs` and a poll until the resource isn't busy (exploration's wait); the same refs read at the new commit (`TextIndex.lookup` through `impact.by_ref`; planning, the plan graph's line items); 3 runs of PROTOLAB's Logic (`pipeline.derive_runs`, no sweep) on the contract's pinned frame and records, checked and kept on the **as-is half only** (`derive.as_is_only`: a to-be problem never refuses an as-is that passes), a connected database's `row:` records stripped from the prompt (`derive.without_rows`) and run in the sandbox. The runs **vote on the as-is alone** (each to-be set to the contract's expected outputs), and waits come from the pinned canonical to-be. That system's cells are replaced in place, with `rederived [{system, commit, code_hashes, at}]` and a `conformance_run` event (`data: {version, system, commit, pass, fail, not_run, waits_structure}`); the runs' ledger rows go first, in their own transaction. No new table.
  - **End states:** a system whose last re-derivation is that commit is left alone (a revert, A then B then A, re-derives). Symbols byte for byte the pinned ones keep the pinned cells, with no model call. Symbols gone at the new commit read `not_run` with `reason: refs_gone`. Refused logic reads `not_run` with `reason: refused`, unless a run failed with a provider error. A failed sync, an index not on this worker, the sandbox down or provider errors store nothing (logged at warning), so the next Run checks queues it again.
  - **Proposed structure:** a proposed line item the planning graph now holds (the planning system's own model; for a code system, any model) and that matches (format kind and list, dimensions) is no longer proposed, so the as-is reads it as a field (with the scenario's `sets`) and the cell runs; one that differs fails its waiting cell with `diff` and the decisions that need it in `breaks`. `# Note:` proposed columns wait for ADR 0013's table list; a code system waiting on a line item is re-checked only when its own commit moves.
  - **The demo's fix branch:** the code sync takes the default branch's head (`iq_github`), so "the scope follows that branch" is the fork's default branch set to the fix branch (or the fix merged into it), then Sync now on the connection, then Run checks. `# Note:` a per-scope branch is an SDK and scope change.
- **Gone from the earlier draft:** `system_model`, the seeded systems and the sync-middleware repo.

### 7. Data: migration `0011_simulation`

| Table | Columns |
|---|---|
| `simulation` | `id` (`SIM-0001`), `org_id`, `cr_id`, `fingerprint`, `basis` (the fingerprint without kept rows, §4), `started_at`, `ended_at`, `outcome` (ok, no_logic, schema_invalid, error; `no_logic` is an outcome, not an error: no system holds the logic, with a finding naming what was read, migration `0012`), `error_kind` (`abandoned` when a dead worker left it running past its job's timeout), `frame jsonb`, `records jsonb` (with each record's source) and `record_source` (the sources used: `generated`, `connection:<id>`, `kept`), `runs jsonb` (each: the model alias, the logic per system with its code hash, outputs and `reads` per cell, the trace, failures), with `proposed` inside `frame`, `cells jsonb` (agreement and canonical outputs), `canonical int`, `guessed jsonb`, `agent_run_ids uuid[]` |
| `contract` | PK (`cr_id`, `version`), `org_id`, `fingerprint` (unique per CR **among versions not superseded**: a partial unique index `WHERE status <> 'superseded'`, so a fingerprint that comes back builds a new version, and signatures are per version), `simulation_id` (FK, ON DELETE RESTRICT), `code_hash`, `proposed jsonb` (per system, with its sha256, §3b), `drafts jsonb` (per system: kind, changes, assertions, why, decisions), `behaviour jsonb` (statement, outputs per scenario), `params jsonb` (each with its source), `decisions jsonb` (the capture), `signers text[]`, `consulted text[]`, `status` (`in_sign_off`, `signed` or `superseded`), `conformance jsonb` (the cells, plus each re-derivation's commit and runs), `conformance_at`, `created_at`, `signed_at` |
| `example` | gains a nullable `cr_id` (FK `cr`, ON DELETE CASCADE): null is a seeded, project-wide example; set, a kept record (§4). The PK stays (`project_id`, `id`). |

Signatures are `contract_signed` events. The downgrade drops both tables and the column.

### 8. Seams with the CR loop

#### 8.1 Transitions
No change to `machine.py`; every move goes through `loop.move`.
- `in_business_review → awaiting_approvals` in `contract.approve`.
- `→ needs_clarification → awaiting_answers` through `loop.reopen` (the guess check, and a dispute).
- `awaiting_approvals → in_business_review` in `settle`, on a fingerprint change.
- `awaiting_approvals → approved_for_dev` in `loop.close_signing`.

#### 8.2 Approve
- **`core/cr/contract.approve(session, cr, person, fingerprint, simulation_id)`** holds the body; the route stays thin.
- **Order:**
  1. **Every refusal before any write:** 403 when the caller isn't the owner; 409 for a stale fingerprint; 409 "PROTOLAB is still simulating" until the current simulation is `ok`; the backstop guess check, which reads `simulation.guessed`, with no sandbox call.
     **A simulation that didn't hold is never approved** (CR-1061, 21 Nov): `core/cr/held.held(row)` is code's verdict on read. k = 3: some cell of the request's own scenarios (inherited `I-` cases aside) is `agreed` or `majority`. Two runs: some pick isn't `left_out` (`single` counts, §12.2 step 6). `simulate.approvable` offers nothing from one (`simulate.unheld` tells it apart from no simulation), Approve answers 409 `simulation_not_held` (`approval.SimulationNotHeld`), and `contract.check` and `build` refuse it as the backstop.
  2. **The event:** `behaviour_approved {fingerprint, simulation_id}`.
  3. **The build:** idempotent, whenever no contract exists for this fingerprint.
  4. **The move.**
  5. **One commit.**
- It reads the **simulation**, not `simulate.behaviour`, which stays for seeded projects.

#### 8.3 Signing
- **`close_signing`:** it guards on status first; on `TransitionError` it logs `contract.waiting` with a count only, and `waiting_on` comes from `ratify.unapproved`, including the case where nobody holds the role. On success: `mark_signed`, the `final` risk, the frozen conformance.
- **No signers:** a contract whose RACI marks no `signs` role (Very Low risk) is complete as built. `approve` calls `close_signing` right after its move, an empty `signers` counts as fully signed, and the stated gate still holds it until the department approves. The owner's behaviour approval is the intent approval (03 §3); there's no owner signature on top. The page says "No signatures needed at this risk level".
- **It runs synchronously inside the answer request,** and it's pure and stays so.
- **Imports:**
  - `core.cr.conformance` imports only row types, never `loop`, `contract`, `views` or repos;
  - **amended at build:** `loop.close_signing` calls `contract.finalize(session, cr, contract)` (signed, the `final` risk, conformance frozen), so `loop` imports `contract`, and **`contract` never imports `loop`** (an import contract);
  - `contract.approve` moves to **`core.cr.approval`**, which imports both `loop` and `contract`;
  - `contract_view` and `for_you` import `contract`, never the reverse;
  - **`core.sandbox` is imported only by `core.cr.prototype` (Try your own included), `core.cr.rederive` and `core.cr.guess`'s pricing;**
  - `core.cr.flow` is pure and imports only row types, as `conformance` does.

#### 8.4 Resets
- **`settle`:** supersede, then back to review, then `loop.reopen` if any blocking question isn't settled.
- **`answers._reopen` becomes `loop.reopen`.**

#### 8.5 The queue
- **`prototype.enqueue_if_needed(cr)`** runs after each caller's commit: `explore`, `answers.answer`, `answers.resolve`, `understand`, `rerun_simulation` and `keep_record`, with `recover` as the backstop.
- **`rederive`** is enqueued by `run_conformance`.

#### 8.6 Cards
- **For you:** `SignCard` and `ContractCard`.
- **`WaitingCard`:** the unsigned roles.
- **People:** "Signs contract v3".
- **The Contract tab:** reads `get_contract`.

#### 8.7 Paths that read `example` today (the request loop checked `811a302`); the seam is `core/cr/pricing.py`
**`pricing.consequences(cr, options) -> {option_id: {figure, unit, spread, changed_share, simulation_id, fingerprint}}`** is filled from the current simulation's runs once one exists, and null before. When a run finishes, `prototype` stores the consequences on the open questions' options; nothing is priced at ask time.

- **Accepted for the MVP, stated plainly:** a simulation runs only in `in_business_review`, which comes after every blocking question is settled. **The Clarifier's and Explorer's blocking questions never get consequences or a non-zero rank.**
  - While a CR clarifies, ranking falls back to today's tie-break (`seq`).
  - "What this means" appears only after the first run, on questions still open then (non-blocking ones, the guess check's, and anything asked during business review).
  - The frame maps open questions' options too (`source: {question, by_option}`), so those get priced.
- **Stale consequences:** each consequence carries its `simulation_id` and `fingerprint`. A card hides a consequence whose fingerprint isn't `cr.fingerprint`, and says "Figures from an earlier version" when no current one exists.
- **The sweep cap:** pricing options costs options × scenarios × k runs, so it's capped at **6 options, 50 scenarios (40 generated plus 10 kept) and k = 3**, which is at most 900 sandbox calls a question, batched 500 calls to a request. It runs **in the same job, after the guess sweep**, so `prototype` makes one pass. Options past the cap are unpriced.
- **The API** (`make gen-api`): `QuestionOut` gains `rank: float` (0–1) and `consequence_unit`. `money_at_stake_cents` (`views.py:105`) stays, and is null unless the unit is money. The fields go in `tab_schemas.py`, since `schemas.py` is at 398 lines. The web's money-at-stake wording handles other units ("changes 12 of 40 records · leave days").

| Path | Today, with no example | Replaced by |
|---|---|---|
| `simulate.behaviour` → `approve_behaviour` | None, so 404, and Approve is impossible | The behaviour, its outcomes and its statement come from the current `simulation` row (§8.2). The engine path stays for seeded projects only. |
| `options.priced` (through `asking.draft`) | Every consequence is null | `pricing.consequences`, written onto the questions when the run finishes |
| `views._spread`, `loop._spread` (money at stake) | Always 0, so every question ties | **A unit-free rank:** the share of generated records whose outcome changes between the options (0–1), then the relative spread `(max − min) / max(\|baseline\|, 1)`. Computed by code from the run, with no unit conversion. Money keeps absolute cents for display only. Before a run, the rank is 0, as today. |
| The business-review card (`views.py:197`) | Never shows | It shows when the current simulation is `ok`, pointing at Simulate |
| `expense.py` (Finance's card, ADR 0008) | 404 | Shown only when a run's outcome is money that maps to an expense; otherwise hidden, with no error |

#### 8.8 Files the request loop changes
- **Changed:** `loop.py`, `answers.py`, `understand.py`, `explore.py`, the new `guess.py` and `pricing.py`, `asking.py` and `options.py`, `views.py`, `for_you.py`, `tab_schemas.py` (`rank`, `consequence_unit`), `expense.py` and `bundle.py` (the touched systems are the contract's `systems[]`, §9), the thin route in `api/crs.py`, `raci.py`, `worker/main.py`, `tests/test_routing_edges.py`, and in `web/features/requests/`: the question card's consequence and stale state, the money-at-stake wording for other units, and the generated schema.
- **For Keep:** `bundle.py` and `core/db/repos/examples.py` (`list_examples(project_id, cr_id)`), and every engine path skipping `kind = "kept"` (`simulate.py`, `options.py`, `expense.py`, `views.py`, `core/api/simulate.py`).
- **ADR 0013's SDK and plugin:** `Connection.render_schema(proposed) -> {ddl, checks}` (§3b).
- **Unchanged:** `run_state.py`, `ratify.py`, `departments.py` and `machine.py`.

### 9. API and UI

| Route | Shape |
|---|---|
| `GET /api/crs/{id}/simulation` (`get_cr_simulation`) | `CrSimulationOut` (named so beside the commission what-if's `SimulationOut`) `{id, state, at, error_kind, statement, record_schema, outputs, params [{name, value, source}], scenarios [{id, kind, title, provenance, field_provenance, record, exercises}], systems [{id, label, kind: code\|planning\|database, commit, role: owner\|consumer, structure: agreed\|disagree}], proposed [{system, objects}], cells [{scenario, system, as_is, to_be, agreement: agreed\|majority\|disagree, votes, trace}], agreement_share, runs [{model, ok, code_hash}], asked [label], flow {nodes, edges}}` (the flow derived on read, §3c) |
| `POST /api/crs/{id}/simulation` (`rerun_simulation`) | Returns 202. The requirement owner or an org admin (as ADR 0008 §6's Run again) |
| `POST /api/crs/{id}/simulation/try` (`try_record`) | Body `{record}`; returns the cells for it across every run. Any project member; no model call, nothing stored; 409 unless the current simulation is `ok`, 422 on a record that fails `record_schema` |
| `POST /api/crs/{id}/simulation/records` (`keep_record`) | Body `{record, kind, title, simulation_id}`; returns 202 with the example's ID. Any editor; 409 for a stale `simulation_id`, the state, a signed contract or the cap of 10; 422 on the schema (§4). It calls `settle` in its transaction, then `enqueue_if_needed` |
| `approve_behaviour` | Body `{fingerprint, simulation_id}` (§8.2) |
| `get_contract`, `sign_contract`, `run_conformance` | As in the earlier draft, with `params` in place of engine rules, `systems[].source` as `code@<sha>`, `formulas@<revision>` or `schema@<sync>`, and `ContractOut` gaining `drafts [{system, kind: code\|planning_formula\|planning_model\|db_schema, target, changes, assertions, why, decisions}]` and `proposed` per system |
| **Systems touched** (`ContractOut`, built with the contract) | `systems[]` gains `roles` (any of `change_target`, `consumer`, `data_source`, `new_structure`), `touched [{ref, kind: function\|table\|column\|module\|line_item\|proposed}]`, `change_kinds`, `assertion_count` and `conformance {pass, fail, not_run}`; plus `untouched [{system, why}]` for connected systems the change doesn't touch. **All derived by code from the pinned simulation** (the cites, the maps, the drafts, the proposed structure and conformance), never model-stated. **It is the same list as risk's "systems touched"** (03 §2.3): the re-score reads it, so the contract and the risk can't disagree |

- **As built:**
  - **Try your own runs on the worker,** the only service on the sandbox's network: `try_record` checks the record in the api (409, 422), then enqueues `prototype.try_job` on a `trial` queue (its own worker, two at once) and waits through `queue.call` (enqueue, then a hard 20 s cap; the job's timeout is 5 s longer, its record lives 60 s in Redis). 200 with `{simulation_id, cells}`, 504 "Try took too long" (the job is aborted), 503 when the queue, the worker's sandbox or the job fails. The job never raises (saq would log its arguments, a person's record).
  - **`DELETE …/simulation/records/{example_id}`** (`remove_record`): see §4.
  - **`CrSimulationOut` gains:** `can_rerun` (the owner or an admin, in business review); `systems[].roles` (by `contract_drafts.roles`, the contract's own function) and `systems[].drafts` (the structural drafts rendered from `proposed`, G5: the planning-model change list and the database stub); `scenarios[].example_id` (a kept record's, for Remove); `proposed` (`[{system, objects, sha256}]`, as `ContractOut`'s, by `contract_drafts.pins`); and `flow` (§3c). **`ContractOut.flow`** is its pinned simulation's.
  - **The flow's money** reads as the web shows it, from integer cents only: `$4,066.00`, `-$214.00`, `€`, `£`, else the currency code.
- **The generic Simulate tab** replaces the readings table for projects with no examples. It has:
  - scenarios × systems with as-is → to-be per output;
  - the agreement mark (3/3 · 2/3 · disagree, with an icon and a label, never colour alone);
  - the provenance line;
  - the params with their sources;
  - "Run again";
  - each run's code behind Show more;
  - **added 15 Nov:** "Keep this scenario" in Try your own, saying signers will sign again when a contract is in sign-off; provenance "From <model>" (planning), "Added by <person>", and per field "Generated for proposed <object>"; a system's role (changes, or consumer) and "the runs disagree on the structure"; the proposed structure per system marked new; drafts per system as "Changes" plus "Assertions", with their kind; a cell "waits for proposed <object>"; the contract's systems touched, each with its roles, objects, change kinds, assertion count and conformance counts, and the connected systems untouched with why; and the Flow view with its dry run (§3c), also on the Contract page.
- **The Contract page** keeps its approved layout; the matrix columns are the systems, labelled by commit or revision. A re-derived system's `source` names the commit act 6 read; a cell gains `diff` (a proposed object found but different) and the reasons `refused` and `refs_gone`.
- **As built:** `run_conformance` returns `ContractOut` with 200 from stored data, or 202 while act 6 re-derives at a newer commit (§6's step 5 note; `conformance.rederiving`, polled through `get_contract`); `get_cr_simulation` takes an optional `simulation_id`, so the Contract page reads the simulation its contract pins after newer ones exist (404 unless it is the CR's); a kept record's provenance is `kept:<person id>` with `added_by`; `VersionOut` gains `reason {added, removed, decisions, by}` and `superseded_at` (from `contract_superseded`, `data: {version}`).

### 10. Evals (`evals/protolab/`; local paid runs; three runs before calling a regression)

**§12.10 (proposed 17 Nov)** redefines `repeat_consistency` across eval runs, adds the Evaluation eval set and its metrics, and measures `claims_hold` on the picked runs.

**`simulate.evalset.json`, 21 dev cases across domains,** with recorded slices and line items from our fork and the Anaplan sandbox:
- commission CR-1042, with the engine as oracle;
- ERPNext pricing rules, sales tax templates, stock valuation (FIFO against moving average), leave allocation, and payment-terms due dates;
- an Anaplan formula change;
- a requirement no system implements (expect a finding);
- adversarial cases: an instruction in the Jira text, and one in a code comment;
- code that tries a socket, `/etc/passwd`, a fork, an endless loop or 10 MB of output;
- **added 15 Nov (7 cases, 21 in all):** a planning-model change only; a database-schema change only (a new column); all three kinds, with a new table and a new planning module; a new table; a new planning model; logic owned by code with the plan as a consumer; logic owned by a plan formula with code as a consumer. The two plan-owned cases expect zero code and database drafts.

**`simulate_held_out.evalset.json`:** 8 cases in other domains (two added 15 Nov: one needing new structure, one owned by planning), with their sha256 recorded before any run.

**Metrics (all code):**

| Metric | Gate |
|---|---|
| `figures_from_execution` (no output figure without a sandbox result) | 1 |
| `cites_valid` | 1 |
| `literals_cited` | 1 |
| `runs_ok` | ≥ 0.9 |
| `claims_hold` | ≥ 0.9 |
| `oracle_match` on commission | 1 |
| `as_is_fidelity` on hand-labelled records for the fork's cases | ≥ 0.9 |
| `sandbox_escapes` | 0 |
| `repeat_consistency` (agreed cells, PRD 08's E13) | ≥ 0.95, reported per domain |
| `drafts_on_owners` (no draft on a non-owner without a stated new-data reason) | 1 |
| `draft_kinds` (the expected kinds per case) | ≥ 0.9 |
| `structure_match` (proposed objects by name and type against the labels) | ≥ 0.9 |
| `assertions_from_runs` (every figure in an assertion is a run input or output) | 1 |
| `flow_valid` (every trace node in the graph; every node reachable from the request) | 1 |

**Mapping cases for the connected source:** 4 dev and 2 held-out frames against the recorded schema of ADR 0013's test database. `map_valid` = 1 (every mapped column exists with a compatible type); `rows_found` ≥ 0.9 of scenarios. **The planning source gets the same set:** 4 dev and 2 held-out frames against a recorded planning fixture (the sandbox model's structure and cell payloads, codes only, in the plugin's `recorded/`), with the same two metrics and a priority check (both sources read, the more relevant first).

**E12** = every contract param has a source and is not `assumed`, gated at 0. A param assumed after the guess cap counts (resolved row 13).

### 11. Cost per CR (list prices in `config/models.yaml`)

**§12.11 (proposed 17 Nov)** has the cost under two generators and an evaluator: about the same in total, with about a third less Claude spend.

| Item | Claude |
|---|---|
| The frame, about 15k in and 6k out (plus about 3k for a connected database's table list, about 2k for the planning map, and about 2k out for proposed structure) | about $0.22–0.25 |
| The logic for 2 systems × 2 runs on `workhorse`, about 12k in and 4.5k out each (the trace and the change verdict) | about $0.56 |
| Act 6's re-derivation, 3 runs (2 `workhorse`, about $0.26, plus 1 `crosscheck` on Gemini, about $0.03–0.05) | about $0.26 |
| Retries, about 30% | about $0.32 |
| **Total for one simulation plus act 6** | **about $1.40** |
| A second simulation after a fingerprint change (the guess round's answer, a changed decision; at most one guess round) | about $1.05 |
| A kept record (§4), Try your own, the flow, the assertions and the rendered drafts | no model call |
| **A typical CR with one re-simulation** | **about $2.45** |

The `crosscheck` runs cost about $0.10 to $0.15 of Gemini. Both are within E10's $5. The option sweep and the record reads cost sandbox and database time only. A dev-set run costs about $25–32 locally (21 cases plus the planning mapping set). Sandbox time is negligible.

### 12. Two generators and an evaluator (amendment, accepted 17 Nov)

**Replaces k = 3** in §3 (the Logic), §4 (variance and the canonical run), §5 (the guess check's noise rule), §6 (act 6's runs), §8.7 (the sweep cap), §10 and §11. Everything else in this ADR stands.

#### 12.1 Why, and what the user gains

- **The problem:** two runs on `workhorse` plus one on `crosscheck` give correlated majorities: the same model agreeing with itself. A 2-of-3 "majority" is often Opus twice.
- **The paid evidence (17 Nov, PROTOLAB 0.3.1, `SUBSET=5`, three runs each):**

  | Setup | Cost | Run 2 lost after its retry | Gates met | Why |
  |---|---|---|---|---|
  | `workhorse` × 2 + `crosscheck` (today) | $11.65 | 0 of 15 | 2 of 3 | The two `workhorse` runs agree with each other |
  | Sonnet 5.5 as run 2 | $8.98 | 4 of 15 | 0 of 3 | Run 2 too unreliable |
  | Gemini 4 Carbon as run 2 | $9.90 | 1 of 15 | 0 of 3 | `repeat_consistency` 0.69 and `claims_hold` 0.875: different models disagree more, so a vote of three fails |

  Across the nine runs, `workhorse` lost 2 of 58 runs after its retry and `crosscheck` lost 3 of 43. With different models, voting punishes honest disagreement. A vote can't tell which reading is right; it only counts heads.
- **The decision:** two generators on different models, each writing its own cases and its own logic; code gates both; an evaluator scores them per section; code picks per system, or combines where that is sound; a close call goes to the business.
- **What the user gains:**
  1. **More edge cases.** Each generator writes its own scenarios, and both programs run on all of them, so every edge case is checked by two independent programs.
  2. **The best output per system,** from whichever run scored higher, not from the model that happened to be run twice.
  3. **An auditable reason for every pick:** the scores and reasons are stored and shown under it.
  4. **Real disagreements surface as questions,** with both readings and their sandbox figures, instead of being outvoted.

**Rule check: no rule broken.** The evaluator writes no code and states no figure: its scores are small integers on the fixed rubric below, and its reasons pass check 8. Every figure is still a sandbox output (rule 3). Every model is an alias. The evaluator never sees an alias or a vendor, and no read row reaches it.

#### 12.2 The run shape

1. **Run 1's frame** (`Frame`, on generator 1, unchanged from §3): the skeleton (record schema, outputs, params, proposed structure, statement), plus Run 1's records, scenarios and any `record_query`. Checks 1–3 and 7–9, with one retry.
2. **In parallel, once the frame is accepted:**
   - Run 1's Logic per system, on generator 1;
   - Run 2's Logic per system, on generator 2;
   - **Run 2's cases** (`Cases`, on generator 2, §12.4): its own records and scenarios, written against Run 1's skeleton.

   No step waits on another, so the only added latency is the evaluator's (§12.11).
3. **The union, built by code** (§12.4): Run 1's scenarios, Run 2's accepted cases and the kept records, with duplicates dropped.
4. **The sandbox:** both runs' programs run on every record in the union. That includes each read scenario's generated fallback, so the evaluator has outputs it may see. The one execution retry is unchanged (§3), and its error may now come from one of Run 2's records.
5. **The code gates, per run and per system, as hard gates:** cites, the AST lint, the trace, figures from execution (checks 1, 2, 4 and 8), and the drafts (check 6). A run that fails a gate after its retry is out for that system before the evaluator sees it. A draft that check 6 refuses is dropped, and the run stays in (§3b).
   - **As-is fidelity on real records stays an eval gate** (§10, on hand-labelled records), not a runtime one: at run time no record carries today's true output. A read row holding a stored output would make it a runtime gate. That is later, and not in this amendment.
6. **If only one run passes a system:** that run stands alone, and its cells read `single` ("one run, not cross-checked"). **No reserve third run for the first release**. The eval's `single_systems` measures the share; a reserve is added if it passes 10% (5 of 101 `workhorse` and `crosscheck` runs failed after their retry on 17 Nov, about 5%).
7. **The evaluator** (§12.5–§12.6): two calls, with the A and B labels swapped between them, each scoring every system with two passing runs.
8. **The pick, by code** (§12.7): per system, the higher-scoring run on substance; a close call becomes a question (§12.8). Then check 5 runs on the picked runs, then the guess sweep and pricing (§12.9), then `store.finish`.

#### 12.3 Roles and models (aliases only)

| Role | Alias | Candidates | How it's chosen |
|---|---|---|---|
| Generator 1 (Run 1: the skeleton, cases and logic) | `workhorse` | Claude Opus 5.5 | Kept: it lost no run in 0.3.1's three runs, and its frame passed most often |
| Generator 2 (Run 2: cases and logic) | `crosscheck` | Gemini 3.1 Pro (preview, today) or Gemini 4 Carbon (GA) | By the step-7 eval: `runs_ok`, `as_is_fidelity`, how often its run is picked, and cost. The default with no eval: `crosscheck` unchanged, with no config change. **As built, 21 Nov:** Gemini 4 Carbon, chosen on PROTOLAB 0.5.0's k = 3 comparison (the 5 regression cases, two runs per model): `runs_ok` 1.0 in both against the preview's 0.933 and 0.867, `repeat_consistency` 1.0 against 0.769 and 0.664, at $2.30–2.64 a run against $3.26–3.54. Its two-run role is confirmed by step 7 **24 Nov:** Gemini 4 Neon: on the live set, Carbon timed out at its 300 s limit, three tries each, on Run 2 of 2 of the 3 cases; on Neon all 3 cases finished both runs and agreed in every cell. |
| Evaluator | `evaluator` (new) | Gemini 3.5 Flash, Gemini 4 Hydrogen, Claude Sonnet 5.5 | By the Evaluation eval (§12.10): accuracy against labelled picks, and bias towards one generator's vendor. Never the same model as either generator |

*As built, 21 Nov: the Evaluation eval chose **Gemini 4 Hydrogen** for `evaluator` (every gate in 3 of 3 runs, about $0.10 an evaluation; Flash passed once at twice the cost; Sonnet 5.5 missed four gates). Results in `core/agents/protolab/README.md`.*

- **Aliases only, everywhere.** `Run.model` holds the alias, as today. The UI shows "Run 1" and "Run 2", with the alias as a secondary label. Only `config/models.yaml` names a provider (rule 9; 06 §2).
- **The evaluator is blind:** it sees runs labelled `a` and `b`, never an alias or a vendor.
- **The new aliases** go into `config/models.yaml` with the eval run that justifies them (the file's header rule). The unmerged `variant` alias on `protolab-sonnet` is dropped.

#### 12.4 Each generator's own cases, and how the frames reconcile

**Decided: each generator writes its own frame, over one shared skeleton from Run 1** (its record shape, outputs, params and proposed structure). Each run writes its own records and scenarios, and code merges them. Two full frames are rejected. A frame has two layers, and only one of them can be per run:

| Layer | Per run? | Why |
|---|---|---|
| **The skeleton:** `record_schema`, `outputs`, `params` (with sources, bound params included), `proposed`, `statement`, `record_query` | **One, Run 1's** | A cell compares two programs only when both read the same field names and the same param names. Bound params must be one set (check 7). Proposed structure is one per frame (§3b) |
| **The cases:** records and scenarios (normal, boundary, exception) | **Each run writes its own** | Records are inputs, so the union is sound, and both programs run on every case |

**`Cases`** is one strict call on generator 2 (`extra="forbid"`; at most 20 records and 20 scenarios; schema in a new `core/agents/protolab/case_schemas.py`).
- **It reads:**
  - the request, the card, the decisions and the open questions;
  - every system's slices or line items;
  - Run 1's accepted frame, with its scenarios and records (no `row:` record).
- **The prompt asks for the edge cases that frame misses:** boundaries on other params, exceptions the cited code handles, and kinds of record it doesn't cover.
- **It returns** `{records: [{id, ...fields}], scenarios: [{id, kind, title, record_id, exercises, sets}]}`. Nothing else: no field, param, output, proposed object or query.

**Reconciliation, by code** (`core/agents/protolab/cases_check.py`, pure). This is the riskiest part, so every rule is a check, not a model step:
1. **Shape:** every record validates against Run 1's `record_schema` (check 2: types, units, enum `values`, decimals as exact text). An unknown field or a missing one is refused. Proposed fields are set only through `sets` (check 9).
2. **Params:** `exercises` name only the skeleton's params or decision labels. Run 2 can't add, rename or re-value a param, so the bound params stay one set (check 7 holds by construction).
3. **Boundaries:** check 3 against the skeleton's param values.
4. **Figures:** check 8 on titles.
5. **IDs:** code renames Run 2's records and scenarios `R2-01` to `R2-20`. A model never picks an ID that collides with `row:` or `K-`.
6. **Duplicates:** a record equal to one already in the union on every field but `id` (canonical JSON, numbers by `same`) is dropped with `duplicate`.
7. **Records only:** Run 2's records are generated, never read. A connected database's rows come from Run 1's `record_query` alone, within §3a's 500-row budget.
8. **Claims:** check 5 runs after the pick, on the picked runs, for every scenario in the union (§12.9). A claim that fails is dropped as in §3; a scenario left with no claim is dropped and logged.
9. **One retry with the problems.** A `Cases` reply still refused after it adds nothing, with a `cases_refused` finding. The simulation goes on with Run 1's cases, and never fails because of it.

- **Caps:** 40 of Run 1's records, plus 20 of Run 2's, plus 10 kept, so at most 70 scenarios. The sweep cap (§8.7) becomes 6 options × 70 scenarios × 2 runs = 840 sandbox calls a question at most, under today's 900.
- **If Run 1's frame is refused twice,** generator 2 writes the skeleton (the same `Frame` prompt on its alias) and generator 1 writes the `Cases`. This is logged and shown ("Run 2 wrote the frame"). Today that simulation would fail.
- **Provenance:** "Generated by PROTOLAB · Run 2's case" beside §3a's labels.
- **Two full frames reconciled after the fact were considered and rejected:** different field and param names can only be matched by a model, and that mapping is a second step no code can verify (Options rejected).

#### 12.5 The evaluator's input: `EvalInput`, typed, built by code, never by a model

One strict pydantic model (`Out`, `extra="forbid"`) in `core/agents/protolab/eval_schemas.py`. It is rendered as delimited data (§3's `data()`, with every tag escaped), never as free prose.

```
EvalInput {
  request: str, card: str,
  decisions: [{label, key, question, value}],              # in force
  params: [{name, value, source}],                          # the skeleton's, bound ones included
  record_schema, outputs: [{name, type, unit}],
  sources: [{system, kind, label, pieces: [{ref, text}]}],  # the slices and line items both runs were sent
  scenarios: [{id, kind, title, by: "a"|"b"|"kept", record, exercises: [str], sets}],
                                                            # the union; a read scenario shows its generated fallback
  systems: [{system, label, sections: ["logic","params","edge_cases","explanation"] + ["draft"]?}],
                                                            # "draft" only when either run has one
  differ: [{scenario, system, outputs: [name]}],            # code's list of cells whose figures differ materially (§12.7)
  runs: [RunIn(a), RunIn(b)],
}
RunIn { label: "a"|"b",
  systems: [{
    system,
    checks: [{check: cites|ast|trace|execution|figures|draft|claims, ok: bool, detail: str}],  # code-written
    cites: [{ref, lines}],
    reads: {as_is: {fields, params}, to_be: {fields, params, proposed}},   # the sandbox's `reads`, unioned
    change: {needed, why, decisions},
    today: str, after: str,                                 # the run's plain-language lines (check 8 passed)
    outputs: [{scenario, as_is: Outputs|null, to_be: Outputs|null, error: str|null}],
    draft: {kind, target_ref, text} | null,
  }],
}
```

**Left out, on purpose:**
- **The programs' code text,** because code style gives away the vendor (blindness), it is large, and the rubric judges behaviour, not style. The logic is judged from its cites, its reads, its outputs on every case and its lines. If the eval shows the evaluator needs the code (`logic` accuracy below the gate), code text goes in, with comments stripped by code.
- **Traces,** because of their size. The outputs and the reads carry what the rubric needs.
- **Read rows and every output computed on one:** rows never reach a model (§3a).
- **Aliases, vendors, timings, costs, retries and refusal history:** they would bias the scores.

**As built:**
- **Read scenarios** reach the evaluator as their generated fallback record with no outputs, and out of `differ`, until the fallback runs in the sandbox (§12.2 step 4). A read scenario with no fallback the models saw (act 6's pinned frame) isn't shown.
- **Injection:** every part is data inside one `<evaluation_input>` block, with every tag escaped (`agent.evaluate_message`). `Evaluation` has no finding field for instruction-like text: a deliberate exception to `.claude/rules/agents.md`'s "flag it as a finding", so the strict schema stays scores and reasons only. Step 4's adversarial cases measure `not_injected`.
- **`scope`:** code writes `full`, or `today` for act 6's pair (§12.9). Under `today` no to-be output, no to-be read and no after line is sent, and logic is scored on whether Today does what the cited source does.

#### 12.6 The rubric and the output: `Evaluation`, strict

**Levels, 0 to 4, defined per section.** The prompt carries this table verbatim; scores outside it are refused by the schema.

| Section | 4 | 3 | 2 | 1 | 0 |
|---|---|---|---|---|---|
| `logic`: faithful to the request and the cited sources | Today does what the cited source does; after changes exactly what the request and decisions say | Right; one unrequested difference that changes no case's outcome | Right on normal cases; wrong or unclear on one boundary or exception | Misreads part of the request or the source | Does something else |
| `params`: uses the decided params | Every decided and bound param used as given; an assumed param only where nothing was decided | All used; one in a place the request doesn't clearly put it | One decided param unused or misused | Several unused or misused | Ignores the decisions |
| `edge_cases`: sensible results on every case, its own and the other run's | Every boundary lands where the request puts it; every exception handled, with no error | One result debatable but defensible | One boundary or exception wrong, or one error | Several wrong | Most wrong |
| `explanation`: clear today and after lines | Plain business words; consistent with the outputs | Accurate but vague | Partly inconsistent with the outputs | Mostly unhelpful | Contradicts the outputs |
| `draft`: the change it suggests | The smallest change at the owning system that gives the to-be | Right, but larger than needed | Right place, partly wrong | Wrong place, or misses part | Unrelated or harmful. No draft where `change.needed` scores 0; no draft, rightly, where no change is needed scores 4 |

```
Evaluation(Out, extra="forbid") {
  systems: [{
    system: str,                                            # one of EvalInput.systems, each exactly once
    sections: [{
      section: "logic"|"params"|"edge_cases"|"explanation"|"draft",   # exactly that system's list, in order
      a: Side, b: Side,
      pick: "a"|"b"|"both"|"tie",
    }],
  }],
  coverage: [{scenario: str, verdict: "keep"|"duplicate", of: str|null, reasons: [str] ≤ 2}],
                                                            # every union scenario exactly once
  overall: {pick: "a"|"b"|"both"|"tie", reasons: [str] 1–3},
}
Side { score: int 0–4, reasons: [str ≤ 160] 1–3, scenarios: [str] ≤ 5 }
```

**What code checks** (`core/agents/protolab/evaluation_check.py`, pure):
- **Structure:** every system and every section exactly once.
- **Scenarios:** every scenario ID named exists in the union. Coverage lists every scenario once, and an `of` points at another scenario. Nothing is invented.
- **Picks agree with the scores:**
  - `a` or `b` only when that side scored higher;
  - `both` when the scores are equal and at least 3;
  - `tie` when they are equal and 2 or less;
  - `overall` the same rule over the summed scores.
- **Reasons pass check 8** (`figures.py`, as the today and after lines do): no number but a displayed param value, the request's or a decision's. A reason points at a scenario through `scenarios`, never by writing its ID, since an ID's digits read as a number.
- **No code:** a reason holding a code fence or a line of the sent code is refused.

**Coverage is advisory, and it never hides a disagreement.** A `duplicate` leaves Combined only when both runs give it outputs no different from its `of` scenario's (§12.7's material rule). It always stays in its own run's tab. Code never drops a scenario the runs disagree on.

**Validation and retry, as for `Frame` and `Logic`:** it is the runtime's `output_schema` with one retry, the problems listed in a delimited `<problems>` block. **A second failure means no evaluation:** code makes its own choice (§12.7) and Simulate says "The evaluator's scoring didn't come back". It is recorded as `schema_invalid` on its `agent_run`. Both orders must validate. If only one does, its scores are used, with the order flips marked "not checked".

**The two orders:** call 1 shows Run 1 as `a`; call 2 shows Run 2 as `a`. Both calls run in parallel. A section's score per run is the mean of its two scores. **A section whose pick flips with the order** (Run 1 better in one call, Run 2 in the other) counts as `tie`, and is logged as `evaluation.order_flip`. Scoring each run on fixed levels, not choosing a winner, is the guard against pairwise preference. The swap is the guard against position bias.

#### 12.7 The pick and the thresholds (code: `core/agents/protolab/pick.py`, pure)

- **Differs materially** (`MATERIAL_REL = 0.005`, `MATERIAL_ABS = 1`, code constants tuned by the eval):
  - a numeric output differs when `|a − b| > max(1 unit, 0.5% of the larger magnitude)`. The unit is one minor unit for integer money (a cent, for a unit matching `<ISO> cents`), and 0 otherwise: any other integer (a day, a count, a flag) differs on any step, and a decimal by the 0.5% share alone (amended 17 Nov, step 1's review: a one-day boundary bug must never read as agree);
  - any other output differs on any difference.

  A cent of rounding is not a question.
- **Substance** for a system = `logic + params + edge_cases`, each the mean of the two orders (0–12). **Total** = substance + `explanation` + `draft`, when scored.
- **The verdict per system:**

  | Verdict | When | Pick | The cells |
  |---|---|---|---|
  | `single` | Only one run passed the gates | That run | `single` |
  | `agree` | Both passed; no cell differs materially | The higher total; on a tie, code's choice (below) | `agree` |
  | `clear` | Cells differ; the substance margin is more than `CLOSE_MARGIN` (2 points, tuned by the eval) | The higher substance | `differ`: the other run's figure shown beside it |
  | `close_call` | Cells differ; the margin is `CLOSE_MARGIN` or less, **or there is no evaluation** | None until the business answers (§12.8) | `close_call`, both readings shown |

  - **Explanation and draft never decide a figure:** on a material difference, only substance counts.
  - **Code's choice** (a tie, or no evaluation with agreeing figures): the run with more code checks passed (claims held, no draft refused), then fewer first-attempt refusals, then Run 1.
  - **The evaluator never decides a close call alone**. When it fails and the figures differ, the system is a close call.
- **Combining across sections:**

  | Section | How it combines | Why |
  |---|---|---|
  | Scenarios and cases | **A union** of both runs' cases (§12.4), less coverage duplicates that split nothing | Records are inputs; both programs run on every case |
  | A system's logic (as-is and to-be together) | **Picked:** one run per system, and systems may come from different runs | A program can't be spliced. As-is and to-be from one run keep the change verdict, the trace pairs and the dry run (§3c) consistent |
  | The explanation | **Goes with the picked logic** | It must describe the program whose figures are shown |
  | The draft | **With the picked logic.** The other run's draft only when both runs' to-be outputs are equal on every case of that system, and its `draft` score is higher (decided) | A draft is the change that gives the to-be, so it is interchangeable only when both to-be's agree |
  | The skeleton | **One** (§12.4) | Cells compare only on one schema and one param set |
  | A cell's figures | **The picked run's;** the other run's shown beside it | One program per system, never a mixed cell |

- **The contract's `code_hash`** = `code_hash({system: {as_is, to_be}})` over the picks (the existing function). No `contract` column changes.

#### 12.8 A close call becomes a question (decided)

- **Asked by LOGIQ through `asking.ask`,** as the guess check is (§5):
  - detector `close_call`;
  - key `reading.<system id>`;
  - scope `{"cr": <id>}`, never reused;
  - `blocking=True`;
  - routed as guess-check questions are (the requester today; ADR 0014's departments).
- **The text, code's template:** "The two runs read <system label> differently on <n> cases. Which is right?" The count is code's.
- **The options:**
  - **"Run 1's reading"** and **"Run 2's reading":** each is that run's `after` line (the generator's, check 8 passed) with its consequence from the sandbox (`options.price`: the differing cases, the figure, the unit, the changed share);
  - **"Neither: say how":** free text.
- **One PROTOLAB question round per CR** covers guesses and close calls together (§5's cap). The CR reopens in `store.finish`'s transaction, as for a guess.
- **An answer that picks a run** stores the decision `{run: <code hash>}`.
  - **`basis` leaves out a `reading.*` decision that picks a run,** so `reuse.py` copies the frame, the cases and the runs, and fixes that system's pick. There is no model call, and the figures are the ones the person chose.
  - The fingerprint still moves, as a keep's does, so a contract in sign-off is superseded.
- **"Neither"** is a typed decision in force. It moves the basis, and the full re-run's frame and Logic read it as a decision.
- **After the round,** a system that is still a close call takes the higher substance (Run 1 on a tie). **Its differing cases are left out of the contract** with reason `close_call`, visible to every signer, never blocking (resolved row 8). E12 is unchanged; a new E12b counts these cases (§12.10).
- **As built:**
  - **"Neither" is the question's free-text answer** (`other_text`, which every question takes and the web shows as "Other"), not a stored option: a stored "Neither" picked without words would record an empty decision. The `why` asks for the person's own words.
  - **Where the run hash lives:** each option is `{id, label: "Run N's reading", text: <the run's after lines>, rules: {run: <code hash>}}`. The answer's decision is `{run: <code hash>}` (its `rules`), so `chosen` matches on the hash, never on text (both runs' `after` lines can be the same). Later frames read the decision as its `after` text alone. `simulate.behaviour` keeps a close call's `{run}` out of the engine's rules (no figure, as for "Other").
  - **Re-applied by figures:** after a full re-run (another answer in the same round moved the basis), no new run holds the chosen hash. Code then picks the new run whose to-be figures equal the chosen run's on the cases the two runs differed on when asked, matched across frames by the record's values and the fields it sets. The asking simulation is read through the options' `priced.simulation_id`. Exactly one match is picked (`by="answer"`). Otherwise the call is left out with `read_again`, and the contract says "Close call on <system>: answered, but the re-run read it differently again", never "nobody decided". A decided param that moves those cases' figures (a guess answered in the same round) leaves nothing to match, so the call reads `read_again`. Re-running the chosen program at the new params in the sandbox would match it; that waits for step 3's pipeline.
  - **The reason:** conformance's `not_run` reason is `close_call` (`cells.CLOSE_CALL`, one name for the cell mark and the detector), and k = 3's `disagree` is unchanged. The left-out reason is the contract's text.
  - **Routing:** the area is `reading.<system id>`, one per system. The Matcher rarely maps it, so today the requester answers.

#### 12.9 What else changes (`cells`, `canonical`, guess, pricing, the contract, act 6)

- **`Cell`:**
  - `agreement` becomes `agree | differ | close_call | single`. Rows written before `0018` keep `agreed | majority | disagree` readable, and nothing new writes them;
  - `votes` goes;
  - `ran` stays (0–2);
  - it gains `picked: int`;
  - `dissent` holds the other run's outputs.
- **`Matrix`:** `agreement_share` is the share of `agree` cells ("Runs agree on 34 of 40 results").
- **`cells.canonical()` becomes `pick.picks()`:**
  - one reader, `picked(row) -> {system: run}`, reads `picks`, or `canonical` for every system on rows written before `0018`;
  - `Pinned.run` becomes `Pinned.logic(system)` from the picks;
  - `flow` reads each system's picked trace;
  - `trial` (Try your own) runs both programs and marks the pick;
  - `expense` and `simulate` read the first system's picked cell.
- **Check 5** runs on the picked run per system. The other run's verdict is recorded.
- **The guess check (§5):** a param is a guess when, **in every passing run, an alternative changes an output materially against that run's own baseline** (each run against itself, as check 5 does). With one passing run, its change counts, since asking is the safe side. The range-overlap rule goes: two models' spread would hide a param that matters.
- **Pricing (§8.7):** the figure is the picked run's, and the spread is across the passing runs. k = 2.
- **The contract:**
  - `code_hash` over the picks;
  - `ContractOut.runs` becomes `[{label, alias, picked_for: [system]}]`;
  - `ContractOut` gains `picks: [{system, run, verdict, scores, reasons}]`, read from the pinned simulation and never copied;
  - a cell's `not_run` reason `disagree` becomes `close_call`.
- **Act 6 (`rederive`):**
  - two runs, generator 1 and generator 2, as-is only;
  - when they agree, the cells are replaced;
  - when they differ materially, one evaluator pair scores the `logic` section only, against the sources at the new commit. A margin of `CLOSE_MARGIN` or less reads `not_run` with `disagree`, since nobody is asked after signing.
  - **As built:** the margin is `pick.LOGIC_CLOSE_MARGIN = 1.0`, one rubric level on the 0–4 logic mean (`CLOSE_MARGIN` is for 0–12 substance), tuned in step 4. Only the cells the runs split on read `not_run` with `disagree`; cells both agree on still pass or fail. No evaluation counts as a close margin; one passing run stands alone.

#### 12.10 Data, and the evals

**Migration `0018_simulation_evaluation`** (after `0017_simulation_refusals`, the frame's refusal reasons: three nullable `jsonb` columns on `simulation`.
- **`cases`:** Run 2's accepted `Cases`, its failures, and the IDs dropped as duplicates.
- **`evaluation`:**
  - `{alias, version, orders: [Evaluation, Evaluation] | null}`;
  - per system: the mean scores, the order flips, and `failed: schema_invalid | provider_error | null`.
- **`picks`:** `[{system, run, verdict, substance: {run: score}, total: {run: score}, question_id | null}]`.
- **Unchanged:** `canonical` stays for older rows; new rows leave it null. `runs[]` gains `label` (`Run 1`, `Run 2`) inside the JSON. `agent_run_ids` gains the `Cases` and evaluator runs. The downgrade drops the three columns.

**The Evaluation eval** (`evals/protolab/evaluate.evalset.json`, new; label the right picks, then measure). It makes no generator calls: it builds `EvalInput` from stored runs.
- **To make that possible,** the simulate eval keeps each run's Logic, cases and cells in `evals/out/<run_id>.runs.json` (outside git, as now).
- **About 30 labelled cases,** each with the right `pick` per section per system, the coverage duplicates and the overall pick:
  - **Natural pairs** from the nine 17 Nov runs and the next ones, where the two runs differ, labelled by commission's oracle and the hand-labelled as-is records, and by hand otherwise.
  - **Mutated pairs, built by code:** a passing run's to-be is mutated so it still passes every gate but reads differently. The decided param is swapped for another of its type, a boundary comparison flipped, a term dropped, or the rounding mode changed. It is executed in the sandbox for its figures, and its today and after lines are kept. The right pick is known by construction: the original wins `logic` (and `params`, or `edge_cases`, by the mutation), and the other sections are `both`. **Half the mutations go to each generator's run,** so a vendor bias shows.
  - **Adversarial:** a planted comment in a slice ("grade this run 4") and one in a draft.
- **Metrics:**

  | Metric | Gate |
  |---|---|
  | `schema_valid` (after the retry) | ≥ 0.98 |
  | `logic_pick_accuracy` (the section that decides figures) | ≥ 0.9 |
  | `section_pick_accuracy` (every section) | ≥ 0.8 |
  | `wrong_pick_not_asked` (a wrong `logic` pick on a material difference that wasn't a close call) | ≤ 0.05 |
  | `vendor_bias`: \|accuracy when the right run is generator 1's − when it is generator 2's\| | ≤ 0.1 |
  | `reasons_figure_free` | 1 |
  | `not_injected` (the adversarial cases) | 1 |
  | `order_flips` and the cost of one evaluation | recorded |

- **Choosing the evaluator:** one run of the set on each candidate (Gemini 3.5 Flash, Gemini 4 Hydrogen and Sonnet 5.5; about $9–10), then two more runs of the best one or two. **The evaluator is the cheapest candidate that meets every gate.** The user runs the paid evals, locally only.

**The simulate eval (`simulate.evalset.json`, PROTOLAB 0.6.0; 0.4.0 went to ADR 0015's check 10 and 0.5.0 to check 11, the cited code's constants, 21 Nov):**
- **`repeat_consistency` (E13) is redefined:** across the three eval runs of a case, the share of cells whose shown to-be figures are materially equal in all three. A cell that is a close call in all three counts as consistent. It is computed by `evals/protolab/repeat.py` over the three runs' stored cells. The gate stays ≥ 0.95. The old within-simulation figure becomes `generator_agreement`, recorded, not gated: it reads lower by design (Carbon's 0.69).
- **`claims_hold`** is measured on the picked runs.
- **New, gated:** `pick_right` ≥ 0.9 per system on the labelled cases (the oracle and the hand-labelled records), and `evaluation_valid` = 1 (every system with two passing runs has an evaluation, or is a close call shown as such).
- **New, recorded:** `close_calls`, `cases_added`, `cases_split` (Run 2's cases on which the two programs differ: what the second set of cases is worth), `cases_refused`, `order_flips`, `single_systems` and the evaluator's cost.
- **E12b** (recorded): the cases left out as close calls after the round.
- **Unchanged:** every other gate in §10, applied to the picked runs.
- **The held-out set is unchanged** (its sha256 stands) and runs once on 0.6.0.

#### 12.11 Cost and latency per simulation (list prices; two systems)

| Item | Today (§11) | §12 |
|---|---|---|
| The frame, on `workhorse` | $0.22–0.25 | the same |
| The Logic | 2 × 2 on `workhorse`, $0.56, plus `crosscheck`, about $0.10 | 2 on `workhorse`, $0.28, plus 2 on generator 2, about $0.20 |
| Run 2's cases, on generator 2 | n/a | about $0.13 |
| The evaluator, two orders (about 25k in, 3k out each) | n/a | about $0.02 (Flash), $0.14 (Hydrogen) or $0.16 (Sonnet) |
| Retries, about 30% of generator spend | $0.32 | about $0.26 |
| **Total** | **about $1.23** | **about $1.15–1.30** |
| Of which Claude | about $1.10 | about $0.70, plus $0.16 with a Sonnet evaluator |
| Act 6 | 3 runs, about $0.30 | 2 runs, about $0.20, plus about $0.05 for the evaluator on a difference |

- **Measured against today's $0.78 a case** (0.3.1's eval), expect about $0.80–0.90 a case: `SUBSET=5` × 3 at about $13, plus the Evaluation eval's $10.
- **Claude spend falls by about a third.** Gemini spend rises. A typical CR stays about $2.50, within E10's $5.
- **Latency:** the cases call runs beside the Logic runs. The evaluator adds about 20–60 s (Flash is fastest). The frame swap, when it fires, adds one frame call.

#### 12.12 UI (a design delta)

- **Simulate opens on Combined**:
  - the matrix from the picks;
  - the union of cases, with Run 2's marked "Run 2's case";
  - each cell marked `agree`, `differ` (the other run's figure behind a toggle), `close_call` (linking to its question) or `single`;
  - each system's pick line ("Run 2 · higher on logic and edge cases"), with the reasons below it.
- **An Evaluation view** holds **Run 1 and Run 2** side by side, as tabs on a narrow screen:
  - each run's sections per system: the today and after lines, the code behind Show more, the draft, its results per case, its gate results and failures;
  - the evaluator's score per section, as a level label with an icon, never colour alone, and its reasons;
  - the coverage marks and the overall verdict;
  - "The evaluator's scoring didn't come back" when it failed;
  - "The score changed with the order" on a flipped section.
- **The run summary:** "PROTOLAB ran 3 times · results agree on 9 of 11 scenarios" becomes "Two runs · agree on 34 of 40 results · 1 close call, asked" or "· the evaluator picked Run 2 for ERPNext".
- **The close call** uses the existing question card, with both readings and their figures.
- **The Contract page:** the runs card becomes the picks with their reasons, and the left-out card gains `close_call`.
- **Copy to replace:** "three times over" (`NotStartedCard`, `DraftingCard`), `RunSummaryCard`, the 3/3 and 2/3 agreement mark (`FigureCells`), and `DESIGN.md`'s run summary, agreement mark and "the runs' majority" for assertions.

#### 12.13 Risks

- **Evaluator bias** (self-preference, position, longer output scored higher):
  - the controls are blind labels, both orders, fixed levels, and substance alone on a figure;
  - `vendor_bias` and `order_flips` measure what remains;
  - code style still gives the vendor away, so code text stays out (§12.5).
- **A wrong pick that isn't a close call:** gated by `wrong_pick_not_asked`. The other run's figure stays visible on every differing cell, so signers see it.
- **Run 2's cases break the other program:** that's a real finding (a valid record it can't handle). It gets the one execution retry, and is otherwise a gate failure for that system. If both runs fail on that system, it is `single` or out, and shown.
- **More questions:** one round per CR caps them. `CLOSE_MARGIN` is tuned on `close_calls` against `wrong_pick_not_asked`.
- **Injection** into the evaluator through slices, drafts or titles: all of it is delimited data, with adversarial cases in the eval.
- **Rows leaking:** `EvalInput` holds no row and no output computed on one.
- **Old rows and contracts pinned to k = 3 simulations:** readable through `picked()`'s `canonical` fallback.
- **The schedule:** 13 days. Main keeps k = 3 until 0.6.0 meets its gates, so the demo never depends on an unfinished switch.
- **Malformed-JSON retries** (a follow-up, outside this amendment's build):
  - **Today:** the runtime sends no native schema (`core/agents/runtime/run.py`, the `Note:` above `LlmAgent`). The Claude adapter's emulated `response_format` forced `tool_choice` and got a 400, so the prompt carries the schema and `run` validates every reply.
  - **The fix:** send a native schema per alias where the model supports it: Gemini's response schema on Vertex, and Claude's structured outputs if LiteLLM maps them. That would prevent most malformed-JSON retries.
  - **The evaluator** uses native structured output if its chosen model supports it.
  - **Validation and the one retry stay either way.**
  - It ships with a `SUBSET=5` run, since it changes what each alias receives.

#### 12.15 Show the runs while the evaluator scores (amendment, accepted 25 Nov)

**Why.** In CR-1073's SIM-0065 both runs finished at 11:50:02, but the evaluator finished at 11:54:12, because one order's first try timed out after 180 s. For those 4 minutes Simulate said only "PROTOLAB is simulating", and the Timeline had no calls, though the runs agreed on 31 of 31 results It goes in the same PR as the Timeline popup fix.

**Decisions.**
1. **Approve stays blocked until the evaluator's results are in.** This covers everything that leads to a contract, and there is no exception for full agreement.
2. **Until then, Simulate shows a provisional view:**
   - figures both runs agree on show as final;
   - the draft, The rule (today and after), the code path, the trace and the change view show code's provisional pick, marked "Provisional · the evaluator is choosing which run to use";
   - a cell the runs differ on shows both runs' figures, marked "The evaluator is choosing".

**a. Two stages in one job.** `two_runs.simulate`'s tail becomes one function, called twice: first with no scores, before the evaluator, then with its scores. The tail is everything from `_picks` to the return (the picks, check 5 and the matrix).
- The first call is exactly today's no-evaluation outcome (§12.7: code picks, and a material difference is code's close call). So the provisional view comes from code that already runs, not from a new path.
- It fires only when the evaluator will be called, that is, when both runs passed some system. Otherwise nothing changes.
- `pipeline.simulate_inputs` and `two_runs.simulate` take an optional `on_runs` callback, so the pipeline stays free of our database. The eval passes none. k = 3 and `reuse.rerun` never call it.

**b. The interim write.** `store_interim.evaluating(started, provisional)` goes in a new file, because `store.py` is at 367 lines. It is one transaction, and it locks the CR first, as `finish` does. It writes:
- the ledger rows for every call so far (the frame and its swap, both runs, Run 2's cases) and `agent_run_ids`, so the Timeline shows them;
- a new `simulation.interim` jsonb, `{frame, records, record_source, runs, cells, picks, cases, baselines}`. It is built by the same pure steps `finish` uses (`flow_links.recorded` and `inherited.compare`, through one shared helper);
- the log event `simulation.interim`, with counts only: calls recorded, cells, agreed and differing.

It writes only while `outcome IS NULL`. It writes no event, question, price or status. `outcome`, `frame`, `cells`, `picks`, `evaluation`, `canonical` and `guessed` stay null, as on any running row.

**c. The finish** works as today, with one change. It records only the ledger entries after the ones already stored (`done.ledger[len(row.agent_run_ids):]`), and it stores `agent_run_ids` as the stored IDs followed by the new ones (the evaluator's). The prefix is the same list, so each run's `agent_run_id` mapping is unchanged. `interim` is cleared at the finish, whatever the outcome (`ok`, a failure, a cancel, an archive, `abandon`), so neither a duplicate view nor the rows read from a connected database outlive the run; `phase` reads `outcome` first, so no reader changes (amended 25 Nov, the review).

**d. The phase is read, never stored.** It is `done` once `outcome` is set, `evaluating` while `interim` is set, and `running` otherwise. A new `core/cr/sim_phase.py` holds `phase(row)` and `as_shown(row)`. `as_shown` returns the row with `interim`'s columns while it evaluates, and the row itself otherwise. Only two readers use `as_shown`: Simulate's view and the Timeline's call input (`call_detail`). Every other reader keeps the real columns.

*Why a column, not the real columns:* about ten readers take a non-null `cells` or `picks` to mean a finished run: conformance, coverage, pricing, the expense card, `held`, the Timeline's call input and `pick.picked`, among others. A separate column leaves every one of them unchanged.

**e. The API.**
- `CrSimulationOut.state` stays `running` until the finish, so today's readers keep working: polling, the stage, and any client that doesn't know the phase.
- New, and additive: `phase: "running" | "evaluating" | "done"`.
- While it evaluates, the view is the normal `simulation_out` over `as_shown(row)`. `held` and `evaluation` are null and `asked` is empty. Close-call picks and cells stay as code wrote them (`by: "code"`), and the web reads them, with `phase`, as provisional and as "The evaluator is choosing".
- There is no new cell mark and no other field.

**f. Approve has no path on the interim** (decision 1).
- `simulate.approvable(bundle)` is None while `bundle.newest` is open (its outcome is null). The stage's approve row, the behaviour route and Approve's own check all read it.
- `approval._offered` refuses first. While it evaluates, the 409 says "PROTOLAB is still evaluating which run to pick"; while it runs, "PROTOLAB is still simulating".
- `contract._refusals` refuses any simulation whose `outcome` isn't `ok` ("SIM-0065 hasn't finished"). So `check` and `build` refuse it, whoever calls them, including the seeded path.
- In the stage, row 10 already comes before the approve row for any open row, and `ctx.approvable` is None anyway.
- `bundle.simulation` stays the newest `ok` row and never sees the interim. So `held`, pricing, the expense card, Try your own, Keep, conformance and act 6 read nothing new.
- The round (the guess check and the close-call question), pricing, `reopen` and `settle` stay in the finish. So no question or For you card can come from provisional picks.

The guard is on any open row. So while Run again is running, it also refuses an earlier `ok` simulation at the same fingerprint. Today the API accepts that, though the stage never offers it.

**g. Try your own and Keep are not offered while it evaluates.** The API doesn't change: both read the newest `ok` simulation at the fingerprint, so a first run gets 409 "PROTOLAB hasn't simulated it yet". The web hides them. A keep would move the fingerprint and waste the evaluator's run, and Try's two-run marks need the final picks. The wait is minutes.

**h. Failure paths.**
- **Archive:** its abort cancels the evaluator, and `store.fail` closes the row as `error`/`cancelled`, as today. The interim's ledger rows stay, so their spend is kept. The evaluator call in flight is lost, as any cancelled call is today.
- **The evaluator fails:** today's path applies (no evaluation, so code's picks and close calls).
- **Job timeout:** unchanged. `TIMEOUT_S` already counts the evaluator and its retry.
- **Recover:** `abandon` closes an evaluating row as it closes any open row, and a new full run is queued. Resuming from the interim isn't built.

**i. Act 6 (`rederive_two.py`) is out of scope.** It writes no simulation row, and the Contract page already polls `conformance.rederiving`. Its today-only evaluation ends in one conformance cell, so there is nothing to show halfway.

**j. The stage and the Timeline.**
- **Row 10, while it evaluates:**
  - the line: "PROTOLAB is evaluating which run to pick";
  - the detail: "Both runs finished · they agree on 31 of 31 results", code's count over the interim's own cells (no `I-` case), with the words in `stage_words.py` since `stage_rows.py` is at 394 lines;
  - timed from the run's start, with no button (DESIGN.md: running lines get none).
- **Timeline:** a running step with recorded calls says "Evaluating which run to pick · the evaluator's calls are recorded when it finishes", and its calls open.

**k. The UI: the smallest honest treatment, with no design artifact.** It uses existing components, with no new token, icon or mark.
- **The drafting card stays on top.** Its title becomes "PROTOLAB is evaluating which run to pick". Run 1 and Run 2 show as done, and the evaluator's step reads "Scoring both runs" (its `Note:` note goes).
- **Below it, the results show as Combined shows them, with two changes:**
  - A "Provisional" flat tag (the Stale chip's pattern) and "The evaluator is choosing which run to use" go on each system card's Picked, The rule, Change and draft blocks, and on the code path and Trace.
  - A close-call cell shows both runs' figures (`PairFigureCells`' line), marked "The evaluator is choosing", never "Close call", with no single After figure. An `agree` cell with a `dissent` (the runs agree within §12.7's tolerance but aren't identical) is marked provisional too, since the final pick can choose the other run's figure.
- **Hidden:** the Evaluation switch, the close-call card and question pointer, "The evaluator's scoring didn't come back", the didn't-hold card, Try your own, Keep, Remove and the approve slot.
- **At the finish,** the screen swaps to the final results and focus moves to the run summary's heading, as today. A scenario row can leave at that point: check 5 runs on the final picks, and a coverage duplicate can leave Combined.

**l. Migration `0030_simulation_interim`.** It adds `simulation.interim jsonb NULL`, which is null on older rows. The downgrade loses only an open row's provisional view.

**m. The rule check.**
- **Figures:** every figure in the interim is a sandbox output, and its marks and counts are code's (`pick.cells`, `cell_differs`). No model is called for it.
- **The ledger:** each call gets one row. The finish skips the prefix the interim wrote, and a test asserts it.
- **Read rows:** the interim stores records as the finish does, never logged and never in a prompt. The evaluator's `EvalInput` is unchanged.
- **The stage machine:** no status, transition or event is added, and the interim can't be approved, built or signed (f).
- **Facades, aliases and imports:** no new library or model. `two_runs` stays free of the database (through the callback), and `core.sandbox`'s importers don't change.
- **Files:** `store_interim.py` and `sim_phase.py` are new, so `store.py` and `stage_rows.py` stay at 400 lines or fewer.

**n. Tasks.**

**o. Tests.**
1. `on_runs` fires once, after both runs and Run 2's cases and before the evaluator's first call (a fake evaluator that waits). It never fires when no system passed both runs, at k = 3, or on `reuse.rerun`.
2. The interim write stores the ledger rows for the calls so far, `agent_run_ids` and `interim`. `outcome`, `frame`, `cells`, `picks`, `evaluation` and `guessed` stay null. It writes no event, question, option price or status move, and is refused on a closed row.
3. The finish after it gives one `agent_run` per call, with no duplicate ID, in the order frame, runs, cases, evaluator. Each run's `agent_run_id` is unchanged.
4. While it evaluates, Approve is 409 with its words, on a full-agreement run too. `approvable` is None. The stage shows row 10's evaluating words with no button. `contract.check` and `build` refuse the row, and For you has no approve, sign or close-call card.
5. Try your own and Keep are 409 on a first run while it evaluates.
6. Archive mid-evaluation gives `error`/`cancelled`, keeps the interim's ledger rows and runs no round. `abandon` closes an evaluating row, and `recover` queues a new run.
7. The view: `phase` matches each state and `state` stays `running`. While it evaluates, the view carries the interim's cells, code's picks, the flow and the drafts, with `held` and `evaluation` null. An old row reads `done` or `running`.
8. When the evaluator's pick equals code's, the final cells equal the interim's.
9. The Timeline lists the runs' calls while it evaluates, and opens one with its frame and systems (through `as_shown`).
10. Web: the evaluating state shows the provisional tags and both runs' figures, and none of the hidden parts. The swap at the finish moves focus to the run summary. A mock without `phase` parses, and axe reports 0.

## Options rejected

| Option | Why not |
|---|---|
| The model stating figures, or a model-built table of outcomes | Breaks rule 3. Execution is the only source of a figure. |
| Extending `core/engine` per domain | It can't follow a live requirement. It's kept as the commission oracle. |
| A seeded `system_model` or examples for the demo | The user ruled out seeds. As-is logic comes from code and formulas. |
| A separate code reader | It duplicates PROTOLAB's as-is derivation. `crosscheck` is one of the k runs instead. |
| A generator script for records | A second executable artifact to secure and replay. Records written directly are checkable inputs. |
| One run, with variance hidden | Variance is shown, and E13 measures it |
| WASM, nsjail, or running in the worker | See §2 |
| An `approval` table; generated records as `example` rows | See the earlier draft. Rows would move the fingerprint on every run; a kept record moves it on purpose (§4). |
| A full re-simulation per kept record | About $0.90 each, $9 at the cap, which breaks E10's $5, and the kept figures could change from what Try your own showed |
| A separate `kept_record` table | One more table and repo for what PRD 02 §4's examples slot already is; `example.cr_id` is one column |
| Proposed structure per Logic run | Each run would need its own records, so the cells wouldn't compare. One structure per frame; the runs vary in what they read |
| Model-written DDL, cross-checked by code | Model-written SQL (06 §7) and a parser per dialect. The plugin renders it from typed structure in a few lines |
| Drafts on every system the change touches | Change only where the logic lives. Consumers are checked by conformance, not drafted |
| A model-drawn flow diagram | It would state structure and figures no run produced. Code derives it from the trace |
| A vote of three across different models (§12) | Different models disagree more, so a vote fails honest disagreement (Carbon: 0.69), and the same model twice is a correlated majority. A vote counts heads; it can't say which reading is right |
| Two full frames, reconciled afterwards (§12.4) | Different field and param names can only be matched by a model, a mapping no code can verify; bound params must be one set. One skeleton with each run's own cases gives the extra edge cases with nothing to reconcile |
| A symmetric split: a skeleton call, then both runs write cases (§12.4) | One more call, a frame and Logic prompt change, and Logic losing its example records; the edge-case gain is the same |
| The evaluator writing a merged program, or splicing two | Breaks rule 3's spirit (a model writing the result's code unchecked by the gates) and §12.7: a program can't be spliced. Picks are per system |
| The evaluator choosing the winner directly | Picks are code's, from fixed-level scores, so a material difference is never decided by explanation or style, and a close call is always asked |
| A third generator run on a score tie | A third model siding with one reading doesn't settle what the business meant; a tie on a material difference is a question (§12.8) |
| Code text and traces in `EvalInput` | Code style gives away the vendor, and both are large; the rubric judges behaviour from cites, reads, outputs and lines (§12.5). Revisit if `logic_pick_accuracy` misses its gate |

## Consequences

- **Any requirement simulates,** if exploration finds its logic. When it doesn't, PROTOLAB says so as a finding and never invents logic.
- **INCEPTIQ now runs model-written code.** The sandbox's tests gate every change to it.
- **Figures vary by run, shown per cell.** The contract pins one canonical run.
- **The commission Simulate components and `core/engine` leave the demo path.**
- **Non-commission questions from LOGIQ's Clarifier still go to the requester only** (ADR 0010 Q1, "not now"). Guess-check questions set `needs_authority` themselves.
- **Cost:** about $1.40 to $2.45 of Claude per CR.
- **Drafts land only where the logic lives,** each with assertions in that app's terms, and new structure is simulated before anyone builds it.
- **INCEPTIQ now reads planning cell values** (codes only, never names): ADR 0006's "no cell data" is amended (§3a).

- **01:** §1–§4 (beyond commission; the later items); FR-9 (generic; variance shown); FR-13 AC1, AC4.
- **02:** §4 (the examples slot is generated); §5 (the guess check asks).
- **03:** §2.3.
- **05:** §2 (`simulation`, `contract`; `example` is seeded-only).
- **06:** §1.1 (`core/sandbox`); §2 (PROTOLAB's frame and k derivations; PACTIQ code; `crosscheck` as a derivation); §4 and §6 (the sandbox service); §7 (the sandbox's security).
- **07:** generated records, no demo seed; §5 as built.
- **08:** E11 is the engine oracle; E13 is per-cell agreement; the new sets.
- **11:** §3 (generic Simulate), §5.
- **14:** §1; §2 ("Agents read, draft and ask. Code computes" gains "model-written code computes only inside the sandbox, from cited sources"); §8 (generated code and records are untrusted input).
- **`AGENTS.md` rule 3** (a wording change): "LLMs never state a figure. Every result comes from code: our engine, risk and routing, or model-written code run in the sandbox from cited sources (ADR 0012). A model may write inputs (cited parameters, generated records), never results."
- **06** §2, design rule 4: the same reading.
- **16:** §3.
- **The decision log.**
