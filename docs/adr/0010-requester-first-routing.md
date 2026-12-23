# 0010 · Requester-first clarification and confirmed routing

**Status:** accepted, 14 Nov 2026. Amended by [ADR 0014](0014-business-users-and-sign-off.md)
**PRD:** 01 FR-4 AC3, FR-11, FR-13 AC5, FR-18 · 02 §3, §5 · 03 §1, §3 · 11 §2, §3 · 16 §3 · **Builds on** ADR 0004 §5 (routing, asking, answers), ADR 0007 §5 (author questions) and ADR 0008 §1, §6 (re-reads, the edit lock). **Migration:** `0009_cr_auto_route_roles`.

## Context

On CR-1044 ("Cash flows should be by calendar year?") every Clarifier question went straight to `comp-owner` ("D1 asks comp-owner: Is this a request to switch … comp was asked at 17:02"), though only the requester could say what they meant. Today `asking.ask` routes every question by its key's authority role (`routing.route`); only routed people may answer (`answers.answer`); For you prints role slugs.

Decided: (1) intent and scope questions go only to the requester by default; (2) when a question needs a department's authority, LOGIQ proposes it ("This needs Finance (comp-owner) to decide. Ask them?", **Ask** / **I'll answer**), and the requester can also tag a department; (3) auto-routing is off; instead the Home composer has a department picker ("All departments", or the few the requester knows the change touches), stored on the CR, whose departments get their questions directly; (4) the requester may answer a department's question: it is accepted as "stated by the requester, not yet approved by <dept>", and that department's approval is required before the contract is final; (5) For you says who is asked, in plain words.

Constraints: the ten rules (routing is code, rule 3); `core/cr/schemas.py` is at 300 lines, `web/features/requests/helpers.ts` at 388; no code finalises a contract yet (PACTIQ's sign-off isn't built, and nothing moves a CR to `awaiting_approvals` or `approved_for_dev`); another session is building Home's suggestions UI in `web/features/requests/`. **Rule check:** no rule is broken.

## Decision

### 1. Who is asked: one pure function, in code

`routing.plan(key, needs_authority, holders, owner, roles, auto_route_roles) -> Plan` replaces `routing.route` at the one ask path (`asking.ask`). `Plan` is today's `Route` plus `proposal: bool`.

| The question | Goes to |
|---|---|
| Its key maps to no role, **or** it sets no engine rule (`needs_authority` false) | **Always** the requester, as `requirement-owner`, even with every department selected |
| It needs authority, and the requester holds that role | The requester alone, with authority |
| It needs authority held by others, and its role is in `cr.auto_route_roles` | Its **department** directly, `asked`: the holders of every role of that role's department that is in `cr.auto_route_roles` (but the requester), any of whom decides; nobody holds one → Assign the role |
| It needs authority held by others, and its role isn't in the list (the default: empty) | **Proposed:** the requester, with the department suggested |

