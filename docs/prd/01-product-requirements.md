# 01 · Product requirements

## 1. Problem

A business change request (a CR, raised as a Jira ticket) usually goes wrong in three ways:
- **It's vague.** Developers build what the ticket says, and the business finds out in UAT that it meant something else.
- **The logic is spread out.** It lives across CRM, ERP, planning models, code and spreadsheets, and each one holds its own reading of the same policy.
- **Nobody sees the risk early.** Nobody knows up front who should be involved, how big the change really is, or whether it needs executive approval.

**An example:** one requirement, many realities. A rep expected **$24,000** and was paid **$18,000**, a gap of **−$6,000**. One policy change touches thousands of payouts, and four teams each see a partial picture:

| Team | Asks | Sees |
|---|---|---|
| Sales rep | "Why am I $6,000 short?" | Their own payout |
| Sales Ops | "Was the deal amended after close?" | The CRM record |
| Finance | "Was a customer credit applied?" | The ledger |
| Comp team | "Which policy applied? Was quota crossed?" | The plan rules |

**The missing layer** is a shared, executable behavior contract, made visible before changes go live. INCEPTIQ is that layer: business logic conformance and simulation. It starts with **sales compensation**, but commission is only the example: PROTOLAB simulates any requirement from the logic the business already runs, its code and planning formulas (ADR 0012).

## 2. What the MVP must prove

Checks across CRM, ERP and planning are hard to get right, and several of those systems expose little through their APIs. The MVP must show four things:
1. **A real change request runs end to end** against systems businesses really run, including a requirement typed live. Anaplan is reached through its UI only, and the ERP's data comes from a read-only business database (ADR 0013; the Oracle Fusion emulator is parked).
2. **Ambiguity is resolved with the business** before any developer sees the change, and nothing is asked twice.
3. **Impact and risk are computed and explained,** not guessed.
4. **Measured evals beat simple baselines,** including at the scale of a 1M-line codebase.

## 3. Users

| Persona | Role in the lifecycle |
|---|---|
| **Requirement owner** (business product) | Raises the CR. Accountable for it. |
| **Comp owner** (comp team) | The authority role for comp-plan rules. Approves the business review and signs the contract. |
| **Sales Ops lead** | Consulted on CRM rules: amendments, close dates, deal ownership. |
| **Sales rep** | Raises disputes, for example DISP-311. Informed of approved behaviour that affects their pay. |
| **HR / Legal** | Consulted when employee pay changes. |
| **Finance head** | Consulted on credits and commission expense. Approves at High and above when finances are affected. |
| **Sales lead** (segment owner) | Consulted when their customer segments are affected. |
| **Ops lead** | Involved only when fulfilment entities are touched. |
| **CIO, and CFO where finances are affected** | Approve Very High risk. |
| **Developer and dev lead** | Receive the behavior contract and its checks. The dev lead approves feasibility. |
| **Tester / UAT** | Runs the contract's scenarios and conformance checks. |
| **Customer admin** | Connects the systems (OAuth, database users) and registers clients where needed. |

## 4. Scope

| | MVP |
|---|---|
| **Built and live** | <ul><li>Home composer: "What should we change in &lt;project&gt;?", where the project is chosen</li><li>Projects with integration namespaces, and the integrations store (plugins)</li><li>Sign-in: env-based and custom vendor auth</li><li>Lifecycle ledger with timestamps</li><li>Requirement card, ambiguity detection and clarifying questions, plus "don't ask twice"</li><li>OAuth connectors: GitHub, Jira, HubSpot, Microsoft 365</li><li>Database by a read-only role's credentials or GCP runtime identity: Postgres, MySQL, SQLite or BigQuery, the schema indexed, rows read fresh for simulation (ADR 0013)</li><li>Anaplan per-model export and probe through UI automation</li><li>Impact map</li><li>PROTOLAB business review with fingerprinted approvals: any requirement simulated from real logic, in a no-egress sandbox, with variance shown (ADR 0012)</li><li>Risk card and approval routing</li><li>In-app alerts, including the CIO alert</li><li><strong>The behavior contract</strong> (PACTIQ): approved behaviour, decisions, scenarios, conformance matrix, configuration drafts and sign-offs, plus its Contract screen</li></ul> |
| **Shown with measurements** | <ul><li><strong>The four targets</strong> (08 §2)</li><li>Eval scoreboard E1–E13 against baselines</li><li>CodeGraph indexing numbers on a 1M-line repo</li></ul> |
| **Later** (after the MVP; ADR 0012) | <ul><li>The as-is replay gate (FR-8), with the database integration</li><li>Monitors</li><li>Contract checks attached to the sandbox Jira and PR</li><li>Learnings merged into the knowledge base as OKF documents, and a second CR reusing them</li><li>Running the business's own system (logic comes from code and formulas)</li></ul> |
| **Roadmap** (not built) | <ul><li>UI automation writing and running UI tests from the contract's scenarios</li><li>Integration Connectors for long-tail systems</li><li>Risk calibration from post-release outcomes</li><li>Spanner Graph at very large scale</li><li>Real Oracle Fusion and Anaplan API tenants</li></ul> |
| **Non-goals** | <ul><li>Executing changes in customer systems</li><li>Writing to any system other than Jira comments and attachments, and GitHub PRs (both opt-in)</li><li>Learning across customers</li><li>Production data</li></ul> |

