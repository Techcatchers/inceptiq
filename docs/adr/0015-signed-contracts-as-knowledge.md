# 0015 · Signed contracts as knowledge: change an approved CR through a follow-up, find the contracts a new CR overlaps, and run their signed scenarios as regression cases

**Status:** accepted, 19 Nov 2026
- Question 11 added 20 Nov: Change this on a partly replaced parent is offered, and each system inherits the newest contract in force. "As built" notes record where the build settled what the ADR left open.
- Amended 21 Nov: §11's notices item is in scope (§13), and the button "Change this" is labelled "Request a change".
- Revised the same day, before acceptance, after Review. The coordinator's decisions: baselines are snapshots; a contract counts once it's approved for development; an archived follow-up counts as open; the stale facts are fixed; the prefill; the delete path; and the dependency on "Business language to code".

**Words used here:** a version is **closed** once `contract.finalize` has run. That happens at `approved_for_dev`, and it includes ADR 0014's `approved_alone` version, which has no signatures (the column reads `signed` either way). "Approved for development" means a closed version. Nothing in this ADR is keyed on signatures.
**PRD:** 01 FR-5, FR-6, FR-9, FR-13 AC1, AC4, AC5, FR-16 · 02 §1, §2, §6 · 03 §3 · 05 §1, §2, §5 · 08 E3, E8, E12 · 09 (Q&A) · 11 §3, §5 · 16 §3 · **Builds on** ADR 0004 (the ledger, the fingerprint), 0007 (the exploration snapshot's refs), 0008 §6 (the edit lock; the edit while waiting), 0010 (stated answers), 0012 §2, §3, §4, §6, §8, §12.4 (the frame, kept records, the union, conformance, act 6), 0014 §4 (frozen signer sets) · **Depends on** the "Business language to code" ADR, being drafted (§10) · **Migration:** `0025_contract_lineage`. Main has `0020_cr_auto_route_people` and `0021_cr_archive`, and no branch holds `0019` or anything after `0021`.

## Context

The user raised two gaps.

1. **A signed contract isn't knowledge.** Decisions are reused across CRs: they're org-scoped and match on an exact key with an overlapping scope (`routing.reuse`, `asking.ask`; PRD 02 §6). A signed contract is never read again, though. A new CR that lands on the same function doesn't learn:
   - what an earlier CR signed: its behaviour, scenarios, assertions and signers;
   - whether the new CR changes any of it.

   Each CR builds its contract from scratch, and no earlier contract is ever amended or superseded. Two signed contracts can then hold conflicting to-be outputs for one system, and Run checks would check both.
2. **An approved CR can't be changed.** Take CR-1048, which is `approved_for_dev`:
   - `cancel.edit` refuses a changed text once `run.edit_locked_at` is set, at the first behaviour approval or the first `awaiting_approvals`;
   - `machine.MAIN` allows only `approved_for_dev → in_development`;
   - `keep_record` answers 409 "The contract is signed; open a new request to change it", but nothing helps you open one;
   - `loop._supersede`'s docstring already says "past approval, a change is a new request".

**What exists that this reuses:**
- every CR's contract is built from PROTOLAB's `ok` simulation, CR-1042's included, and the user has dropped the seeded demo, so any approved CR's contract can be a baseline;
- a closed contract already stores what it covers, per system: `contract.systems[].touched[{ref, kind}]` (the refs the picked runs cited), `assertions[{scenario, record_id, inputs, expected}]`, `behaviour.outcomes`, `params` with their sources, `decisions` (with `reused_from`) and the frozen `signer_departments` and `signer_people`;
- the exploration snapshot holds the new CR's chosen function refs, and `what_it_reads` holds its line items;
- kept records (ADR 0012 §4) already show how fixed records join a frame, by code and never by a model (`kept.problems`, `kept.with_kept`);
- `cr.from_suggestion_id` is the precedent for a creation-time link;
- `superseded` is already a side status in `machine.py`, which PRD 02 §2 says "records `superseded_by`".

**Rule check:** nothing is broken. The full table is in §9.

## Decision

### 1. Where in-place edit ends and the follow-up begins

The follow-up **sits alongside** edit while waiting and ADR 0008 §6's edit after a cancel. It doesn't replace either. The boundary is the edit lock (`run.edit_locked_at`), and then the close:

| The CR is | What changes it | How |
|---|---|---|
| Waiting on clarification (`needs_clarification`, `awaiting_answers`) with LOGIQ idle, before the lock | **Edit, in place** | `cancel.edit` closes the askable questions (`question_states.ASKABLE`) as `SUPERSEDED` and re-runs |
| Understanding or exploring | **Cancel, then Edit** | ADR 0008 §6 |
| Locked but not closed: behaviour approved, `in_business_review` or `awaiting_approvals` | **No text edit.** Answers, Keep and Remove, and Run again stay. A changed decision supersedes the version in sign-off | ADR 0012 §4, §8.4; `settle` |
| **Approved for development:** the current version is closed (`approved_for_dev` and every status after it, `learned` included; an `approved_alone` version too) | **Change this**, which starts a follow-up CR | §2 |
| Wholly replaced (§6) | "Changed in CR-1061" links to the newest | §6 |

**Change this isn't offered in the locked-but-not-closed window** (question 3). That would leave two live contracts for one system, one in sign-off and one being drafted, which is the conflict this ADR removes.

### 2. Change this starts a follow-up CR, linked and prefilled

- **You don't reopen a closed contract.** A signature is a `contract_signed` event pinned to a version and a fingerprint (ADR 0012 §8.3, ADR 0014 §4), and an approved-alone close is pinned the same way. Changing the version underneath them would leave approvals on text nobody saw. The follow-up is a new CR with its own fingerprint, questions, simulation, contract and signers, linked to the version it changes.
- **No new route.** `CrIn` gains `follows: CrId | None`, just as it gained `from_suggestion`, and it goes through `create_cr` (`core/api/cr_create.py`). **A follow-up inherits that route's checks:** with no connection on the project, it's the same 409 `NOT_CONNECTED` as any new request.
- **The prefill comes from the API**, as `CrOut.change_prefill: {text, auto_route_departments, auto_route_people}`, and the web's Change this opens the composer with it:
  - the parent's request text;
  - the parent's mentioned departments and people (`cr.auto_route_departments` and `cr.auto_route_people`; the composer's "Send questions straight to" control is gone, and mentions replace it);
  - a "Changes CR-1048" chip.

  The server **silently drops** any person who is no longer one of the project's business users, and any department that's no longer the org's, so prefilling never fails with a 422. Only what the person then sends is validated, by `create_cr`'s usual 422s.

  The person edits the text into the new request and presses Send. LOGIQ reads the follow-up as a complete request, so **LOGIQ doesn't change** in the first release.
