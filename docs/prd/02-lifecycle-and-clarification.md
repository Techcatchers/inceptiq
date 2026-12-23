# 02 · Lifecycle and clarification

## 1. Principles

- **Events are append-only, and status is derived.** Event rows are never updated or deleted; the database role enforces this.
- **Every event records:**
  - `at`: UTC, ISO 8601;
  - `actor`: `user:<id>` or `agent:<NAME>@<version>`;
  - `reason`: free text;
  - `evidence`: IDs of questions, facts, snapshots or runs.
- **Only the transitions in §2 are accepted.** Anything else is rejected with an error and logged.
- **Waiting is a status plus a scheduled job on the queue,** never an open agent session (06 §2).
- **A material change resets approvals.** A change to any decision, example or scope changes the CR's fingerprint, which resets every approval.

## 2. Requirement statuses

| Status | Entered when | Allowed next |
|---|---|---|
| `received` | A Jira issue or a Home-composer request is ingested | `understanding` |
| `understanding` | LOGIQ is filling the requirement card | `needs_clarification`, `ready_to_explore` |
| `needs_clarification` | Blocking unknowns were found. The CR stores "understood" and "can't tell". | `awaiting_answers` |
| `awaiting_answers` | Questions were sent | `ready_to_explore`, `needs_clarification` (a new answer opens a new gap) |
| `ready_to_explore` | Every blocking slot is filled | `exploring` |
| `exploring` | Each system shows queued, running, done, failed or blocked on access. LOGIQ then reads the code the change lands in; a blocking question it raises goes to `needs_clarification`, and the answer returns the CR through `ready_to_explore` (ADR 0007). | `impact_mapped`, `needs_clarification` |
| `impact_mapped` | The impact set is computed | `risk_assessed` |
| `risk_assessed` | Level and approvers set. It stays provisional until sign-off and is re-scored whenever the fingerprint changes (03 §2.3). | `in_business_review` |
| `in_business_review` | PROTOLAB examples and decisions are open. The CR rests here after exploration; the owner's behaviour approval is an event and doesn't move the status (ADR 0007). | `awaiting_approvals`, `needs_clarification` |
| `awaiting_approvals` | Each approver has their own status | `approved_for_dev`, `in_business_review` (approval reset) |
| `approved_for_dev` | The behavior contract is signed, and it and its checks are attached to the sandbox Jira | `in_development` |
| `in_development` | The PR is open | `verifying` |
| `verifying` | Test-pack results are coming in | `verified`, `in_development` |
| `verified` | All pack checks pass | `released` |
| `released` | The effective date is stamped | `learned` |
| `learned` | The learnings PR is merged | (end) |

**Side statuses**, reachable from any non-terminal status, each needing a reason:
- `on_hold`
- `rejected`
- `withdrawn`
- `superseded` (records `superseded_by`)
- `reopened` (goes back to `understanding`)

**As built (ADR 0007):** exploration covers code connections only. A failed or access-blocked repo, or a project with no code connection, doesn't stop the CR. A blocking answer disputed in `exploring` or `in_business_review` goes through `needs_clarification` to `awaiting_answers`.

**A reply reopens (ADR 0008):** when the requirement owner replies in Conversation while the CR is in `needs_clarification` or `awaiting_answers`, it goes to `reopened` and back to `understanding`, and LOGIQ reads the request again with the replies. Replies sent close together make one run. Anyone else's reply, or a reply in any other status, is stored and nothing re-runs.

