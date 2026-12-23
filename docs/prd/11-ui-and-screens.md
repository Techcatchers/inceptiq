# 11 · UI and screens

**Direction:** light, minimal and calm, in the spirit of nextjs.org.
- **Light theme only** for the MVP.
- A white canvas, one accent colour and generous whitespace.
- **A centred, chat-style box as the front door.**

> **Design gate.** Every screen below, and any big UI change, is first produced as a **design artifact** (a clickable HTML mock using the design-system tokens) and **approved by the project lead before it's coded.** The design system is maintained in `web/design-system/` and documented in 12 §2.

## 1. Global layout

- **Top bar:**
  - the org logo and name, which are data, not code, linking Home;
  - **no project switcher** (design `): the project is chosen on Home (§2). Project-scoped pages (Requests, Integrations, the connect and connection pages) name it in one line under their title, with **Change on Home**; with nothing chosen they say "Choose a project first". A CR names its own project and never changes the choice;
  - nav: Home · Requests · Approvals (with an unread badge) · Integrations;
  - the avatar menu: profile, **Business profile** (admins only: the org, its people and its projects), **Knowledge base** (admins only, §7), sign out.
- **Content:** a single centred column, max width about 48rem, for Home and threads. Wider layouts are for tables.
- **No sidebars on Home.** Everything else uses one optional right panel.

## 2. Home: "What should we change in <project>?"

```
                           [ org logo ]  Kestrel Components

                 What should we change in Comp plan FY27?
                                          ┈┈┈┈┈┈┈┈┈┈┈┈┈┈ (the picker)

        ┌──────────────────────────────────────────────────────────┐
        │ Describe a change, paste a Jira link, or drop a document │
        │                                                     ⏎    │
        └──────────────────────────────────────────────────────────┘
          GitHub · Jira · HubSpot · M365 · Anaplan (UI) · Database

          Recent:  CR-1042 Awaiting answers   CR-1043 Exploring   CR-1050 Awaiting approvals
```

- **The project (design `):** the headline's project name is the project picker, an anchored popover listing every project in the org A to Z, with New project for admins. A first visit with several projects asks "Which project are you working in?" before anything else; exactly one is chosen without asking; with none, an admin is asked to create the first. Each browser tab keeps the project it loaded with; new tabs and sign-ins start from the person's last choice. The tab title leads with the project.
- **What you can submit:** free text, a Jira URL or key, or a file (Word, Excel, PDF). Submitting creates a CR in the current project and opens its thread (§3).
- **Context chips:** under the box, they show the project's enabled integrations with their status dots. They're read-only here; manage them on the Integrations page.
- **Keyboard:** Enter sends, Shift+Enter adds a new line, and `/` focuses the box.
- **Mentions (ADR 0010; ADR 0014 §3 and §5, amended 18 Nov):** the composer's **@ Mention** (or typing @) picks up to 3 departments and people in all, with the same picker and chips as a reply. It replaces "Send questions straight to"; none are picked by default, and they're stored on the CR. A mentioned department gets its rule questions directly. A mentioned person is tagged, gets their department's rule questions alone and signs the request. Every other department's rule question is proposed to the requester first, and intent questions always go to the requester. Every department row in a picker (here, the reply's mention and Ask a department) is one per department, never per role. The CR header then reads "Questions go straight to Compensation and Lena Brandt".
- **Suggestions (ADR 0009):** at the bottom, after Recent, the project's stored starter suggestions, made from its connected systems after a sync and never on page load. Each is clearly tagged as a suggestion (never a CR id or status), with its change-type tag and what it touches. Choosing one fills the box; nothing is sent. Admins and editors can refresh them and dismiss one; a dismissed suggestion doesn't return.
- **Empty state:** with no requests yet, the suggestions take Recent's place; with none stored, three example prompts, one per change type, labelled as examples. No marketing copy.

## 3. A CR: the thread and its panel

**The left side is a conversation thread** (the CR's lifecycle as a chat):
- **the request, in full** (ADR 0008 §6; design `): the owner's own words in the header band, on every tab and in every status, clamped to three lines with Show all, since the title is only its first sentence; "Edited by <name>" with the time once it has been edited;
- the requester's message;
- LOGIQ's reply with the requirement card summary;
- **question cards** inline: multiple-choice buttons plus "other", each with its "why it matters" line, who it's routed to, and its status; **ADR 0010:** a proposed department ("This needs Finance (comp-owner) to decide. Ask them?", **Ask** / **I'll answer**), "Ask a department" on any question waiting on the requester, and "Stated by <name>, not yet approved by <department>" on their answers to a department's question. For you names people first, then the department, the role last; never "D1 asks comp-owner"; the requester's reply box has an @-picker of departments (at most 3), and a mention shows on the reply and as a For you card for the department's people;
- **status chips with timestamps** between messages, e.g. `Needs clarification · 09:02:14`;
- **while LOGIQ works (ADR 0008 §6):** the header's chip counts the time elapsed from the run's start (`Understanding · 0:42`), in the browser, and the owner or an org admin has **Stop LOGIQ** in the status row. A cancelled CR reads "Cancelled by <name>", with **Edit request** and **Run again as written**; Edit is also offered after a failed run, and never once an approval has been requested, when a lock line says why;
- the PROTOLAB simulation, the business validation and the sign-offs, as cards in the thread;
- **ADR 0015 (approved 20 Nov; the notices 21 Nov):** **Request a change** (renamed from Change this on 21 Nov) on a CR approved for development; the banners "Changes CR-1048", "Being changed in CR-1061" and "Replaced by CR-1061"; the overlap card ("Changes what CR-1042 signed"); and the stale card ("CR-1042 was approved since you simulated; Run again to include its cases"). **Follow-up notices (§13):** the parent's requester, when someone else starts a follow-up, and its signers who are only notified (nothing they signed changes), when the follow-up's contract replaces a system, get a read-only card first on the parent's For you and a row in the bell under that CR. Notices never add to the bell's number; an unseen one shows a dot when nothing is waiting. Dismiss holds with a 6-second Undo, from either place.

**The right panel has tabs:**
- **Card:** the slots, each with its source, label and confidence.
- **Impact:** a grouped list by system (code, tables, segments, line items, config) with owners. A graph view is *should*. **As built (ADR 0007):** code only. Each repo shows its exploration state; each file card lists the functions the change likely lands in, with why, LOGIQ's note (likely changes · read, no change · unclear) and the lines it cites. No source text is shown. **ADR 0008 adds:** each repo's sync time, the decisions a file's functions bear on (only where a question cites that code), the reason a reading is stale or was refused, and a "Data models" card under the files once its design delta is approved. **Planning (ADR 0016 §7, amended 25 Nov):** a project whose exploration chose planning line items shows each model like a repo, mirroring the code cards with no separate design: the model's name, the version read and its state, its line items in rank order (module, name, format, the start of the formula as the model map sends it, the Linker area that chose it and LOGIQ's note), what each reads and what reads it, and the model's size, counted by code. Planning areas sit beside code's in "What changes behind the scenes". Code's risk factors (churn, fix commits, tests, owners) read "not measured" for a model. "No code system is connected" and "Not readable yet" show only when neither code nor planning was read. Never a list item or a cell.
- **Risk:** the level (icon and label), drivers, floors, duration, provisional or final.
- **Simulate (PROTOLAB's prototype, from deck slide 4):**
  - **Finance's card, "What it does to commission expense" (ADR 0008):** Forecast today (gross × 8%) against the behaviour, per seeded normal deal, with the totals worded "Across these N deals". Every figure is the engine's, from `get_cr_expense`; a quarter's total waits for a transaction source. A credit posted after the payout shows the paid amount and the flagged variance.
  - a scenario table with basis, rate, payout and outcome for each interpretation;
  - a **payout-by-interpretation** chart;
  - normal, boundary and exception scenarios;
  - controls to adjust rules and thresholds;
  - "approve the expected behaviour".

  Every number comes from the engine.

  **The generic Simulate tab (ADR 0012 §9; a design delta for approval)** replaces the table above for projects with no seeded examples: scenarios × systems with as-is → to-be per output; the agreement mark per cell (3/3, 2/3 or "models disagree", an icon and a label, never colour alone; ADR 0012 §12.12: agree, differ, close call or single run, with Simulate opening on Combined and an Evaluation view holding Run 1 and Run 2, a design delta for approval); the provenance line ("Generated by PROTOLAB" or "From <connection>"); the params, each with its source (a decision, a cited line, the request, or "assumed"); "Run again"; and each run's code behind Show more. Every figure is a sandbox run's. Finance's expense card shows only when an outcome is money that maps to an expense.
- **Contract:** a summary of the behavior contract (status, signatures, how much of the conformance matrix is green), linking to the full Contract screen (§5).
- **Timeline:** every event, with its time, actor, reason and evidence (`explored` and wordless findings left out: the step row says it), plus each agent step with its time and outcome for everyone (`GET …/timeline/steps`). The API computes the stages from the events (a pass under a second folds into the next), each stage's work and wait and who it waits on, and the totals (open for, model work as the union of the calls' windows, waiting on people). Admins also see each step's models, calls and estimated cost, and open a call (`GET …/timeline/calls/{id}`: what it read, by reference, and what it returned, as stored; 403 for anyone else). Folding a burst of messages from one person is the web's display rule.

Business users can do everything without leaving the thread. The panel is for detail.

```
 SIMULATE · CR-1042                                          policy v2 · quota accelerator 1.5×  [adjust]
 Scenario                 Basis     Rate   Payout    Outcome
 A  Expected: policy v2    $300K     8%     $24.0K   rep's expectation
 B  Deal amended           $225K     8%     $18.0K   re-based
 C  Credit applied         $250K     8%     $20.0K   net of credit
 D  Old policy at close    $300K     6%     $18.0K   booking-date rule
 Payout by interpretation ($K)   A ████████████ 24   B █████████ 18   C ██████████ 20   D █████████ 18
 [ normal ] [ boundary: exactly 100% quota ] [ exception: credit after payout ]        [ Approve behaviour ]
```

## 4. Integrations: namespaces and the store

**Integrations are grouped by project namespace:**
```
comp-fy27 /  github ●  jira ●  hubspot ●  m365 ●  anaplan (via UI) ●  database ●
snop-2027  /  anaplan (via UI) ●  database ●
```

**Each one shows:**
- the plugin name and publisher;
- the connection health;
- "Connected as `<account>`" and "access refreshes automatically" (no token expiry is shown);
- "Reconnect needed" when a refresh was refused: admins get **Reconnect**, everyone else "Ask an admin to reconnect";
- the scopes;
- the last sync;
- the project-specific scope (repos, Jira projects, models);
- an "access removed" state, when something in the scope is no longer granted;
- the sync status and stats of each repo;
- for a tickets plugin (ADR 0011): "Make CRs from", the optional intake filter; "Waiting for an owner", issues whose reporter maps to no one, each with a person picker; and "Changed in Jira, not re-read";
- for a database (ADR 0013 §9): the account card shows the user and `host:port/database` (a warning when TLS is Require); the scope picker groups tables by schema with row estimates, at most 200 in scope, and a table expands, for admins only, to its columns (type, key, foreign key, a "personal data" toggle pre-set by the name heuristic and by foreign keys into marked columns) and its 5 sample rows (admins only, shown as read); everyone sees each table's status ("14 columns · about 48,000 rows · read 20 s ago", or `schema_changed` and the refusals in their own words).

**The store** is a catalog grid with:
- category filters;
- a first-party or third-party badge;
- the capability badges (config · transactions · probe · webhooks · writeback);
- the auth type;
- "Add to project".

Roadmap tiles are labelled "coming soon".

**The connect flow** (ADR 0003): pick a plugin in a project, sign in to the system (GitHub also installs the app on the chosen repos), then the project scope, then a health check, then enable. There is no credentials form, **except a database's** (ADR 0013 §9): the engine (Postgres, MySQL, SQLite or BigQuery); host, port, database, user, a write-only password ("leave blank to keep" on edit, unless the host or port changed), TLS (Verify, Require, or Off only inside an allow-listed network) and an optional CA certificate; for SQLite, a file drop up to 20 MB; or for BigQuery, a billing project, dataset and location, using the deployment's Google identity. Saving tests the connection, and each refusal has plain words. A connection belongs to its project: only admins connect, reconnect and disconnect, and everyone with access to the project uses it. A plugin that isn't enabled in the deployment shows as unavailable.

## 5. The Contract screen (the PACTIQ agent's UI)

This screen is the "missing layer": **a shared, executable behavior contract, made visible before changes go live.**

```
 CR-1042 · Behavior contract v3 · fingerprint 9f2c…        Signed: Comp owner ✓ 11:02 · Finance head ✓ 11:20 · HR consulted
 APPROVED BEHAVIOUR  Pay 8% on net amended deal value using the policy effective at close.
                     Apply the quota accelerator and flag any variance.
 DECISIONS  D1 policy at close · D2 re-base on amended value · D3 credits reduce basis (D-0142, reused)
            D3a deal-tagged on-account credits count · D4 accelerator 1.5× above 100% quota      [evidence ▸]
 CONFORMANCE                 CRM (HubSpot)   Comp model (Anaplan)   comp-sync   Forecast (Anaplan)
   P1 booked Q4 / closed Q1      ✓              ✗ D1                  ✓           ✓
   P2 amended after close        ✗ no flag      ✗ D2                  ✗ D2        ✗ basis
   P3 on-account credit          ✓              ✓                     ✗ D3a       ✗ basis
   P4 101% of quota              ✓              ✗ D4                  ✓           ✓
 CONFIGURATION DRAFTS (PROTOLAB) ▸ Anaplan · HubSpot · comp-sync        MONITORS ▸ 0 exceptions outside range
```

**What the screen shows:**
- **Header:**
  - the contract version and fingerprint;
  - each signature with its role, time and status;
  - who was consulted.

  Any change to a decision or scenario makes a new version and resets the signatures.
- **Approved behaviour:** one plain-language statement, plus scope and effective date.
- **Decisions:** each with who decided, when, and the evidence (source citations, PROTOLAB runs). Reused decisions show where they came from, for example D-0142.
- **Scenarios:** normal, boundary and exception scenarios, each with its expected outcome, from the pinned simulation's canonical run (ADR 0012). A scenario the runs disagree on is listed apart, with its reason; a param still assumed reads "assumed, not decided".
- **The conformance matrix:** scenario × system, the columns labelled by commit or revision (ADR 0012 §6).
  - Every cell links to its evidence: the cited lines or formulas and both execution traces (a UI probe export, a test run or a CRM read later).
  - A failing cell names the decision it breaks.
  - Before the build, the matrix is the developers' to-do list. After the build, it turns green.
- **Configuration drafts:** PROTOLAB's suggested changes, only on the systems where the logic lives (ADR 0012 §3b), for developers and modellers to implement: a code patch, planning formula or model changes, or a database schema change, each with "Changes" and "Assertions" in that app's terms (unit tests, check line items or expected cells, check queries), every expected value a run figure. Proposed new structure is marked new. Never applied automatically.
- **The change flow** (ADR 0012 §3c): today and after as a graph derived from the run, with a scenario dry-run step by step, in plain language; on Simulate too.
- **Monitors (after go-live; later, ADR 0012):** payouts within the expected range, variance flags and exceptions over time, read-only.
- **Inherited (ADR 0015):** the earlier contracts it changes, with each inherited scenario ("From CR-1042's contract v2") marked same or changed, and a replaced system's cells reading "Replaced by CR-1061 v1".
- **History:** every version, with a diff of decisions and scenarios.
- **Export (later, ADR 0012):** OKF Markdown, JSON, and a Jira attachment to the sandbox Jira.

## 6. Approvals and alerts

- **The inbox** lists approvals by risk level and due time, with filters for "mine" and "my domain".
- **The Very High (CIO) view** shows everything on one screen:
  - what changes;
  - the top 3 drivers;
  - the money and people at stake;
  - the duration;
  - approve, approve with conditions, reject, or ask for a review.
- **The bell** shows the in-app feed. Only changes of state appear there; Low and Medium go into a daily digest.

## 7. Knowledge base (admins only; ADR 0017)

Opened from the avatar menu, never the top nav; anyone else gets "For admins only". `/knowledge/`, for the project chosen on Home, with four tabs:
- **Sources:** each connection's health, what's stored by kind, and the index checks (last read and version, failures with their reasons, embedding coverage, links matched by name only, formula references), with Sync now, Re-index and Purge stale entries.
- **Browse:** every kind, searched on the server and paged; an entry shows its signature or formula, where it came from, its links by kind, a one-hop neighbourhood and where it's used.
- **Decisions:** the org's (filter: this project's requests), with who decided, when, where reused and the history; Retire or supersede, with a reason.
- **Contracts:** each CR's versions and what they cover, linked to the Contract screen (§5).

Nothing is hand-edited: the index stays derived from its sources. The OKF bundle (05 §4) gets a Documents tab once it's built.

## 8. Visual language (summary; the full system is in 12 §2)

- **Type:** **Geist** (SIL OFL), a neutral grotesk, with its attribution kept in `web/ATTRIBUTIONS.md`. Inter was dropped because Impeccable flags it as an overused font.
- **Base size:** 0.875rem (14px) for body text, with a three-tier scale.
- **Colour:**
  - white background, neutral greys, one accent (blue);
  - status colours are reserved for lifecycle states;
  - the five risk colours always come with an icon and a label.
- **Shape:** 0.5rem radius, hairline 1px borders, minimal shadow.
- **Motion:** subtle only, and `prefers-reduced-motion` is respected.
