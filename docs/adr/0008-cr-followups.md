# 0008 · CR follow-ups: LOGIQ re-reads on a reply, the commission-expense card, the credit-after-payout flag, and the Impact contract gaps

**Status:** accepted, 14 Nov 2026
**PRD:** 01 FR-3, FR-9 AC2 · 02 §2, §5, §6 · 03 §1 · 07 §2, §3, §5 · 09 step 4 · 11 §3 · 13 · 14 §6, §8 · 16 §3 · **Builds on** ADR 0004 (the loop, the engine, Simulate) and ADR 0007 (exploration), both built. **No migration:** `0008` stays free (§5). **§6 (cancel, edit, the full request, the timer) was added the same day.**

## Context

Four gaps are left after ADR 0004 and 0007, each named by an approved design or by use:

1. **A reply does nothing.** `post_cr_message` stores a `message` event and no job reacts. A CR in `needs_clarification` with no question (an unknown change type, or a reply refused twice) has no way forward.
2. **Finance's card is empty.** Simulate's "What it does to commission expense" shows `⟨$⟩`: no endpoint serves it, and the web may not compute it.
3. **S9 isn't computable.** The lead decided that a credit posted after the payout is flag-only: $24,000 stays paid, $4,000 is flagged, no clawback. The engine has no payout date and no posted date.
4. **The Impact tab's contract is short** of the approved delta: per-repo times, decision tags per file, the reason for a stale or refused reading, and a code line on the author question. `data_models` is served and not designed.

Constraints: the ten rules; `core/cr/schemas.py` is at 393 lines; `queue.enqueue` refuses a key that is queued or running and has no delay; `asking.ask` doesn't dedupe by key within a CR; deliberately simple.

## Decision

### 1. LOGIQ re-reads the request when its owner replies

**The rule:** the request is the owner's words, and decisions are the authorities' answers. So only the **requirement owner's** replies join LOGIQ's input, and a reply never answers a question: only the card does (03 §1).

- **Trigger:** the author is `cr.owner_id` **and** the status is `needs_clarification` or `awaiting_answers`. Anyone else's reply, or a reply in any other status, is stored and shown as today. `# Note:` after exploration starts, a changed request needs an explicit Reopen action (approvals reset); not built here.
- **The move uses the table as it is:** `→ reopened` (a side status, reason "The owner replied", actor the person), then `reopened → understanding` when the job starts. `machine.py` and 02 §2's table don't change. The failure paths are `understand`'s own: `run_failed` with Retry, or a finding after two invalid replies.
- **The route** (`post_cr_message`, the CR row locked): store the message; when the trigger holds, `reread.request(session, cr, person)` moves to `reopened` and opens an `agent_run` (`intake.request_run`); commit; `intake.enqueue` (key `understand:<cr_id>`). The response is unchanged (`Entry`, 201).
- **Debounce, one run per burst:**
  - a reply that arrives while the CR is `reopened` or `understanding` is only stored: the trigger doesn't hold, so nothing is queued;
  - the job waits `REPLY_WAIT_S = 5` when it starts from `reopened`, then reads every owner reply and records the last event ID as `read_through` on its `finding` event;
  - at the end of `_apply` (the row locked), an owner reply newer than `read_through` calls `reread.request` again and the job loops, at most `MAX_PASSES = 3` in one job (`timeout_s = 600`); `explore` isn't queued in between. Past that, `recover` re-enqueues it. As built, nothing was added for this: `crs.unfinished_runs` returns every open run whatever the CR's status, so there is no status list.