- **Who may press it:** anyone who may create a request in the project. Today that's the editor gate on every POST. Creating a request is an access matter, so no new rule is added. The follow-up's requester is whoever pressed it, and **access roles never enter routing or signing**. The parent's signers come in through §5, not through who pressed Change this (question 1).
- **Intake checks it,** with the parent's row locked (`FOR UPDATE`), so two presses can't both pass:
  - the parent is in the same project (422 otherwise);
  - the parent isn't archived (409, `ARCHIVED`);
  - the parent's current version is closed and not wholly replaced. Otherwise it's 409 "CR-1048 isn't approved for development yet: change it there", or "CR-1048 was changed in CR-1061: change that instead". **A partly replaced parent is still offered** (question 11): its follow-up inherits each system from the newest contract in force there (§3);
  - the parent has **no open follow-up**, meaning one in any status before `approved_for_dev` that isn't rejected, withdrawn or superseded. That's 409 "CR-1061 is already changing CR-1048", with its ID;
  - **an archived follow-up counts as open.** Archiving is a reversible flag, not a status, so it doesn't free the parent. That's 409 "CR-1061 is changing CR-1048 (archived): unarchive it to carry on". Withdrawing or rejecting it frees the parent.

  `# Note:` this is a code check under the parent's lock rather than a partial unique index, since "open" is a list of statuses.
- **Stored:** `cr.follows_id` and `cr.follows_version` (§7), the version the requester saw. A `followed_up` event goes on the parent (`data: {cr}`), and the follow-up's `received` event carries `data.follows`.
- **Banners come from the API**, never worked out by the web:
  - the **follow-up** says "Changes CR-1048 (contract v2, approved 18 Nov)";
  - the **parent** says "Being changed in CR-1061" while the follow-up is open (with "(archived)" when it is), then "Replaced by CR-1061" (whole) or "ERPNext replaced by CR-1061" (in part) once it closes (§6);
  - a follow-up that is rejected or withdrawn drops the parent's banner, and Change this is offered again.
- **Every approved CR qualifies,** CR-1042 included, since its contract comes from PROTOLAB's `ok` simulation. There's no seeded path to special-case.

### 3. Coverage: which closed contracts a CR overlaps (code; exact refs, no RAG)

- **A baseline** is `(cr, version, system)`: one system of a closed contract version that is still in force (not replaced, §6).
- **What a CR touches:**
  - its exploration snapshot's chosen function refs (ADR 0007);
  - the line items `what_it_reads` returned (ADR 0006);
  - its connected database's mapped tables (ADR 0013), once they're stored on the simulation.
- **The lookup:** `core/cr/coverage.py` is pure and imports only row types.
  - `baselines(own, touched, closed) -> [Baseline]` intersects the CR's refs with each closed contract's `systems[].touched[].ref`, on the same system ID and in the same project.
  - It keeps, per system, **only the newest version in force**.
    - *As built, 20 Nov:* a system is a whole repo, so it keeps **every** version in force whose refs meet the CR's on a system, newest first (the 20-case cap still holds), plus the parent's lineage version below; disjoint contracts on one repo stay in force side by side.
  - A CR never inherits from itself, or from a CR that follows it.
  - **A follow-up always inherits its parent's systems**, even when exploration found no shared ref: on each, the contract in force there through the parent's lineage, which is the parent's unless a later close replaced it (question 11). A replaced system's cases and signers come from the contract that replaced it, never the parent's.
    - *As built, 20 Nov:* the lineage starts at `(follows_id, follows_version, system)` and steps to the version whose `inherits` holds that key until none does; that version is added whatever its refs. An unrelated contract closed later on the same repo is never taken by this rule (only by shared refs).
  - *As built:* baselines are only the systems the old version changed (`change_target`), matching "replaced = every system it changed" (§6).
  - *As built:* `bundle.closed` holds every closed version of the project (only the columns coverage, sign-off and the views read), the CR's own included, and `coverage` leaves out the CR and its follow-ups (follow-ups of follow-ups too). A follow-up of the CR's parent isn't one of them, so it can be a baseline.