## 5. Functional requirements

Every requirement is a *must* unless it's marked *should*.

### FR-1 · Connect systems
Details in 04.
- **AC1.** A customer admin can connect GitHub (as a GitHub App), Jira (Atlassian 3LO), HubSpot (OAuth) and Microsoft 365 (Entra, delegated permissions) from a Connections page.
- **AC2.** Postgres, MySQL and SQLite connect with read-only credentials, checked at connect; BigQuery connects with the deployment's GCP identity, scoped to one dataset and documented read-only IAM roles (ADR 0013). Anaplan connects through its OAuth API as a workspace administrator (ADR 0006), and later through UI automation.
- **AC3.** The Connections page shows, for each system, its scopes, its last sync, its token expiry and its health.
- **AC4.** Tokens are stored encrypted with Cloud KMS. No token or credential appears in logs or prompts.
- **AC5.** Every outbound call is audited: system, endpoint, the CR it served, and the time.

### FR-2 · Ingest a change request
- **AC1.** A new or updated Jira issue matching the configured JQL creates or updates a CR within 60 seconds, through a webhook, or through polling if webhooks aren't available. Only issues updated after the JQL is saved count (ADR 0011; the MVP polls every 30 s).
- **AC2.** Links in the ticket to Microsoft 365 files and threads are followed and stored as sources.

### FR-3 · Requirement card and ambiguity detection
Details in 02 §4.
- **AC1.** LOGIQ fills the card for the change type. Each slot is filled with a cited source, or marked missing or vague.
- **AC2.** Vague terms, missing slots, conflicts with existing decisions, and phrases with more than one reading are each listed with their evidence.
- **AC3.** A phrase with more than one reading shows the dollar outcome of each reading, computed by the engine, not the model.
- **AC4.** If the change type is unknown or confidence is low, the CR goes to *Needs clarification*, showing "what I understood" and "what I can't tell". No exploration starts.

### FR-4 · Clarifying questions
Details in 02 §5.
- **AC1.** Questions are multiple choice plus "other". Each one says why it matters, in money and in people affected.
- **AC2.** A person gets at most 5 questions per round, ordered by money at stake and by whether they block exploration.
- **AC3.** Each question is routed to its authority role, and the routing reason is shown. **Requester-first (ADR 0010):** by default questions go to the requester, and a department is asked only when they confirm LOGIQ's proposal, tag it, or picked it in the composer (rule questions only); an answer they give on a department's question is "stated, not yet approved" until that department approves it, and the contract can't be finalised before then.
- **AC4.** People answer in-app. Each answer is stamped with who answered, when and through which channel.
- **AC5.** Conflicting answers from two people put the question in *Disputed*, and the accountable owner resolves it.

### FR-5 · Don't ask twice
Details in 02 §6.
- **AC1.** Before a question is asked, the ledger is checked for a decision with the same key and an overlapping scope.
- **AC2.** The outcome follows the rules:

  | Ledger finds | Outcome |
  |---|---|
  | A valid decision whose sources haven't changed | *Reused*: shows who answered and when, and isn't asked |
  | A decision whose sources have changed since | *Reconfirm* |
  | A different scope | *New* |

- **AC3.** E3 shows 0 valid answers re-asked, and every stale answer caught.
- **AC4 (ADR 0015).** A new CR finds the contracts approved for development that it overlaps, by exact refs on the systems they cover (never RAG), from a snapshot taken at exploration and at each full simulation.