- **`needs_authority`** is set on the `Draft`, in code: a Clarifier or Explorer draft needs authority when any of its options sets an engine rule (`Option.rules`, the same signal the eval scores as a gap); an author question (`code.author_membership.*`) always does (dev-lead's fact). So "which cash flows?" is the requester's, and "do on-account credits reduce the basis?" is Finance's. No prompt or schema change for LOGIQ.
- **A department means all of its roles, everywhere**: auto-routing, Ask, a mention and an approval all reach every holder of every role of the department. `core/risk/raci.py` `DEPARTMENTS` (department → roles, in the pickers' order) is the same map as `web/features/requests/roles.ts`, and a core test parses `roles.ts` so the two can't drift. `# Note:` a constant on both sides until the Business profile redesign moves departments and roles into the API.
- **Intent never auto-routes**: the list only skips the confirm step for questions that need authority, so the CR-1044 pattern can't return through it.
- **`loop.reroute`** (the cap and assign-a-role path) re-routes by the question's **stored** `authority_role` and plan, never by recomputing from the key, so a tag or a proposal is never undone: the requester's stays theirs, a department's keeps the holders it was sent to, and one nobody held goes to the holders of every role of its role's department.
- `routing.reuse`, the per-person cap (5, most money first) and ask-once are unchanged. A requester-first CR puts every question on its owner first, under the same cap.
- **Amended 23 Nov: intent stays with the requester; a rule goes to its area's department.** LOGIQ's options no longer carry engine rules (`Option.rules` is gone: nothing in the backend may bias the models toward one domain), so "sets an engine rule" can't decide `needs_authority` any more. Instead the Clarifier and the Explorer label each ambiguity `decides: "intent" | "rule"` (LOGIQ 0.10.1): `intent` is what the requester wants the change to do; `rule` is how an existing business policy or system rule works, which an owning department decides. `asking.draft` sets `needs_authority = (decides == "rule")`. A rule question goes to its key's area's department when the Matcher picked one (ADR 0014 §2), by the table above (the requester signing off, mentioned people, auto-routed, else proposed); with no pick (`none`, `ambiguous`) it is the requester's. An intent question is always the requester's, whatever its area's pick and even with every department auto-routed, so decision 2 (intent never auto-routes) holds; no Matcher call is made for its area. The premise question (`request.premise`, LOGIQ 0.9.0) is always the requester's: code sets it `intent` whatever the model wrote (`explore_read.premise`). The author question, the close call and the guess check keep their own drafts. Stated answers (§3), proposals (§2) and `auto_route_departments` and people are unchanged.

### 2. Propose, then confirm: two question statuses

```
routed ─(this round)─→ asked                      to the requester, or (auto, or Ask) to the department
routed ─(this round)─→ proposed ─ Ask <dept> ───→ asked (its holders) | routed (nobody holds it: Assign the role)
                                ─ I'll answer ──→ stated
asked (to a department) ─ the requester answers ─→ stated
stated ─ the department approves, same answer ──→ confirmed  (fingerprint unchanged)
       ─ the department chooses another ────────→ confirmed  (supersedes; fingerprint moves, approvals reset)
```

- **`proposed`:** waiting on the requester, with a department named in `authority_role`. It counts as waiting (`WAITING`, the inbox's `OPEN`, the per-person cap) like `asked`. **I'll answer** is a UI step (the options open); nothing is called until the answer.
- **Ask / tag:** `POST /api/questions/{id}/department {roles}` (§5). **Ask** and **tagging** (the question card's "Ask a department", one department) both send **every role of the department** (`roles.ts`; decided 14 Nov: all roles in the department for now), on any question still waiting on the requester, or as an @mention in a reply (below). It sets `routed_to` (every holder of those roles, each of whom may decide), `authority_role` (the question's own role if it is among them, else the first sent; `# Note:` revisited with the Business profile redesign of departments and roles), `routing_reason` ("Sofia asked Finance (comp-owner)"), status `asked` within the cap, and adds a `department_asked` event `{question_id, roles}`. The requester may also redirect a question already asked of a department and not yet answered (after a "Not mine?").
- `# Note:` the roles sent aren't stored on the question; one asked of a department nobody held comes back on `reroute` through its stored `authority_role`'s department (`DEPARTMENTS`), which is the same roles while a department is all of its roles. Store the roles sent if a role-level pick is ever built.
- **Who may answer** (`answers.answer`): the people it's routed to, as today, **and the requester on any question of their CR.** An answer from someone holding the authority role (or from the requester on their own `requirement-owner` question) decides it, as today. The requester's answer on a role they don't hold is **stated** (§3). 409 when the department has already decided it; they can change a `stated` answer freely until then.
- **Disputes count authorities only:** the requester's stated answer never makes a question `disputed`; a holder who differs from it decides.

**@mention in a Conversation reply.** Structured, never parsed: the reply box's @-picker lists departments (`roles.ts`), at most 3, and the web sends each picked department as all of its roles, `mentions: [{roles}]`, beside the text (§5). The text is never scanned for "@"; no model reads the list.

- **Only the requirement owner's mentions act** (403 for anyone else's, never silently dropped). `# Note:` mentions by others, which would only notify, are the upgrade.
- **Each mentioned department** runs Ask's path (`departments.send` with the department's roles) on every question of the CR still waiting on the requester (`proposed`, or `routed`/`asked` to them only) whose `authority_role` is one of its roles: the same holders, the same `department_asked` event, the same cap.
- **No such question:** the department is still brought in, and nothing is decided. The holders of all its roles get a For you card ("Sofia mentioned Finance on CR-1044", with the reply's text), and its roles are Consulted in the RACI ("Mentioned by the requester"). The card shows the latest mention per department, until the CR is approved for dev or closed, and never as the focus card while a question or approval waits on that person. Nobody holds any of its roles → the owner's Assign-the-role card names the department's first role.
- **Stored on the reply:** the `message` event's `data.mentions = [{roles, asked: [question_id]}]`, one per department, so the views read what happened rather than re-deriving it; logged as `cr.department_mentioned` (`attrs`: the roles, the count asked; never the text).
- **ADR 0008's re-read is unchanged:** the owner's reply text joins LOGIQ's input as before; the mentions don't.

### 3. Stated, not yet approved, and the contract gate

- **The ledger:** `ledger.record(..., status="stated")` writes the decision with status `stated` (the column is free text, `NewDecision` gains `status`, default `confirmed`); the question is `stated`. `decided_by` is the requester; `authority_role` stays the department's.
- **In force for this CR, not for the org:** `SETTLED` gains `stated`, and the fingerprint and `simulate.behaviour` read decisions in `IN_FORCE = {confirmed, stated}`, so the CR explores, simulates and can have its behaviour approved by the owner. `routing.reuse` still reuses only `confirmed`: a stated decision is never reused by another CR.
- **When the department is asked to approve:** once the request is clear. `loop.settle` (every answer and every understand run ends there) calls `ratify.ask` when the CR is past clarification (not `received`, `understanding`, `needs_clarification`, `awaiting_answers`, `reopened` or `on_hold`): each `stated` question still routed only to the requester is routed to the holders of every role of its `authority_role`'s department (but the requester), any of whom approves, `asked_at` set (nobody holds one → `routed_to` empty, and the owner's Assign-the-role card lists it). Closed statuses (`rejected`, `withdrawn`, `superseded`, `learned`) never ask. **A stated answer is refused (409) once the CR is `approved_for_dev` or later, or closed:** the contract is signed. `# Note:` approvals skip the per-person cap; they are one press each.
- **The approval is an answer:** the holder sees the requester's answer and presses **Approve** (the same `AnswerIn`) or chooses another; `ledger.record` supersedes the stated decision. No new route.
- **The gate:** `loop.move` refuses `→ approved_for_dev` (02 §2: "the behaviour contract is signed") while any question is `stated`: `TransitionError` ("Finance (comp-owner) hasn't approved D3"), 409 at the API, logged `cr.status_changed` `denied`. It lives in `move` because every caller routes through it; PACTIQ's sign-off, when built, hits it without knowing about it. The Contract tab lists what is outstanding (`CrOut.unapproved`).
- **Amended 24 Nov: no contract is built while a stated rule waits.** "A contract cannot be created without everyone's approval first": `contract.check` refuses Approve (409, "Sales Ops hasn't approved D6 yet: the contract is built once every rule you stated is approved") while any question is `stated` (`contract.waiting_on`, from `ratify.unapproved`), so the departments approve the rules the requester stated before anyone is asked to sign. The stage reads "Waiting on Sales Ops and Finance to approve rules you stated" (row 14b, `stage_contract.stated_first`), the department's people get "Approve 1 stated rule", and the Approve card waits saying why (`cr.unapproved`). The close's gate in `move` stays, for a version built before the amendment.
- **"0 rules guessed" (FR-13 AC5) holds:** a rule the requester stated is never in a final contract without its authority's approval.

### 4. The departments picked at the start, on the CR

- **Migration `0009_cr_auto_route_roles`:** `cr.auto_route_roles text[] NOT NULL DEFAULT '{}'`. Empty means nothing is routed without the requester's say-so, the default. Every existing CR reads empty: open questions keep their routing (nothing is re-routed), and new questions on old CRs are requester-first. Fixed at creation (`# Note:` editing it on the CR page is the upgrade). The downgrade returns `proposed` and `stated` questions to `asked` and `stated` decisions to `superseded`, never `confirmed`. If a peer's migration takes `0009` first, whichever merges second renumbers.
- `CrIn.auto_route_roles: list[str] = []` → `intake.submit` → `crs.create_cr`; `CrOut.auto_route_roles`. Each value is checked against `STAKEHOLDER_ROLES` (422), duplicates dropped.
- **The composer:** "Send questions straight to: [departments]", with **All departments** or a few. **Every picker shows one row per department, not per role**: ticking a department sends all of its roles (`roles.ts` maps department → roles); All sends every stakeholder role, so no sentinel is stored. The API carries roles only.
- `# Note:` a department is all or nothing, so you can't send to comp-owner and leave out the CFO; a role-level pick is the upgrade.
- **The CR header**: when the list isn't empty, a meta line naming departments, grouped back by `roles.ts`: "Questions go straight to Finance and Sales Ops".

### 5. API changes (`make gen-api`)

| Change | Where |
|---|---|
| `CrIn.auto_route_roles` (422 for a role not in `STAKEHOLDER_ROLES`), `CrOut.auto_route_roles` | `create_cr`, every CR read |
| `POST /api/questions/{question_id}/department` (`ask_department`), body `DepartmentIn {roles}` (**exactly one department's roles** in `DEPARTMENTS`, unique, as in §2) → `QuestionOut`. 403 unless the CR's owner; 409 unless the question waits on them (`proposed`, or `routed`/`asked` to them only) or on a department that hasn't answered; 422 for a role not in `STAKEHOLDER_ROLES`, roles that aren't exactly one department's, or when they hold every role sent | `core/api/questions.py` |
| `answer_question`: the requester may answer any question of their CR (stated where they lack the role); 409 once its authority decided | unchanged shape |
| `QuestionStatus` + `proposed`, `stated`; `EventType` + `department_asked` | `schemas.py` |
| `QuestionOut.can_ask_department: bool` (the caller may Ask or tag now); `QuestionOut.mentionable: bool` (the caller is the owner and mentioning its department asks it: it waits on them, it is a department's question, they don't hold its role, and it isn't stated) | `schemas.py` |
| `post_cr_message` body `ReplyIn {text, mentions: [DepartmentIn {roles}] ≤ 3}`, each department validated as in `ask_department`, no role in two of them (a new model: `MessageIn` stays for "Not mine?"); 422 for a role not in `STAKEHOLDER_ROLES`, a fourth department or a shared role, 403 for mentions from anyone but the owner. A mention that asks moves a `needs_clarification` CR to `awaiting_answers` once, as Ask does. `Entry.mentions: [MentionOut {roles: [role], asked: [label]}]` (one per department, from the stored `data.mentions`) for Conversation |
| Timeline: `EventOut.roles: [role] \| null` and `EventOut.question_label: str \| null`, set on `department_asked` (and the label on reminders), so the web reads them rather than parsing `reason` | `tab_schemas.py`, `tabs.py` | `core/api/crs.py`, `schemas.py`, `tab_schemas.py` |
| For you: `MentionedCard {kind: "mentioned", by, roles, text, at}`; `AssignRoleCard.question_labels` may be empty (a mention nobody can take) | `for_you.py`, `views.py` |
| `DecisionOut.awaiting: str \| null`: the role whose approval a stated decision still needs | `schemas.py` (Simulate's decisions, cards) |
| `CrOut.unapproved: [{question_id, label, role, asked: [PersonRef], asked_at}]` | `schemas.py`; `views.cr_out` |
| For you: `Asked.waiting_for: "answer" \| "approval"`; `WaitingCard.open` includes stated questions sent for approval | `for_you.py` |

`schemas.py` goes to about 325 lines; no split is needed.

### 6. For you, in plain words

The web owns the words; the API sends people, roles, labels and times (ADR 0008's rule).

- **Name the person, then the department, the role last:** "Priya Shah · Finance (comp-owner)". A slug is never the subject of a sentence, and "D1 asks …" goes. Role ⇄ department is a web constant, `web/features/requests/roles.ts`, used by every picker and the header (comp-owner and finance-head → Finance, sales-ops-lead → Sales Ops, dev-lead → Engineering, hr-legal → HR and Legal, ops-lead → Operations, cio → IT, cfo → Finance; an unknown role shows its slug). `# Note:` it duplicates the profile's role list until roles come from the API.
- **The owner's waiting list is grouped by who it waits on,** oldest first: "Waiting on Priya Shah (Finance, comp-owner) since 17:02 · 2 questions", each question underneath by its text with its label trailing ("Which cash flows does this cover? · D1"). Approvals read "Priya Shah (Finance) to approve your answer to D3". Nobody holding a role reads "Nobody in Finance holds comp-owner yet", with Assign. Times: `17:02` today, `Yesterday 17:02`, `12 Nov 17:02`.
- **The question card's head:** "LOGIQ asks you" (theirs), "LOGIQ asks you, for Finance (comp-owner)" (a holder), the proposal strip "This needs Finance (comp-owner) to decide. Ask Priya? [Ask] [I'll answer]", and for an approval "Sofia answered this for Finance. Approve it, or choose another answer."
- **Stated decisions** show "Stated by Sofia · not yet approved by Finance (comp-owner)" wherever a decision shows (Simulate's list, Decided cards, the Contract tab).

### 7. Events, logs, files

- **One ledger event type,** `department_asked` (`event.type` is free text: no migration). **Three log events,** registered in 16 §3: `question.proposed`, `decision.stated` and `cr.department_mentioned`. An Ask logs `question.routed` and `question.asked`; an approval logs `decision.confirmed` and `decision.superseded`; the gate logs `cr.status_changed` `denied`.
- **New modules:** `core/cr/ratify.py` (`ask`, `unapproved`) and `core/cr/departments.py` (`ask`, the one path for Ask, a tag and a mention; `mention`). Everything else changes in place.
- **People tab (RACI):** a `proposed` question doesn't make its role Consulted ("Suggested for D2; not asked"); a `stated` one does ("Approves D3, stated by the requester"), and so does a mentioned role.

### 8. The eval

`evals/logiq` doesn't assert on routing: its metrics score the Clarifier's output (gaps by engine-rule field, false alarms, refusals, figures, repeats). This ADR changes no prompt, schema or model, so **LOGIQ stays `0.3.0` and no paid run is needed.** `gap_recall` now also measures routing's input: a gap LOGIQ misses is a rule question that never reaches its department. Routing is tested as code (`core/risk/tests`, `core/cr/tests`).

| Option | Verdict |
|---|---|
| **Classify by "sets an engine rule", in code** | **Chosen.** No prompt change, no eval run; a rule can never skip its authority, which is what "0 rules guessed" needs. Its limit: a policy question the engine can't price (a non-commission request such as CR-1044) is the requester's until they tag a department. |
| A Clarifier label `decides: requester \| authority` | General, but a prompt and schema change: LOGIQ `0.4.0`, a labelled metric and a paid run. The upgrade if proposals are wanted on non-commission requests. |
| The detector (`missing_slot` → requester) | `several_readings` covers both intent and policy; it would misroute both ways. |
| Propose for every question with an authority role | Re-creates CR-1044: "Is this a request or a question?" would offer comp-owner, and an "I'll answer" would then need comp-owner's approval. |
| Ask the department to approve at once, or at `awaiting_approvals` | At once involves departments while the request is unclear (decision 1); at `awaiting_approvals` nothing moves there yet, so nobody would ever be asked. |

## Consequences

- The CR-1044 pattern is gone: nothing reaches a department before the requester says so, or before the request is clear (approvals).
- The requester carries more questions, under the same cap of 5; the cap holds the rest in `routed`.
- Existing CRs are untouched; a re-read or exploration on one asks requester-first.
- Picking every department restores today's routing for rule questions only; intent stays with the requester.
- A gate exists before anything finalises a contract; PACTIQ's sign-off inherits it.
- Non-commission requests get no proposals until the label option is built (open question 1).