- **Scope: the project,** like graph facts (PRD 05 §2; refs are per connection). Decisions stay org-scoped.
- **Only systems the new contract changes are inherited.** A system the new CR merely reads (`consumer`, `data_source`) gets the overlap flag, but no regression cases and no replacement.
  - *As built:* the simulation's snapshot is taken before the run, so it keeps every overlapping system (the stale check compares against it), and `inherited.settle` drops the cases of a baseline version none of whose systems the picked logic changes.
- **Exact refs only.** A renamed or moved function misses (§10). One hop over `calls` and `reads` edges ("reads what CR-1042 signed") comes later, as an informational flag.
- **Snapshots, not live baselines**:
  - **When they're taken:** the `explore` job takes the CR's baselines at its end and stores them on the exploration row (`exploration.baselines`).
  - **Re-simulation:** every full simulation takes them again and stores what it ran with (`simulation.baselines`). The keep's no-model re-run (`reuse.py`) keeps its source simulation's baselines.
  - **Nothing else refreshes them.** Only the CR's own re-exploration or re-simulation does.
  - **What reads them:** the flag reads the newer snapshot. The inherited cases (§4) and the contract's `inherits` (§5) read the pinned simulation's.
- **Baselines stay out of `current_fingerprint`.** A contract that closes elsewhere never moves this CR's fingerprint and never supersedes its version in sign-off. `behaviour_approved` pins the `simulation_id`, and that simulation pins its baselines, so approvers approve exactly the baselines they saw.
- **A stale snapshot blocks approval; it never supersedes anything by itself**. A snapshot is stale when a contract that overlaps the CR closed after the snapshot the CR's current simulation pinned. The overlap uses the same lookup, on the CR's latest refs.
  - *As built, 20 Nov:* stale is time-bound: only a baseline that closed after the simulation started (`closed_at > simulation.started_at`, a replacing close too) and that its snapshot doesn't hold; the refs are the ones the simulation read. A simulation from before 0025 (`'[]'`) never reads stale for a contract closed before it.
  - **The check:** the contract side's `coverage.stale(bundle, simulation) -> [Baseline]`, pure. It's computed on read, and nothing stores it.
  - **The card:** the CR page and the Contract page show "CR-1042 was approved since you simulated; Run again to include its cases", with **Run again**.
  - **Approve refuses with 409** and that text while `stale` isn't empty. The refusal is the request loop's `approval.approve`, before any write, beside "PROTOLAB is still simulating" and the guess backstop.
  - **Sign-off doesn't close either.** If the overlapping contract closes after this CR's Approve, while the CR is in sign-off, `loop.close_signing` holds. It logs `contract.waiting`, and `WaitingOn` carries the card's text. So **a CR never closes on a stale snapshot.** Signatures already given stand until the owner acts.
  - **Run again (`rerun_simulation`)** takes a new snapshot. In business review it works as today. **In sign-off, with a stale snapshot,** it's also allowed to the owner or an admin, as today's Run again. It supersedes the version in sign-off with the reason "Run again to include CR-1042's cases, so contract v1 was superseded", returns the CR to business review and queues PROTOLAB. That's an explicit act, never automatic. The fingerprint doesn't move, and the partial unique index lets the same fingerprint build a new version.
- **`# Note:`** `bundle` loads the project's closed contract versions (one query), and `coverage` intersects them in Python. A `contract_ref` table or a GIN index on `contract.systems` is the upgrade once a project holds hundreds of closed contracts.
- **The flag:** after exploration, the CR shows "Changes what CR-1042 signed", with the systems and refs. It's an informational card that never blocks. The detail is in the Impact payload, and a count is on `CrOut`.

### 4. Inherited cases: the baseline's signed scenarios run as regression cases (PROTOLAB, code)

`core/cr/prototype/inherited.py` (pure) builds them. `pipeline` adds them to the union after the frame, as it adds kept records.

- **What is inherited:** for each baseline, every scenario in the signed `behaviour.outcomes` (never an excluded one), with its record from the baseline's pinned simulation and its signed outputs as the expected result.
  - **Cap:** 20 cases in all, newest baseline first. The union's cap goes from 70 to 90.
  - **IDs:** code picks them (`I-01` to `I-20`), and no model ever chooses one.
  - **Provenance:** "From CR-1042's contract v2" beside ADR 0012 §3a's labels. `SimScenarioOut.by` gains `"inherited"`.
- **Rows never reach a model:**
  - The frame gets the **baseline's skeleton** as delimited data in a `<signed>` block: its `record_schema`, its `outputs`, and its `params` with values and sources.
  - It gets **no records.** Code appends the records after the frame, so a `row:` record from a connected database stays out of every prompt (ADR 0013).
  - *As built, 20 Nov:* the `I-` prefix is code's, as `row:` is: check 1 refuses it from a model and `derive.without_rows` drops `I-` records and scenarios from every prompt, act 6's too. Keep refuses a copy of a `contract:` record. An inherited case's failure reads failed (`result: null`) and never feeds the Logic retry or refuses the run.
  - The Cases call and the evaluator's `EvalInput` leave inherited cases out until their eval sets cover them, so neither prompt changes.