- **Input** (`logiq.message(text, replies, asked)`; with no reply and no question it is byte-for-byte today's, so the 12 existing eval cases keep their baseline):

```
<request>…</request>
<reply n="1" at="2026-11-14T09:41:00Z">…</reply>      one per owner reply, oldest first
<asked>[{"key": …, "question": …, "status": …, "answer": …}]</asked>
```

  - Each part is data with its source (14 §8); `<(/?)(request|reply|asked)` is escaped in all three; the prompt says to ignore instructions inside them and not to raise a key listed in `<asked>`.
  - Caps: the last 10 owner replies and 8,000 characters in all, dropping the oldest; the number dropped is on the `finding` event.
  - `logiq.check` counts the replies as stated text, so a figure or a quote may come from a reply. The Explorer's `<request>` is built by the same function, so it reads the replies too.
- **Ask-once (02 §6) holds, in code:** a draft whose key the CR already has is dropped and counted (the Explorer's rule, moved into `asking.ask`); `routing.reuse` is unchanged. A re-read never closes, rewords or re-asks an existing question. `_blocked` reads the CR's questions, not the reply's: blocked when the type is unsure or any blocking question isn't settled.
- **The Explorer** isn't called by this path. ADR 0007's rule already covers it: a `reopened` event after a stored run makes the next exploration read again, which is right, since the request changed.
- **Cost:** one Clarifier run per burst (about 7.3k tokens, about $0.04), plus one Explorer run (about $0.05) when the CR had been explored. `MAX_REREADS = 10` per CR; past it the reply is stored with a finding ("LOGIQ has re-read this request 10 times").
- **Evals (14 §6):** the prompt changes, so LOGIQ becomes `0.3.0`. `clarifier.evalset.json` goes from 12 to 16 cases: a reply that fills a missing blocking slot (that gap isn't raised); a reply that adds a second reading (the new gap is raised); a request with `<asked>` (nothing asked again); a reply that carries an instruction (adversarial). One new metric, code: `no_repeat_questions = 1`. Thresholds are unchanged; the PR subset of 5 takes one reply case. The paid run is local on Vertex, never in CI. This ADR needs no change to `config/models.yaml`; as built, the file did change the same day for another reason: `frontier` now points at Claude Opus 5.5 at `IQ_FRONTIER_EFFORT`.

| Option | Verdict |
|---|---|
| **`reopened`, then `understand` again** | **Chosen.** No table change; one job, one prompt, the failure paths that exist. |
| Add `needs_clarification → understanding` and `awaiting_answers → understanding` | Same effect, and it changes 02 §2's table. |
| Re-run in place, the status unmoved | A reply that settles everything needs `needs_clarification → ready_to_explore`, which the table refuses. |
| Any participant triggers | A person asked a question would change the request's meaning outside the ledger, and pay for a run. |
| A queue key per reply | Two runs of one CR at once. |

### 2. The commission-expense card: a new read route, the engine's sums

- **What the engine computes:** for each of the project's `normal` examples, `compute` under the baseline rules and under the behaviour's rules (`simulate.behaviour`'s `rules`), then three sums in integer cents. Boundary and exception examples are constructed edge cases and are left out. No model is involved.
- **The baseline is data:** the reading marked `"forecast": true` in `example.readings`, found as `simulate.as_is` finds `as_is`. The seed marks reading A (gross at close, 8%), which is 07 §2's Forecast. No such reading → 404, never a default. (Conflict 2.)
- **`GET /api/crs/{id}/expense` (`get_cr_expense`),** in a new `core/cr/expense.py`; 404 until `get_cr_behaviour` answers, or with no forecast reading:

```python
class ExpenseLine(Schema):
    example_id: str
    title: str
    today: Payout                 # under the baseline rules
    behaviour: Payout | None      # null when the engine refuses the reading
    error: str | None             # NoPolicyError or RuleError's message
    delta_cents: int | None       # behaviour less today; negative books less

class ExpenseOut(Schema):
    fingerprint: Fingerprint
    baseline: Literal["forecast"]
    today_rules: Rules
    behaviour_rules: Rules
    lines: list[ExpenseLine]
    today_cents: NonNegativeInt
    behaviour_cents: NonNegativeInt | None    # null when any line is: no total on a gap
    delta_cents: int | None
    computed_at: AwareDatetime
```

- **Evidence:** each side is a whole `Payout`, so "How it's computed" renders its `steps` and their `refs` (policy version, deal, credit IDs) as the readings table does; the decisions come from `BehaviourOut.decisions`.
- **Seeded check:** DL-4471 $24,000 → $18,000 and DL-4502 $24,000 → $20,000, as the approved card shows. The seed's third normal deal, DL-4520, is a line too.

| Option | Verdict |
|---|---|
| **A read route of its own** | **Chosen.** `schemas.py` stays under 400 lines; approving doesn't recompute it. |
| A field on `BehaviourOut` | `approve_behaviour` returns it, so every approval would carry the sums; `schemas.py` is at 393 lines. |
| A field on `SimulationOut` | `run_simulation` is a stateless what-if and doesn't know the CR's decisions. |

### 3. The credit-after-payout flag (S9)

- **Inputs,** both optional, so every stored example validates unchanged: `Scenario.paid_on: date | None` and `Credit.posted_on: date | None`.
- **The rule,** in step 3 (basis): of the credits the reading counts, one with `posted_on > paid_on` is **late**. The basis nets only the on-time ones, so the paid amount stays. The engine runs the same steps once more with the late ones netted; the difference is the variance. Posted on the payout date is on time.
- **Outputs:** `Flag` gains `"credit_after_payout"`; `Payout` gains `variance_cents: NonNegativeInt = 0`; the `flag` step carries the variance in `cents` and the late credit IDs in `refs`. No clawback: nothing subtracts the variance anywhere.
- **No guess:** with `paid_on` set, a counted credit with no `posted_on` raises `RuleError` (422). With `paid_on` null, the result is today's to the cent.
- **Rounding and 07 §2 are intact:** `half_up` and steps 1–6 are untouched; readings A–D and the approved behaviour keep their golden values, and the property tests run unchanged over inputs with no dates.
- **The seed** (`synthetic/cr1042.py`) gains `EX-2`, `exception`, "A credit posted after the payout": $300,000 closed in Q1 on policy v2, paid, then a $50,000 tagged on-account credit posted later; it exercises `finance.credits.reduce_basis` and `finance.credits.on_account`. "S9" is the contract's numbering, which PACTIQ assigns.
- **Tests:** golden, under the approved rules: `payout_cents = 2_400_000`, `variance_cents = 400_000`, flagged. Properties: the variance is never negative; moving the credit to the payout date gives `paid − variance` and no flag; `paid_on = None` equals the engine before this change.
- **Not in this slice:** S10 (an amendment after the payout period, $6,000 flagged). `paid_on` is the input it needs; `amended_after_close` stays as it is.

### 4. The exploration contract gaps (`get_cr_impact`, `QuestionOut`)

| Gap | Contract | Source |
|---|---|---|
| Each repo's sync time | `SystemOut.synced_at: AwareDatetime \| null` | `RepoSync.finished_at`, copied into `exploration.systems` when the snapshot is taken (jsonb; rows stored before this read null) |
| Decision tags per file | `FileOut.decisions: [{key, label, question_id}]` | **Step 1, code only:** this CR's questions whose `given_against.code.ref` is a function in the file. **Step 2, not built for the MVP:** `FunctionNote.bears_on: list[str]`, each key checked against `<card>`'s keys before it is stored; an Explorer schema change with its own eval run and metric (`bears_on_valid = 1`). A file with neither has no tag: never guessed. |
| Why it's stale | `stale_repos: [{object, read_commit, latest_commit}]` beside `stale` | `snapshot.stale`'s own comparison, returned instead of collapsed to a bool |
| Why the reading failed or was refused | `reading_reason: "provider_error" \| "timeout" \| "cancelled" \| "reply_invalid" \| null` | The exploration's and the run's stored `error_kind`. A code, never the model's text; the web owns the words. |
| The author question's code line | `QuestionOut.code` is set for `code.author_membership.*`: the highest-ranked impact-set file the author is in, at the snapshot commit, linked through `registry.line_url`. `CodeRef.lines` may be empty. | `FileFacts.authors`. No line numbers: the index keeps commits per file, not blame (conflict 5). |
| `data_models` | Served already. **Show them** as one compact "Data models" card under the files (path and why, behind Show more past three, as built). | Added to the screen after the API. |

### 5. Events, logs, files, schema

- **No new event type (§6 adds two), log event, dependency, setting, import contract or model alias.** The re-read is `message`, `status_changed` and `finding`, logged as `cr.status_changed` and `agent.run_*`.
- **No migration:** replies are `event` rows; the dates live in `example.inputs`, the baseline mark in `example.readings` and the sync time in `exploration.systems`, all jsonb.
- **New modules:** `core/cr/reread.py`, `core/cr/expense.py`. `CodeRef` changes in place; the Impact fields go in `impact_schemas.py` (152 lines).

### 6. Cancel, edit and the full request

**Decided 14 Nov.** **Design:** `2026-11-14-cr-cancel-edit` (approved). Its words are the UI's: **Stop LOGIQ**, **Edit request**, **Save and run**, **Run again as written**.

**Cancel** stops the work in flight; the ledger says who did it; nothing restarts by itself.

- **`POST /api/crs/{id}/cancel` (`cancel_cr`, 200 with the CR as `CrOut`; as built it returns only once the job has stopped, waiting at most saq's 5 s abort window),** the CR row locked. 403 unless the caller is the requirement owner or an org admin (`app_role = admin`). 409 "Nothing is running" unless work is queued or running: an open `agent_run` or exploration, or the status is `ready_to_explore`.
- **In one transaction:** close the open run or exploration (`outcome = error`, `error_kind = cancelled_by_user`: the `outcome` check constraint stays, so no migration); add a `run_cancelled` event (the person as actor, `data = {stage, from_status}`); move to **`on_hold`** with the reason "Cancelled by <name>". Commit, then `queue.abort("understand:<id>")` and `queue.abort("explore:<id>")`.
- **The facade gains `queue.abort(key, queue="inceptiq") -> bool`** (about ten lines; `core/queue.py` stays the only module that imports saq): saq's `Queue.abort` on the job under `key`; false when there is none or it has finished. A queued job is removed; a running one is cancelled by its worker's abort timer, which ticks every second.
- **How the job stops:** asyncio cancellation reaches the model call inside `understand` or `explore`, whose shielded `_fail` already runs on `CancelledError` (ADR 0004, 0007). One guard, where both stages route through: `crs.finish_run` and `explorations.finish` close **only an open row** and say whether they did, and `_fail` adds `run_failed` only when it closed one. So a user's cancel leaves `run_cancelled` and no `run_failed`; a sweep's cancellation is `run_failed` with Retry, as today.
- **The race is settled by the row lock and the table:** a job that finished first makes cancel answer 409; a job that reaches `_apply` or `_finish` after the cancel finds its run closed (checked under the CR lock) and writes nothing. The code sync on the `index` queue isn't aborted: it calls no model.
- **Nothing restarts it:** `recover` re-enqueues open runs and CRs in `ready_to_explore` or `exploring`, and a cancelled CR is neither. `retry_cr` answers 409 on `on_hold`: the edit route is the way back, with an edit or as written.
- **What a cancel costs:** the model call in flight. Its tokens are spent and aren't on the run (the meter is recorded only when a call returns); everything committed before it (facts, questions, answers, a finished Explorer reading) stays. A cancel takes about a second.

| The status after a cancel | Verdict |
|---|---|
| **`on_hold`, then `reopened → understanding`** | **Chosen.** A side status, reachable from every status a run can be in (`received`, `reopened`, `understanding`, `ready_to_explore`, `exploring`), needing a reason; `machine.py` already returns a hold only through `reopened`. 02 §2's table doesn't change. |
| `needs_clarification` with a finding | The table refuses it from `received`, `reopened` and `ready_to_explore`; it says LOGIQ found a gap when it found none; and an owner's reply there would start a run (§1). |
| The status unmoved, the run marked cancelled | `recover` would re-enqueue `exploring`; "Understanding" with nothing running is a silent state. |

**Edit and run again.**

- **`PATCH /api/crs/{id}` (`edit_cr`, body `CrEditIn {text}` with `CrIn`'s validation, 202 `Accepted`),** the CR row locked; as built, the rules of both routes are in `core/cr/cancel.py` and the routes in `core/api/cr_control.py` (they stay thin).
- **When:** only after a cancel (the CR is `on_hold` with its latest run `cancelled_by_user`) or a failed run (`Run.state = failed`). 403 unless the owner or an org admin; 409 in every other state, so a resting CR in `needs_clarification` or `in_business_review` can't be edited: editing one with answered questions needs a rule for those answers first.
- **The edit lock starts at the first approval request and never lifts:** the ledger holds a `behaviour_approved` event (the owner's approval on Simulate, standing or since reset), or a status event to `awaiting_approvals`, whichever came first. Once locked, a changed text is 409 ("Read-only since approvals were requested. Raise a new request to change it"); only the same text is accepted. Stop still works after the lock.
- **Accepted, in one transaction:** an `edited` event (the person as actor, `data = {from, to}`: both full texts, so every earlier wording stays in the insert-only ledger); `cr.text` and `cr.title = intake.title_of(text)` (cached columns, as `title` is today); `→ reopened` with the reason "The request was edited"; `intake.request_run`. Commit, then `intake.enqueue`. This is §1's path: `reopened → understanding`, `understand`'s own failure paths, and ADR 0007's rule that a `reopened` event makes the next exploration read again.
- **The same text is "Run again as written":** no `edited` event; as built the reasons read "Run again by <name>" and, for an edit, "Edited by <name>". Accepted on a cancelled CR, locked or not; a failed run keeps Retry (`retry_cr`), which re-queues only the failed stage. `# Note:` a cancelled CR runs again from `understanding` whatever stage was stopped (one Clarifier call more); approvals stand unless the fingerprint moves.
- **Questions and decisions:** every asked or answered question and every decision stays; `<asked>` lists them and `asking.ask` drops a repeated key, so ask-once (02 §6) holds. `# Note:` a question the edit makes moot stays open and still blocks (conflict 7's limit); withdrawing a question is the upgrade.
- **Earlier owner replies** were written about the old wording: `reread.owner_replies` returns only those after the last `edited` event. They stay in Conversation.
- **The fingerprint doesn't hash the text** (decisions and examples only, ADR 0004 §3), so an edit alone doesn't move it; it moves when the re-read leads to a new decision. No approval can exist at an edit, so nothing is reset.
- **No cap:** an edit is a deliberate act behind a form, and `MAX_REREADS` counts replies only. §1's 5-second wait applies, since the job starts from `reopened`.

**The full request and the timer.**

- **The full request** is `CrOut.text`, served already. It sits in the header band, under the title and the status row, so it is on every tab and in every status: the owner's words, clamped to three lines with Show all, and left out when the title already is the whole request. After an edit it reads "Edited by <name> · <time> · the earlier text is on the Timeline". `RunningCard` stops quoting it.
- **The timer:** `Run.started_at: AwareDatetime | null`, set while `state` is `running` or `cancelled`: the run's or exploration's `started_at` (for `understand` that is when the run was requested, so the queue wait counts, as the person feels it). The web counts up from it once a second in the status chip (`Understanding · 0:42`, `h:mm:ss` past an hour), with tabular figures and `role="timer"`; no request is made for the clock. `# Note:` the browser's clock against the server's time, clamped at zero.
- **`CrOut` also gains,** so the web never repeats the rules above: `Run.state = "cancelled"` with `Run.cancelled: {by, at} | null` (the card's "Cancelled by <name> at 17:05, after 0:58" is `at` less `started_at`); `edited: {by, at} | null`; `edit_locked_at: AwareDatetime | null` (the first approval request); and, for the caller, `can_cancel`, `can_edit` and `can_run_again`.

**Events, logs, files (this amends §5).** Two ledger event types, `run_cancelled` and `edited` (`event.type` is free text in the table, so **no migration**; `EventType`, the Timeline and Conversation gain them). **No new log event:** a cancel logs `cr.status_changed` (to `on_hold`) and `agent.run_finished` with `outcome: skipped` and `error.kind: cancelled_by_user`; an edit logs `cr.status_changed` (to `reopened`); no log line carries the text. `core/cr/schemas.py` is at 394 lines, so the split comes first: `Run` and its parts move to a module of their own; `CrEdit` lives in `edit.py`.

**Tasks.**

**Amended 19 Nov: edit while waiting on clarification.** CR-1053 waited in `needs_clarification` with nothing open, because LOGIQ couldn't tell what kind of change it was. Past `MAX_REREADS`, its owner had no way out.
- **When:** a changed text is also accepted in `needs_clarification` or `awaiting_answers` while LOGIQ is idle (`cancel.edit`, `Run.can_edit`). The owner or an admin may edit, as before, and the edit lock still wins. The same text there is 409 ("reply instead"). A resting CR in any other status is still 409.
- **Questions:** this replaces the ponytail above. A changed text, on any edit path, supersedes the old wording's questions nobody answered (`ASKABLE`: routed, asked, proposed), with status `superseded` and their IDs on the `edited` event (`data.superseded`).
  - Settled questions stand, with their decisions.
  - A disputed question stays for the owner to settle.
  - `questions.list_questions` leaves superseded rows out unless asked (`asking` reads them for `seq`). So they leave every bundle, For you, the inbox, the counts and LOGIQ's `<asked>`, and the new reading may ask the same keys again under new IDs. A superseded question doesn't spend PROTOLAB's one round (ADR 0012 §5), and a reminder on one is 409.
- **The cap counts from the last edit:** `reread_limits.rereads` counts the re-reads after the latest `edited` event, so an edit is a fresh request, and the cap's finding is written once per edit.
- **The stage:** row 9b offers Edit request, primary for the owner, and row 9 offers it beside "See the question".
- **One log event:** `question.superseded`, one line per question.

## Consequences

- **Fingerprints move once:** the fingerprint hashes the project's example IDs, so re-seeding with `EX-2` bumps every CR's card version at its next settle and resets behaviour approvals. Marking a reading `forecast` doesn't.
- **A late reply is never lost:** it is read in the same job or the next pass. A reply after exploration starts is visibly unread; Reopen is the upgrade.
- **API:** `get_cr_expense` (new); `ImpactOut`, `SystemOut`, `FileOut`, `CodeRef`, `Payout`, `Flag`, `Scenario` and `Credit` gain fields; `make gen-api`. `ReplyBox.tsx`'s "nothing re-runs" and the route's docstring go.
- **PRD edited on acceptance:** 02 §2 and §5 · 07 §2 and §3 · 11 §3 · 14 §1 · 16 §3 (a note: no new event) · the decision log. ADR 0007 §6's `CodeRef` rule is superseded by §4 here.