### FR-6 · Lifecycle with timestamped statuses
Details in 02 §2–3.
- **AC1.** Every status change is an append-only event recording the UTC time, the actor (a person, or an agent with its version), the reason and the evidence.
- **AC2.** A CR's status is derived from its events. Only the allowed transitions are accepted.
- **AC3.** Every waiting status has a time limit. A reminder goes out at the limit, and the CR is escalated at twice the limit.
- **AC4.** The CR page shows the full timeline.
- **AC5.** E9 is 100%: every transition has a time, an actor and a reason, and no CR is left stranded.
- **AC6 (ADR 0015).** A CR approved for development changes only through **Change this**: a follow-up CR linked to the contract version it changes and prefilled from it. A signed contract is never reopened.

### FR-7 · Exploration and impact map
Details in 04 and 05.
- **AC1.** LOGIQ reads only what the CR reaches:
  - code through CodeGraph;
  - the database schema and SQL lineage;
  - HubSpot properties, lists and workflows;
  - the Anaplan models in scope: their modules, line items with formulas, lists and action names through the API (ADR 0006), and later two UI exports per model through UI automation;
  - ERP customer credits (credit notes in the connected database, ADR 0013);
  - the linked Microsoft 365 files.
- **AC2.** The impact map lists the affected entities, each with its owner, domain and evidence link.
- **AC3.** If exploration finds something new that's unclear, the CR goes back to *Needs clarification*.
- **AC4.** Any system that couldn't be read is listed, and the risk level is marked *provisional*.
- **AC5.** E4 and E5 meet their targets (08).

### FR-8 · As-is model and replay gate
**Later** (ADR 0012): with the database integration, after the MVP.
- **AC1.** The as-is model reproduces every historical payout line in the UAT database to the cent, or explains each one it can't (for example, a manual override), before any finding is shown.
- **AC2.** The gate's result (reproduced, explained, unexplained) is shown on the findings screen and stored as evidence.