- **The frame keeps the signed skeleton.** This is check 10, which is new.
  - The frame must keep every inherited field and output under the same name and type. It may add to them.
  - It must keep every inherited param that has a decision or contract source under the same name and value (`source: {contract: "CR-1042 v2"}`, a new source kind). The exception is a param whose new value this CR's request quotes or this CR's decision sets.
  - A failure gets one retry, with its problems listed.
  - *As built, 21 Nov:* "it may add to them" holds for the frame, but **adding a non-proposed field still drops every inherited case** (`schema_moved: <field>`): a signed record has no value for it, and check 2 refuses it. That stays so until a field can carry a default.
  - *As built, 21 Nov:* an **open question of this CR** may also give a signed decided param a new value, beside this CR's request and decisions, so the frame can price the question.
  - *As built, 21 Nov:* **a request's words are a signed term.** Check 10 holds every param the baseline set by a decision, a contract or its request's words (`signed_check.DECIDED`; the hero rate "8%" is one), so a follow-up changes one only in its own words or a decision, and only where that source really states the new value (a flag or null needs a decision or question priced by option). A `{contract}` source never names a cited param (that day's code). The `<signed>` block sends each param as `{name, value, decided}`, never its source's labels or quotes.
  - *As built, 21 Nov:* CR-1061's rule (no proposed database without a database or a data model) points the frame at a new record field instead, and a new non-proposed field drops every inherited case as `schema_moved` (above). The records aren't exempted: a case left out is named with its reason.
  - **It never fails the simulation.** After the retry, the frame stands. Each inherited case whose record fails check 2 against the new `record_schema` (reusing `kept.problems`) is left out with `schema_moved: <field>`. One that shares no output is left out with `outputs_gone`.
    - *As built:* until check 10 exists, check 2 refuses a record that lacks a newly added non-proposed field, so a frame that only adds a field leaves the cases out as `schema_moved`.
  - Check 7's machinery is reused. An inherited param is "decided" for E12 and for the guess sweep, which never sweeps it.
- **They run like kept records.** Both runs (k runs on main until §12 merges) execute every program on every inherited record in the sandbox. Checks 3 and 5, the guess sweep and pricing skip them. Cells and close calls treat them like any other scenario.
- **The comparison, by code** (`conformance.matches`), uses the picked to-be outputs against the signed expected outputs:
  - **`same`:** this change keeps what CR-1042 signed.
  - **`changed`**, with `explained_by`: the params whose value differs from the baseline's contract `params`, and this CR's decisions on keys the baseline didn't capture, **that the picked to-be trace of that record `uses`.** An empty `explained_by` reads **"not explained by this request's decisions"**, shown in amber as a possible regression.
  - *As built:* `explained_by` names a param, or the decision's label when the param is bound to a decision on a key the baseline didn't capture. A param that is new to the frame counts as differing. A case whose cell has no figure (split, close call, a failed call) has `result: null`, not a `left_out` reason.
  - *As built, 21 Nov:* only this CR's own say explains: a param whose source is its request or a decision and states its value (`signed_check.own_value`), whose value differs from the signed one (used by the record's picked trace), or which is new to the frame and moved a figure on that record (a trace step using it gives a figure unlike every figure it uses). An open question explains only once answered; a cite, an assumption or a `{contract}` param never explains. **A case whose picked as-is already gives its to-be reads unexplained, whatever the trace says** (`inherited.compare`): a merged step, a headroom step or a flag in `uses` can't make a regression read explained (`core/cr/prototype/explained.py`).
  - **Nothing is classified by a model.** Code doesn't block on an unexplained change (question 4). The requester sees the list before Approve, and the signers see it on the contract.
- **Approve needs no new field.** `behaviour_approved` already pins `simulation_id`, and the changed set is a function of that simulation, so the owner approves exactly what they saw.
- **The cases come from the simulation's own snapshot** (`simulation.baselines`, §3), never from a live lookup. A contract that closes after it blocks Approve and the close (§3), and its cases join on Run again.

### 5. The follow-up's contract, and who signs it

- **`contract.inherits`** is built by code at contract build, from the pinned simulation's snapshot, and frozen with the version: `[{cr, version, system, scenarios: [{id, signed_id, result: same | changed, explained_by}], left_out: [{signed_id, reason}]}]`.
  - The inherited scenarios join the new contract's outcomes and assertions as the new to-be's outputs. The follow-up's contract is then the **complete signed to-be for that system** from now on: unchanged scenarios are re-asserted, changed ones carry their new figures, and the left-out ones are named with their reasons.
- **The parent's signers** (ADR 0014; question 2):
  - **Required when anything they signed changes.** If a baseline has any `changed` scenario, its version's frozen signer set (`signer_departments` and `signer_people`, less anyone who has left the project) joins the follow-up's signer set (`signoff.signer_set`). The reason reads "CR-1042's contract v2 changes on S3 and S5". A tagged person who left the project lapses, as in ADR 0014 §4. **A parent approved alone has an empty frozen set, so it brings nobody in.** The follow-up's own departments, tags and floors decide, as for any CR, and the follow-up's contract shows "CR-1042 was approved by its requester alone".
  - **Notified when nothing changes.** If every scenario is `same`, they get an informational card instead: "CR-1061 replaces ERPNext in CR-1042's contract; nothing CR-1042 signed changes."
    - *Amended 21 Nov:* "notified" means the people who signed the parent's closed version (each department's signer, and tagged people who signed), less anyone who has left the project and anyone in the follow-up's signer set. The parent's requester is notified too. The card is §13's `contract_replaced` notice.
- **E12 (0 rules guessed):** an inherited param cites the signed contract, which cites its own decision or source.