**Cancel and edit (ADR 0008 §6):** the requirement owner or an org admin can stop LOGIQ while it understands or explores. The CR goes `on_hold` with the reason "Cancelled by <name>", and nothing restarts by itself. Only after a cancel or a failed run can the request be edited: the ledger keeps the old and new text in an `edited` event, the title is re-derived, and the CR goes `reopened` and back to `understanding`. "Run again as written" restarts a cancelled CR without an edit. Editing locks for good at the first approval request (the owner's behaviour approval on Simulate, or the CR reaching `awaiting_approvals`, whichever comes first); after that only "Run again as written" is left. Questions already asked or answered stay, and none is asked twice.

**Change this (ADR 0015):** once a CR is approved for development (an approved-alone close included), it changes only through a follow-up CR, linked to the contract version it changes and prefilled from it. There's one open follow-up per CR, an archived one included. When the follow-up closes, the parent's systems it covers are replaced; a wholly replaced parent moves to `superseded`, with `superseded_by`.

**Time limits.** These are defaults, each configurable per project. A reminder goes out at the limit, and the CR is escalated to the accountable owner's delegate at twice the limit.

| Status | Limit |
|---|---|
| `awaiting_answers` | 2 business days |
| `awaiting_approvals` | 3 days at High, 5 days at Very High |
| `in_business_review` | 3 days |

## 3. Question statuses

```
drafted → deduplicated{reused | reconfirm | new} → routed → asked → answered → confirmed
                                                            └→ disputed → confirmed (by the accountable owner)
confirmed → superseded | expired
```

**ADR 0010** adds `routed → proposed` (waiting on the requester, a department suggested), `proposed → asked` (they ask it) or `proposed → stated` (they answer), `asked → stated` (they answer a department's question), and `stated → confirmed` (the department approves it, or chooses another answer).

## 4. The requirement card

Each **change type** has its own template; the types are listed in 03 §2.1. The comp-policy template has these slots:

| Slot | Blocking? | Example (CR-1042) |
|---|---|---|
| `change.from` / `change.to` | yes | "6% of booked amount → 8% on closed deals, net of customer credits" |
| `applies_to` (teams, segments, deal types) | yes | "closed deals": which date decides, booking or close? Are amended deals included? |
| `requested_by`, `why` (business goal) | no | Sales leadership: pay on realised revenue |
| `effective_from`, `in_flight` | yes | "from next quarter": what about deals booked before the quarter and closed after it? |
| `constraints` (caps, accelerators, compliance) | yes | Quota threshold: accelerator or cap? Is a written plan notice needed? |
| `examples` (at least 2, input → expected output) | yes | PROTOLAB proposes them; the business picks or corrects. **ADR 0012:** PROTOLAB's scenarios fill it, over records it generates or reads from a connected database or planning model; they're stored on the simulation, never as `example` rows. **A person may keep a record they tried** (the owner or an admin, at most 10 per CR): it's stored as an `example` row for that CR and moves its fingerprint (ADR 0012 §4) |
| `exceptions` | no | |
| `success_measure` | no | |
| `out_of_scope` | no | |

**Every slot value carries:**
- a source citation (Jira field, document and paragraph, cell range);
- a label: *observed*, *stated*, *inferred* or *confirmed*;
- a confidence score.

## 5. Ambiguity detection and asking

**Detectors, cheapest first:**
1. A blocking slot is missing.
2. A term isn't in the glossary (05 §4).
3. A vague quantity: "small", "fair", "ASAP", "significant", "some customers".
4. **Several readings.** LOGIQ lists the possible readings, and the engine (code) works out each reading's outcomes on the candidate examples. If the outcomes differ, that's an ambiguity with a dollar value.
5. A conflict with a confirmed decision, or with what a connected system actually does.

**Look before asking.** Resolve whatever the glossary, the decisions ledger and the graph already answer, and cite the source. Ask only the rest.

**Asking rules:**
- **Format:** multiple choice plus "other". Each question carries a `why` with the money and the number of people affected.
- **Volume:** at most 5 questions per person per round, ordered by money at stake first and by whether they block exploration second.
- **Routing:** each question goes to its key's authority role (03 §1). The routing reason is stored. **Requester-first (ADR 0010):** by default a question goes to the requester; one that sets an engine rule under another department's authority is *proposed* ("This needs Finance (comp-owner) to decide. Ask them?"), and the department is asked only on their **Ask** or their tag. The departments the requester picks in the composer (`cr.auto_route_roles`, empty by default; "All departments" or a few) get their rule questions directly; an intent or scope question always goes to the requester first. The requester may answer any question of their CR; on a role they don't hold, the answer is *stated* and goes to that department for approval once the request is clear. **The requester can also @mention a department in a Conversation reply** (picked from a list of departments, at most 3, never parsed from the text; a department stands for all of its roles): each question waiting on them with that department's role is asked of it; with none, the department is brought in (a For you card, Consulted) and nothing is decided. The mentions aren't part of LOGIQ's re-read.
- **Answering:** people answer in-app, in the CR's conversation thread (11 §3). Email and chat links are *should*. **Only the question's card settles a question (ADR 0008):** a prose reply never does. The owner's reply adds to the request LOGIQ reads; a question already asked or answered is never asked again, and a re-read never closes or rewords one.
- **Conflicts:** two answers that conflict make the question *disputed*. The accountable owner resolves it.

**Refusing to guess.** If the change type is unknown, or the card's confidence is below threshold, stop in `needs_clarification`. Don't explore.

**Exploration can raise new questions.** If exploration finds a new unknown, the CR goes back to `needs_clarification` with the new question, and the timeline shows the loop.

**Simulation can too: the guess check (ADR 0012 §5).** After PROTOLAB simulates, code sweeps each to-be parameter nobody decided (source `assumed`) over its alternatives; one that changes an outcome beyond the spread of the k runs (ADR 0012 §12.9: beyond each run's own baseline, in every passing run) becomes a blocking `rules.<param>` question, asked by LOGIQ with each option's consequence, and the CR goes back through `needs_clarification`. **From ADR 0012 §12.8:** a close call between the two runs is asked in the same round, as `reading.<system>`. **At most one guess round per CR:** after it, a parameter still assumed is a finding, shown on the contract as "assumed, not decided" and counted by E12.

## 6. Don't ask twice

**Canonical key:** `<domain>.<topic>.<attribute>`, for example `comp.commission.credit_basis`.
- LOGIQ proposes the key, matching against existing keys by embedding similarity plus exact match on domain.
- A person confirms each new key once.
- Keys live in the ledger.
- **For now (ADR 0004):** keys match exactly, a new key is accepted as proposed, and *reconfirm* can't fire until sources carry versions.

**Scope:** `{segments, categories, channels, systems, projects}`. Empty means "all".

**Before asking, look up decisions with the same key whose scope overlaps:**

| Found | Outcome |
|---|---|
| Valid, and every `given_against` source version is unchanged | **Reuse**: show who decided and when. Not asked. |
| Valid, but a `given_against` version has changed | **Reconfirm**: "Still true?", with the old answer prefilled |
| Expired (`valid_until` has passed), superseded or retired | Ask again, showing the history. A **retired** decision (ADR 0017: an admin retired it with a reason) is never reused, but stays in force on the CRs that already hold it |
| Scope doesn't overlap | **New** |

**Scope of reuse.** Decisions are scoped to the **org**, so a comp policy decided in one project is reused in another. Graph facts are scoped to the **project** (05 §2). So are closed contracts: a new CR inherits the signed scenarios of those it overlaps (ADR 0015).

## 7. Records

```json
{"req":"CR-1042","event":"status_changed","from":"awaiting_answers","to":"ready_to_explore",
 "at":"2026-11-24T09:41:07Z","actor":"agent:LOGIQ@0.4.1",
 "reason":"all blocking questions answered","evidence":["Q-1042-02","Q-1042-04"]}
```

```json
{"id":"Q-1042-03","key":"comp.commission.credit_basis",
 "scope":{"teams":"all","deal_types":["new","expansion"]},
 "status":"reused","decision":"D-0142","answer":"customer credits reduce the commission basis",
 "answered_by":"role:comp-owner","answered_at":"2026-03-12T10:04:00Z",
 "given_against":{"git:comp-sync":"a91c3e2","anaplan:comp-plan.line-items":"sha256:7f1…"},
 "reconfirm_if":"any given_against version changes"}
```