### FR-9 · PROTOLAB simulation and business review
See 11 §3.
- **AC1.** PROTOLAB simulates any requirement from the logic it reads (the indexed code's likely functions and the planning line items with their formulas): it frames the record schema, outputs, cited parameters and normal, boundary and exception scenarios, then derives each system's as-is and to-be logic as code, k = 3 times independently, and the sandbox runs every derivation on the same records (ADR 0012 §3). (**proposed 17 Nov, ADR 0012 §12, pending; both programs run on the union of cases; an evaluator scores each run per section, and code picks per system.) Records are generated, or read from a connected database; nothing is seeded.
- **AC2.** **Variance is shown, not hidden:** each scenario × system cell reads agreed, majority or "models disagree", and the owner approves the expected behaviour of one pinned canonical run. (**proposed 17 Nov, ADR 0012 §12, pending; a close call is asked as a question with both readings and their figures; the evaluator's scores and reasons are shown under each pick.) Every number comes from a sandbox run of cited code; for CR-1042 it must equal the engine's (E11).
- **AC3.** PROTOLAB captures each decision with its evidence, and generates **configuration logic drafts** for each target system, which PACTIQ includes in the contract.
- **AC4.** Approvals are pinned to the CR's fingerprint. Any change to a decision or an example resets both the business and dev-lead approvals.
- **AC5 (ADR 0015).** The overlapping contracts' signed scenarios run as regression cases ("From CR-1042's contract"), each marked by code as the same or changed. A contract approved after the CR's snapshot blocks Approve and the close until Run again.

### FR-10 · Risk level
Details in 03 §2.
- **AC1.** PACTIQ computes the risk level from the text alone, again after exploration, and again whenever the CR's fingerprint changes. Each result is stored with its timestamp. It stays *provisional* until sign-off; the level pinned to the signed fingerprint is *final* (03 §2.3).
- **AC2.** The level, its top 3 drivers with evidence, the floors applied and the estimated duration are shown on a risk card.
- **AC3.** The scoring is code. The same evidence always gives the same level.
- **AC4.** E6 has 0 critical misses: no true High or Very High is rated Medium or lower.

### FR-11 · Who gets involved
Details in 03 §1.
- **AC1.** A RACI is produced from domain tags, ownership edges and the risk policy, with a reason for every entry, including "not involved" ones.
- **AC2.** If a targeted segment uses a sensitive attribute, Legal is consulted and the risk floor is applied.

### FR-12 · Alerts and escalation
- **AC1.** Approvers get in-app alerts that follow the policy table (03 §3). Very High alerts the CIO with the one-screen summary.
- **AC2.** Alerts fire only on a change of state, and duplicates are merged.
- *Should:* email and chat channels.

### FR-13 · The behavior contract and handoff
Details in 07 §5 and 11 §5.
- **AC1.** On approval, PACTIQ builds the contract:
  - the approved behaviour statement;
  - decisions with who, when and evidence;
  - normal, boundary and exception scenarios with expected outcomes;
  - PROTOLAB's configuration logic drafts;
  - per-system conformance checks;
  - sign-offs pinned to the fingerprint (monitors are later; ADR 0012);
  - the earlier contracts it inherits from, with each inherited scenario marked the same or changed (ADR 0015).
- **AC2.** The **Contract screen** shows all of it, including the conformance matrix (scenario × system), with an evidence link for every cell.
- **AC3.** *Later (ADR 0012):* the contract and its checks are attached to the sandbox Jira ticket, and a PR with the generated unit tests is opened in the team's own repo. Systems of record are never written to.
- **AC4.** Conformance compares each system's canonical as-is output with the signed to-be output, per scenario, before signing; it is frozen at sign-off and re-run on Run checks, which re-derives a system whose indexed commit moved (ADR 0012 §6). Only the newest closed contract on a system is checked: a system a follow-up replaced reads "Replaced by" (ADR 0015). *Later:* results come back into *Verifying*, and monitors run on schedule after go-live.
- **AC5.** Every rule in the contract cites a source or an approved decision: **0 rules guessed** (E12).

### FR-14 · Learnings
Details in 05 §4. **Later** (ADR 0012).
- **AC1.** After *Verified*, PACTIQ writes `business/learnings-<CR>.md` in OKF and opens a PR to the owner of the relevant domain section.
- **AC2.** Merging the PR moves the CR to *Learned*. Only confirmed statements reach the curated pages.

### FR-15 · Freshness and invalidation
Details in 05 §6.
- **AC1.** A GitHub push triggers a CodeGraph sync of the changed files. The other systems refresh on the schedule in 05 §6.
- **AC2.** When a source version changes, the facts and decisions that depend on it are marked *needs re-verify* within one refresh cycle.

### FR-16 · Audit and evidence
- **AC1.** Every number on screen links to its evidence: the system call, the snapshot hash or the engine computation.
- **AC2.** Raw snapshots are kept in versioned Cloud Storage.

### FR-17 · Eval scoreboard
Details in 08.
- **AC1.** Eval runs can write their results to BigQuery. The scoreboard shows each eval against its baseline and target, along with the model, prompt and dataset versions.

### FR-18 · Home composer
Details in 11 §2.
- **AC1.** Home shows a centred, chat-style box under "What should we change in <project>?", where the project's name chooses the project (there's no switcher in the top bar; 11 §1–2). The box accepts free text, a Jira link or key, or a file. Submitting creates a CR in the current project and opens its thread.
- **AC2.** The project's enabled integrations show as status chips under the box.
- **AC3.** The CR thread shows question cards inline, plus status chips with timestamps (11 §3).

### FR-19 · Projects and namespaces
Details in 04 §2.3.
- **AC1.** An org has projects. Each project enables its own set of integrations, each with its own scope (repos, Jira projects, models).
- **AC2.** Connections belong to the org and can be shared across projects. Graph data and CRs carry `project_id`. Decisions are org-scoped; the glossary is per project (`project.settings`, 23 Nov), so one project's vocabulary never biases another's.
- **AC3.** The UI groups integrations by project namespace and has a project switcher.

### FR-20 · Integration plugins and the store
Details in 04 §2.
- **AC1.** Plugins are separate packages that depend only on `inceptiq-sdk`, and they're discovered through entry points. Core never imports a plugin; the import contracts prove it.
- **AC2.** Each plugin has a manifest declaring its capabilities, auth, scopes, config schema, freshness and data classes. It passes the SDK testkit's contract tests.
- **AC3.** The store lists the catalog, with publisher, capabilities and auth type, and supports "Add to project". For the MVP it holds 7 first-party plugins plus 2 roadmap tiles.
- **AC4.** Enabling a plugin exposes its verbs to agents as namespaced tools, with no agent code changes.

### FR-21 · App sign-in
Details in 06 §5.
- **AC1.** Built-in mode: users, roles and stakeholder roles come from `UI_AUTH_USERS_JSON`, with an HMAC-signed sliding session. Auth is required whenever `ENVIRONMENT` isn't development.
- **AC2.** Custom vendor mode: `CUSTOM_AUTH` validates the vendor session server-side, maps groups to roles and stakeholder roles, and redirects to `loginUrl` when the user isn't signed in.
- **AC3.** One frontend contract (`/api/auth/status`), `<Can>` gating, and a single `logout()` entry point. The auth tests pass in both modes.

### FR-22 · Knowledge base (admins)
Details in ADR 0017 and 11 §7.
- **AC1.** Org admins open Knowledge base from the avatar menu. For everyone else the entry is hidden and every `kb` route answers 403.
- **AC2.** Each source shows its last read, version, failures with their reasons, counts by kind and the index checks. Every kind is searchable on the server and paged, and an entry shows where it came from, its links and its one-hop neighbours.
- **AC3.** The only changes are maintenance: Sync now, Re-index, Purge stale entries (their nodes, edges and chunks), and retiring or superseding a decision with a reason, recorded as an event. A retired decision is never reused, and the CRs holding it keep it.

## 6. Non-functional requirements

| Area | Requirement |
|---|---|
| Security | <ul><li>Read-only by default, with minimum scopes.</li><li>Credentials in Secret Manager or KMS.</li><li>No client tenants, accounts or deployments, ever.</li><li>Our own access check runs before anything is displayed, because HubSpot tokens and Jira webhooks can see more than the person asking.</li></ul> |
| Privacy | <ul><li>Synthetic data only for the MVP.</li><li>Personal data is redacted before any model sees it.</li><li>One knowledge base per customer.</li></ul> |
| Determinism | The payout engine, the risk scoring and the routing are plain code. LLMs read, draft and ask, and never compute a number. |
| Cost | <ul><li>Under $5 of Claude per CR run (E10).</li><li>A token-budget cap on every agent run.</li></ul> |
| Performance | Measure first in week 1, then set final targets. Starting targets: <ul><li>an impact query on the 1M-line graph in under 10 s;</li><li>a CR intake reaching the requirement card in under 2 min;</li></ul> |
| Reliability | <ul><li>Every tool with side effects is idempotent, because ADK resume can run a tool more than once.</li></ul> |
| Observability | <ul><li>ADK traces go to Cloud Trace.</li><li>Every agent run is linked to its CR and its events.</li></ul> |
| Hygiene | <ul><li>System-specific UI steps live in test definitions, never in platform code.</li><li>ADK and LiteLLM versions are pinned.</li></ul> |
| Maintainability | <ul><li>**Zero direct dependencies in domain code:** every library sits behind one facade (06 §1.1), enforced by import-linter and ESLint.</li><li>**Every model goes through LiteLLM by alias,** in `config/models.yaml`.</li><li>**Files are capped at 400 lines** (components and Python modules).</li></ul> |
| Codebase hygiene | <ul><li>Linters, type checks, tests and hooks run on every change (15).</li><li>Pre-commit and pre-push hooks are on, and CI runs the same checks.</li><li>VS Code's settings match the CLI exactly, so the editor shows no false red files.</li></ul> |
| Design | <ul><li>Big UI changes need an approved design artifact first.</li><li>The design system is maintained throughout.</li><li>Every asset is copyright-free and listed in `web/ATTRIBUTIONS.md`.</li></ul> |
| Logging | One structured JSON schema with correlation IDs and registered events (16) |

## 7. Success metrics

**The targets** (details in 08 §2):

| Target | Value |
|---|---|
| Ambiguities found | ≥ 90% |
| Outcomes match expert-approved | ≥ 90% |
| Rules guessed | 0 |
| Repeat runs consistent | ≥ 95% |

**Demo-level outcomes:**
- **One CR, end to end:** it runs from Jira to *Learned* live, across at least 4 connected systems.
- **Measured learning:** the second CR needs fewer questions (target: 1 instead of 4), and its exploration costs at most 30% of the first.
- **Faster to a signed contract:** going from intake to a signed contract with conformance checks running takes under 30 minutes of people's time.
- **The target outcomes:** fewer disputes, more consistency, shorter lead time.

## 8. Assumptions and dependencies

- **Accounts:** a HubSpot developer test account, a Jira Free site (or an org sandbox project), a Microsoft 365 account with Graph consent (or a personal Microsoft account), a GitHub org, and an Anaplan workspace the org owns where we can build a sandbox.