### 6. Replacement at the close: per system, and conformance checks the newest only

- **Granularity: per (contract version, system)** (question 5). When the follow-up's version closes (`contract.finalize`), every baseline it inherits is **replaced**. The follow-up re-asserts every inherited scenario that fit, so nothing the parent signed for that system goes unchecked without being named. Per-assertion replacement would leave two frames' as-is derivations on one system, which means double the act 6 runs and conflicting traces.
- **Overlapping CRs replace in order.** CR-A and CR-B both snapshot CR-1042's ERPNext, and A closes first. B can't be approved, and can't close, until Run again inherits A's ERPNext (§3). B's close then replaces A's system, and replacement never happens on a stale snapshot.
  - *As built, 20 Nov:* replacement stays per (contract version, system): each version a contract inherits is replaced on that system (question 5), so disjoint contracts on one repo stay in force side by side and each is checked on its own cases.
- **Stored once, on the follow-up** (`contract.inherits`, on its closed version), and **read back** through `contracts.replacing(cr_id)`, a reverse lookup over the project's closed versions. *As built:* read from the project's closed versions (`contracts.closed`, the columns coverage reads) with `coverage.replaced_by(closed, cr, version)`; no reverse index or GIN index. A `contract_replaced` event on the parent (`data: {version, by: {cr, version}, systems, changed}`) writes the parent's timeline. *Amended 21 Nov:* the same event is the notice to the parent's requester and its notified signers (§13).
- **The parent's contract version stays as it closed.** It isn't marked `superseded`: that status means "the fingerprint moved during sign-off", `contracts.current` hides it, and the Contract page would lose the version.
- **The parent CR:**
  - **wholly replaced** (every system it changed is replaced): it moves to the existing `superseded` side status, with the reason "Replaced by CR-1061's contract v1" and `data.superseded_by` (question 6);
  - **partly replaced:** its status doesn't change;
  - **`learned`** is terminal, so it keeps its status and shows the banner.

  `machine.py` doesn't change.
- **Conformance and act 6 never check two to-be's:**
  - On the parent, `conformance.cells` and Run checks give a replaced system's cells `not_run` with reason `replaced` ("Replaced by CR-1061 v1").
  - `rederive.stale` skips a replaced system.
  - The follow-up's contract checks that system from then on.
- **After the close** (the request loop, `core/cr/lineage.after_signed`, called by `loop.close_signing` after `contract.finalize`; `contract` still never imports `loop`): it writes the `contract_replaced` events and moves a wholly replaced parent.
  - **It doesn't touch other open CRs.** Their snapshots stand, and their Approve and close refuse until they Run again (§3).

### 7. Data: migration `0025_contract_lineage` (the request loop writes it; the contract side reviews the contract and simulation columns)

*Renumbered 19 Nov: `0024_decision_event` (ADR 0017) is on main, so this revises `0024`; ADR 0016's `exploration_link` follows as `0026`.*

| Table / column | Shape | Why |
|---|---|---|
| `cr.follows_id` | text, null, FK `cr(id)` **NO ACTION, `DEFERRABLE INITIALLY DEFERRED`** | The parent a follow-up changes |
| `cr.follows_version` | int, null; check `(follows_id IS NULL) = (follows_version IS NULL)`; composite FK `(follows_id, follows_version)` → `contract(cr_id, version)`, NO ACTION, `DEFERRABLE INITIALLY DEFERRED` | Pins the version the requester saw; the foreign key proves it exists |
| `exploration.baselines` | jsonb, not null, default `'[]'` | §3's snapshot at exploration (`[{cr, version, system, refs}]`), for the flag |
| `simulation.baselines` | jsonb, not null, default `'[]'` | §3's snapshot each full simulation ran with; the inherited cases and `inherits` read it |
| `contract.inherits` | jsonb, not null, default `'[]'` | §5's frozen baselines and results; the single source for replacement (§6) |

**The delete path (checked 19 Nov; why the foreign keys aren't `RESTRICT`):**
- **The app never deletes a CR.** No repo deletes from `cr`, and no route does.
- **`make db-clean`** runs `core.db.tools drop-scratch-schemas`, which is `DROP SCHEMA … CASCADE` on scratch schemas. Row foreign keys don't affect it.
- **The org and project deletes that test teardown runs** (`core/db/testing.py`'s `DELETE FROM org`, and the `DELETE FROM project` in migration and repo tests) cascade to `cr` (`project_id` is `ON DELETE CASCADE`), then to `contract` (`cr_id` is `ON DELETE CASCADE`).
  - **`RESTRICT` would break them.** It's checked immediately, row by row, so a parent deleted before its follow-up in the same cascade would refuse the whole delete.
  - **The fix is ADR 0014's precedent** (`business_user_department.department_id`, amended 17 Nov): NO ACTION, `DEFERRABLE INITIALLY DEFERRED`. The check runs at commit, so a cascade that removes both rows passes, while deleting a parent CR alone, with its follow-up left behind, is still refused.
  - **The downgrade sets the constraints immediate first**, as 0016's does.
- **0025's integration test** covers all of this: an org delete with a follow-up in it passes, and a parent deleted alone is refused.

- **No coverage table:** `contract.systems` already holds the refs.
- **No replacement table:** it's read from `inherits`.
- **No new status:** `superseded` exists.
- `simulation.records` already carries each record's `source`, which gains `contract:<cr>:v<n>`.
- **The downgrade** drops the five columns. Events stay, and an old `contract_replaced` event shows by its stored `reason`.

*Amended 21 Nov:* the notices add migration `0027_notice_state` (after `0026_exploration_link`), the per-person seen and dismissed state. Its shape and rule check are in §13.

### 8. API, events and logs (`make gen-api`)

| Change | Where (owner) |
|---|---|
| `CrIn.follows: CrId \| None` (§2's 409s and 422; `NOT_CONNECTED` as for any new request) | `core/cr/schemas.py`, `core/api/cr_create.py`, `intake.py` |
| `CrOut.follows: {cr, version, title, closed_at} \| null`, `followed_by: [{cr, status, archived}]`, `can_change: bool`, `change_prefill: {text, auto_route_departments, auto_route_people} \| null` (filtered, §2), `replaced: {whole: bool, systems: [{system, label, cr, version}]} \| null`, `overlaps: int`, `stale_baselines: [{cr, version, title, closed_at}]` (§3's card; Approve's 409 and the close's hold read the same list) | The request loop; the fields go in `tab_schemas.py` if `schemas.py` passes 390 lines |
| `get_cr_impact` gains `signed: [{cr, version, title, systems: [{id, label, refs}]}]` | `impact_view.py` (the request loop, reading the contract side's `coverage`) |
| `SimScenarioOut.by: "inherited"`, `inherited: {cr, version, signed_id, expected, result, explained_by} \| null`; `CrSimulationOut.inherited_left_out: [{cr, signed_id, reason}]` (as built, 20 Nov, for the approved design: with `version` and `title`, and `CrSimulationOut.baselines: [{cr, version, title, system, system_label, signed_by, closed_at}]`; `InheritsOut` has `title`, `closed_at` and each case's signed `expected`; `Signer.reason` names this contract's I-IDs, with `changed: [{id, was}]`) | `contract_schemas.py` / `sim_view.py` |
| `ContractOut.inherits`, `replaced_by: [{system, cr, version, at}]`, `stale_baselines` (the same card, while in sign-off), and `WaitingOn` with the card's text while the close holds; `can_rerun` is true in sign-off when stale (as built: on `CrSimulationOut`, which holds `can_rerun`; `ContractOut` has none; it and the hold's `WaitingOn` stay off until the request loop's Run again in sign-off and close hold merge); `ConformanceCell.reason` gains `replaced` | The contract side |
| Ledger events: `followed_up` and `contract_replaced` (both on the parent) | The request loop, the contract side |
| Logs (registered in 16 §3, IDs and counts only): `cr.follow_up_created`, `contract.overlap_found` (`{baselines}`), `simulation.inherited` (`{cases, left_out, changed, unexplained}`), `contract.replaced` (`{systems, whole}`) | both |

**As built:**
- **`CrOut` fields:**
  - `followed_by[]` adds `open`, `requester`, `created_at`, `archived_by` and `archived_at`;
  - `replaced` adds `at`, `kept` (the systems still checked against this version) and `systems[].at`;
  - `change_prefill` adds `version` and `closed_at`.
- **`ImpactOut.signed`:** `[{cr, version, title, closed_at, cases, systems: [{system, label, kind, roles, cites: [{ref, name, where}], cases}]}]`.
  - `cases` counts the signed scenarios the newest simulation runs on that system: 0 when it only reads it, null before a simulation, and null for a version closed since it ran.
  - The card's `cases` sums the known ones.
- **For you:** the `stale_snapshot` card is `{baselines, owner, yours}`.
- **Problem types (`core/api/problems.py`):**
  - Approve while stale: `409` `stale_snapshot`.
  - Change this refused: `409` `not_followable` with `reason` (`archived`, `replaced`, `not_approved`, `follow_up_archived`, `follow_up_open`) and the `cr` to open (`FollowRefusedProblem`).
  - Another project's CR: `422` `unknown_parent`.
- **The stage:** the stale row's action is `rerun_simulation`, never LOGIQ's `run_again`.
- **The close and Run again:** closes in a project run one at a time (`crs.lock_project_closes`, a transaction-scoped advisory lock). Run again's supersede reason reads "CR-1042 was approved since this simulated, so contract v1 was superseded".

### 9. Rule check (AGENTS.md)

| Rule | Holds? |
|---|---|
| 1. Facades | Yes. No new library; the sandbox, db and queue facades are reused |
| 2. LiteLLM by alias | Yes. No new model call; the frame keeps its alias |
| 3. LLMs never state a figure | Yes. The expected results are sandbox outputs the baseline signed; `same`, `changed` and `explained_by` are code; inherited params are checked equal by code (check 10); the frame sees no record |
| 4. 400 lines | New modules `coverage.py`, `lineage.py` and `prototype/inherited.py`. `contract_schemas.py` was split by ADR 0014; `schemas.py` is near its cap, so new `CrOut` fields go to `tab_schemas.py` if needed |
| 5. Big UI needs an approved artifact | Yes: §11, before any web build |
| 6. Structured logs | Four registered events, IDs and counts only; rows are never logged |
| 7. No silent fallbacks | A case left out is named with its reason on Simulate and the contract; an overlap is always flagged |
| 8. Tests and evals ship with it | PROTOLAB's frame prompt changes (`<signed>`, check 10), so it ships with eval cases (§11); LOGIQ is unchanged |
| 9. No vendor names in core | Yes: systems are IDs and labels from plugins |
| 10. Tidy | `make check` |
| Agents talk only through the ledger | PROTOLAB reads the baseline's contract and simulation rows; no agent calls another |
| Systems of record are read-only | Unchanged: nothing is written to a connected system |
| Core and plugins don't import each other | Unchanged |
| `contract` never imports `loop` | `lineage.after_signed` is called by the loop after `finalize` |

### 10. Risks

- **Exact refs miss renames and moves.** A refactor between two CRs hides the overlap, so the new CR gets no regression cases and replaces nothing, and both contracts stay in force on that system. One hop over the graph, and matching on the new CR's simulated cites at build, are the later fixes. Until then, the risk is named here and in 09's Q&A.
- **The frame may rename the skeleton,** so cases get left out. Check 10 and its retry reduce this. The eval measures `inherited_fit`, and Simulate shows every case left out with its reason.
- **An unexplained change isn't proof of a regression.** A logic change with no param (a new rounding step) reads "not explained". It's amber, never red, and never blocks.
- **A stale snapshot costs a re-run of about $4 and a wait.** Baselines are taken at exploration and at each full simulation, never live. Suppose two open CRs overlap the same system, and one closes after the other simulated. The second can't be approved or closed until its owner presses Run again.
  - That re-run costs about $4 for a full simulation, and 15–27 minutes.
  - In sign-off, it also supersedes the version, so the signers sign again.
  - Nothing ever closes stale.
- **A dependency: the overlap lookup reads exploration's chosen refs, so it's only as good as exploration's pick.** It depends on the "Business language to code" ADR, which is being drafted: requesters describe outcomes, never code, and LOGIQ maps outcomes to code. Better chosen refs give better coverage here with no change to this ADR: `coverage` reads whatever refs the exploration snapshot holds.
- **Timing:** ADR 0012 §12 steps 4–7 run until 26 Nov, and this ADR's PROTOLAB step changes the same `pipeline` and frame prompt. §12 ships first, and this ADR's step stacks on it.

### 12. The design

. It covers:
- **Change this** on an approved CR's header and on the Contract page (approved-alone versions included), and the prefilled composer with its "Changes CR-1048" chip;
- the follow-up's banner, and the parent's "Being changed in" and "Replaced by" banners (in whole and in part);
- the 409 copy ("CR-1061 is already changing CR-1048"; "CR-1061 is changing CR-1048 (archived): unarchive it to carry on"; `NOT_CONNECTED`, as Home has it);
- the stale snapshot card ("CR-1042 was approved since you simulated; Run again to include its cases") on the CR and Contract pages with Run again, Approve's refusal with the same text, and the sign-off hold in the Waiting card;
- the overlap card ("Changes what CR-1042 signed": systems and refs, informational);
- **Simulate:**
  - inherited cases with "From CR-1042's contract v2";
  - `same`, and `changed` with both figures;
  - "not explained by this request's decisions" in amber;
  - the cases left out with their reasons;
- **the Contract page:**
  - "Changes CR-1042's contract v2" with the scenario list;
  - the parent's signers and why they sign;
  - a replaced system's cells as "Replaced by CR-1061 v1";
- every new state at 390 px.

### 13. Amended 21 Nov 2026: follow-up notices

§11's "Later" item is in scope and being built (owner the request loop), the 2026-11-21 follow-up-notices design (its `DESIGN-NOTE.md`, and `IMPLEMENTATION-NOTES.md`'s "API" for the shapes). It's outside the repo.

**The decisions:**
1. **The bell's count:** notices don't count. The number stays questions only. An unseen notice shows a dot (the count badge with no number) when nothing else is waiting, and the bell's name says "1 new notice". Opening the bell marks its notices seen.
2. **Dismissing:** Dismiss, with a 6-second Undo, from For you or the bell, through one store. A notice also goes when its state goes. Seen only clears the dot. There's no timer.
3. **A withdrawn or rejected follow-up:** its notice goes, with the banner.
4. **The parent's requester at the close** gets the `contract_replaced` notice too. This extends §5 and §6, which named only signers.
5. **Which signer is notified:** the people who signed the parent's closed version for their department (the `contract_signed` event's person), plus tagged people who signed, less anyone who has left the project. This extends §5's "notified". Anyone in the follow-up's own signer set is left out: they sign it, so they aren't only notified.
6. **Focus:** the notice is the parent's focus card on For you.
7. **`/inbox/`:** notices stay out of it for now.
8. **The rename:** the button "Change this" reads **"Request a change"**. It's a label only: `can_change`, `change_prefill`, `followed_up`, `not_followable` and every route stay. This ADR keeps the old name in its text.

**Who gets what** (`core/cr/notices.py`, pure over the bundle and the parent's events):
- **`follow_up_started`** goes to the parent's owner for each `followed_up` event whose follow-up is open (§2's meaning, archived included), unless the owner raised the follow-up. At the close it gives way to `contract_replaced`.
- **`contract_replaced`** goes to decision 5's signers and the parent's owner, less the follow-up's requester and anyone in the follow-up's frozen signer set. A parent approved alone notifies only its owner. A requester who also signed gets one notice, in the signer's words.
- **Access roles never decide who gets one.** A viewer who signed gets it, and an admin who didn't, doesn't.
- The counts (`same`, `changed`, `left_out`) come from the follow-up's `contract.inherits` entry for that parent version, never from a model.

**The data:**
- **Notices are derived, not stored.** Each is a ledger event on the parent (`followed_up` or `contract_replaced`), and its ID is the event's ID.
- **Migration `0027_notice_state`** (after `0026_exploration_link`) holds the per-person state:

  | Table / column | Shape | Why |
  |---|---|---|
  | `notice_state.person_id` | uuid, FK `person(id)` ON DELETE CASCADE | Whose state |
  | `notice_state.event_id` | bigint, FK `event(id)` ON DELETE CASCADE | The notice (the parent's event) |
  | `notice_state.org_id` | uuid, FK `org(id)` ON DELETE CASCADE | Org-scoped, as every table |
  | `notice_state.seen_at`, `dismissed_at` | timestamptz, null | Seen clears the dot; dismissed hides it; Undo clears `dismissed_at` |

  The primary key is `(person_id, event_id)`. `# Note:` one row per person per notice, no expiry; add one if the table grows.

**The API (`make gen-api`):**
- `GET /api/notices?project_id=` (`get_notices`): the caller's undismissed notices, newest first, archived parents left out (as `get_inbox`).
- `POST /api/notices/seen {ids}`: 204, idempotent. An ID that isn't the caller's is ignored, never a 404.
- `POST /api/notices/{id}/dismiss` and `POST /api/notices/{id}/restore` (Undo): 204, idempotent, or 404 when the notice isn't the caller's.
- **All are open to viewers.** Seen, dismiss and restore join the gate's `ANY_ROLE_POSTS`, which stays POST only (Undo is a POST for that reason; a DELETE stays refused), and each handler checks the notice is the caller's.
- For you gains two `Card` kinds, `follow_up_started` and `contract_replaced` (`core/cr/for_you.py`), first in `cards` on the parent.

**Logs (proposed for PRD 16 §3, counts only):** `notice.seen` (`attrs.count`, the notices newly marked) and `notice.dismissed` (`attrs.kind`, and `attrs.undone` on Undo). Never a person, a name or a title. Reading notices logs nothing.

**Rule check (AGENTS.md):**
- **Facades, LiteLLM, rule 3:** no new library and no model call. Who gets a notice and every count is code.
- **Rule 4:** `notices.py` is new; the routes go in their own module if `cr` routes are near the cap.
- **Rule 5:** the design is approved.
- **Rule 6:** two registered events, counts only; nothing personal is logged.
- **Rule 8:** `0027` is reversible (the downgrade drops the table) and ships with an integration test: upgrade, the cascade on a person delete and an event delete, then downgrade. `notices.py` ships with unit tests for every recipient rule above. No agent changes, so no eval.
- **The ledger:** notices read events only; no agent is involved. Systems of record are untouched.

## Options rejected

| Option | Why not |
|---|---|
| **Reopen the approved CR in place** (lift the edit lock, and add `approved_for_dev → in_business_review`) | The signatures are pinned to a version and fingerprint, so changing the version underneath them breaks PACTIQ's audit, and the signed version would have to become unsigned. The developers working to the signed contract lose their target mid-flight. It also gives no answer for a *different* CR that overlaps, which is the common case. |
| **RAG over contract text** (embed statements and scenarios; retrieve similar contracts) | Similar isn't the same (PRD 05 §7). The contract already stores the exact refs it covers, so lookup on refs is exact, cheap and explainable, while retrieval would add a model step no code can verify, and a false hit would bring in signers who have nothing to do with the change. PRD 09's answer stays true: "Decisions use exact lookup, impact uses graph traversal, and only prose uses hybrid RAG." |
| **A model maps the baseline's schema onto the new frame** | ADR 0012 §12.4 rejected the same mapping for two frames: no code can verify it. Check 10 keeps the names, and a case that doesn't fit is left out by code, with its reason. |
| **A coverage table written at sign-off** | It duplicates `contract.systems`. A scan is enough at MVP scale (the `ponytail` in §3). |
| **Replacement per assertion** | Two frames' as-is derivations on one system: double the act 6 runs and two traces that may conflict. Per system is sound because the follow-up re-asserts every inherited case that fits. |
| **Marking the parent's version `superseded`** | That status means "the fingerprint moved in sign-off", `contracts.current` hides it, and the parent's Contract page would lose the signed version. |
| **Parent's signers always required** | When nothing they signed changes, asking them signs the same behaviour twice. They're notified instead (question 2). |
| **Live baselines in `current_fingerprint`** (the first draft) | Review: another CR's close would move this CR's fingerprint and supersede its version in sign-off, resetting approvals for a change its approvers never touched, and a ripple step would have to re-settle every open CR. A snapshot with an informational card is simpler and never surprises signers. |
| **Blocking Approve on an unexplained change** | Code can't tell intent from a logic change with no param. Shown, never blocking (question 4). |

## Consequences

- An approved CR is changed only through a follow-up. The in-place paths (edit while waiting, edit after a cancel) are unchanged, and the boundary is the close (§1).
- Every new CR is checked against what its project already signed, by code, at sandbox cost only (no model call for inherited cases; the frame prompt grows by one skeleton).
- A replaced (contract version, system) is never checked again: conformance and act 6 check the contract that replaced it. Disjoint contracts on one repo stay in force side by side (as built, 20 Nov).
- Another CR never moves a CR's fingerprint, and never supersedes its version by itself. A stale snapshot blocks Approve and the close until the owner runs again (§3).
- `machine.py` and the routing table don't change, and LOGIQ doesn't change.
- Any approved CR can be changed or be a baseline, CR-1042 included.
