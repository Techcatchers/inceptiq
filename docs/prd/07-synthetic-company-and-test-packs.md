# 07 · Synthetic company and the behavior contract

The MVP uses **synthetic data only**, and every connected system is read-only. One seeded generator in `synthetic/` produces every system's data from the same seed, so any run can be reproduced.

**Commission is the example, not the product (ADR 0012).** The demo seeds nothing: PROTOLAB simulates from the logic INCEPTIQ syncs (an ERPNext fork, the Anaplan sandbox's formulas, Jira requests) over records it generates, or reads from a connected database (ADR 0013), and stores them on the simulation. CR-1042 below stays as the eval oracle's case (E11): its seed (`make seed`) feeds the existing tests and evals and seeded projects only, and no new seed is added.

## 1. The company

| Area | Contents |
|---|---|
| **Comp plan** | **Policy v1**, until 31 Dec 2026: 6% of the booked deal amount. **Policy v2**, from 1 Jan 2027 ("next quarter"): 8% on closed deals, net of customer credits. **Quota:** quarterly, per rep. Whether attainment above quota gets an accelerator or a cap is an open decision. |
| **Sales team** (HubSpot owners) | **120 reps** in 9 teams: region (NA, EU, APAC) × segment (SMB, Mid, Enterprise). Each team has a Sales lead and each rep has a quota. |
| **Customers** (HubSpot) | **2,000 companies and contacts** across the 9 segments |
| **Deals** (HubSpot) | About 3,000 closed deals over 4 quarters, with booking date, close date and amount. About 8% were **amended after close**, which shows in the property history. |
| **Finance** (the ERP's tables in the business database, below; the Oracle Fusion emulator is parked, ADR 0013 decision 2) | A sales invoice for each closed deal, and **credit notes** (returns against a Sales Invoice). Some are applied to the deal's invoice; others are **on-account**, meaning unapplied. |
| **Comp and forecast models** (Anaplan, a sandbox workspace; ours carry the prefix `IQ `, as in `IQ Comp Plan`, and nothing else there is read or changed: ADR 0006 §7–§8) | **Comp Plan**: rate by policy version, basis, quota attainment, accelerator and payout per rep per quarter. **Forecast**: commission expense. Plus 3 distractor models: Headcount, Opex and Capex. The import and export actions used for probing are built in. Number cells only. |
| **Middleware** (GitHub repo `comp-sync`, Python) | Builds the comp model's import files from HubSpot deals and ERP credits. It's small on purpose: the 1M-line scale lives in the E4 repo (08). |
| **Business database** (`demo-erpdb`, MariaDB in compose's `dbs` profile; ADR 0013 §12) | Six tables shaped like the ERPNext fork's (`tabCustomer`, `tabSales Person`, `tabSales Team`, `tabSales Invoice`, `tabSales Invoice Item`, `tabPayment Entry`), with foreign keys and table comments, read by a read-only role `iq_reader`. DL-4471 is invoiced at $300,000 and credited $75,000; DL-4502 carries the $50,000 on-account credit note CM-2207. The 100-table schema and the payout history are later, with FR-8. |
| **Microsoft 365** | Word: the comp plan v2 policy. Excel: the comp team's commission calculator. Outlook: an email thread between Sales Ops and Finance about credits on amended deals. |
| **Jira** | <ul><li>**CR-1042**, the policy change (below).</li><li>**DISP-311**, a rep's dispute: "Why am I $6,000 short?"</li><li>**CR-1043**: "From Q2, the accelerator above 120% of quota rises to 2×."</li><li>**CR-1050**: "Move commission calculation out of the planning model into a dedicated comp platform."</li><li>The history ticket **CR-0991**.</li></ul>On the team's Jira Free site the tickets live in projects `REQ` and `DISP` and carry the keys the site assigns (`REQ-1`…, never `CR-…`, so they can't be mistaken for INCEPTIQ's CR IDs); the names above stay in their summaries (ADR 0011). |
| **Knowledge base seed** | **D-0142**: "Customer credits reduce the commission basis", decided by the comp owner and Finance head on 12 Mar 2026 in CR-0991. Plus the glossary: booking date, close date, amendment, credit memo, on-account credit, quota attainment, accelerator. |
| **People** (env users) | Requirement owner (Sales leadership), comp owner, Finance head, Sales Ops lead, a Sales lead per team, rep R-017 (who raised the dispute), HR/Legal, CIO, CFO, dev lead. |

> **CR-1042 (from Sales leadership):** "Pay 8% commission on closed deals, net of customer credits, from next quarter."

## 2. Each system's reading of the policy (planted)

**The hero deal, DL-4471**, belongs to rep R-017 in SMB-NA:
- **booked** 18 Dec 2026 (Q4, policy v1);
- **closed** 12 Jan 2027 (Q1, policy v2) at **$300,000**;
- **amended** on 3 Feb 2027 to **$225,000** (a scope reduction).

A second deal, **DL-4502** (booked 8 Jan 2027, so Q1 and policy v2; $300,000, closed in Q1), has a **$50,000 on-account credit memo** on its customer's account.

**The four interpretations:**

| Reading | Basis | Rate | Payout |
|---|---|---|---|
| A. Policy v2 at close, original amount (what the rep expected) | $300K | 8% | **$24,000** |
| B. The amendment re-bases the deal | $225K | 8% | **$18,000** |
| C. The credit reduces the basis (DL-4502) | $250K | 8% | **$20,000** |
| D. The old policy, picked by booking date | $300K | 6% | **$18,000** |

**What each system does today:**

| Where | Today's logic | Effect |
|---|---|---|
| Policy (Word) | "8% on closed deals net of customer credits from next quarter". It's silent on booking date versus close date, on amendments, on on-account credits and on the accelerator. | Ambiguous |
| The comp team's Excel | Close date selects v2; uses the original amount; ignores credits | DL-4471 → $24,000 |
| HubSpot | The record shows the amended $225K; its history shows the change came after close; nothing flags it | Sales Ops sees $225K |
| Anaplan Comp Plan | Picks the policy **by booking date**; uses the amount at close (not the amended amount) | DL-4471 paid **$18,000**: **the right total for the wrong reason** |
| Middleware `comp-sync` | Nets only credits applied to the deal's invoice; misses on-account credits | DL-4502 paid on $300K |
| ERP (the business database) | Applied versus on-account credit notes | $50K on-account credit on DL-4502's customer |
| Anaplan Forecast | Commission expense = gross bookings × 8% | Expense overstated |
| UAT payout history | 1,000 lines, including manual adjustments | Some lines paid on the old policy after the quarter started |

**The approved behaviour:** "Pay 8% on net amended deal value using the policy effective at close. Apply the quota accelerator and flag any variance."

| Decision | Choice |
|---|---|
| D1 · Policy version | The policy effective at **close** |
| D2 · Amendments | Re-base on the **amended** value. An amendment after the payout period is flagged as a variance. |
| D3 · Customer credits | Reduce the basis (D-0142, **reused**). Exploration then raises **D3a**: do on-account credits count? Finance answers: yes, when Finance has tagged the credit to the deal. **A credit posted after the payout date is flagged only:** the paid amount stays, the difference is reported as a variance, and nothing is clawed back (decided 13 Nov; ADR 0008). |
| D4 · Quota threshold | An **accelerator** of 1.5× on attainment above 100% (not a cap) |

**The outcome:**
- **DL-4471:** 8% × $225,000 = **$18,000**, with a variance flag. DISP-311 is explained, with evidence.
- **A credit after the payout (seeded as `EX-2`, the contract's S9):** $300,000 at 8% was paid **$24,000**; a $50,000 tagged credit posted afterwards would have made it $20,000, so **$4,000 is flagged** and $24,000 stays paid. The engine takes the payout date and each credit's posted date; a credit posted on the payout date is on time.
- **Right number, wrong reason:** Anaplan paid $18,000 by applying the old 6% policy, not because of the amendment. Every unamended deal booked in Q4 and closed in Q1 is **underpaid by 2 points**. The generator decides how many deals and how many dollars; the demo reads the real counts.

**Where the change lands:**

| System | Change |
|---|---|
| Anaplan Comp Plan | Select the policy by close date; basis = amended amount net of credits; add the accelerator |
| `comp-sync` | Send amended amounts and amendment dates; include deal-tagged on-account credits |
| HubSpot | An "amended after close" flag, so the variance is visible |
| Anaplan Forecast | Use the net basis |
| ERP | None (read only) |

## 3. The sealed answer key

- **Testers own it.**
- **It contains:**
  - the planted readings in §2;
  - **at least 5 hidden differences that developers never see.** Examples: a split deal with two owners; a currency-conversion date; rounding per line versus per payout; a rep whose quota changed mid-quarter. **A credit posted after the payout date is no longer hidden:** it is a public seeded example with a golden test (ADR 0008), and the user names its replacement in the sealed key so the count stays at five.
- **Each entry lists** the expected finding, the system it's in, and the evidence a correct finding must cite.
- **Expert-approved outcomes.** A comp expert (a team member who isn't a developer) independently computes the approved payout for **50 seeded scenarios**. This is the ground truth for "outcomes match expert-approved" (08, E11).
- **It's sealed until Wednesday 25 Nov.**

## 4. Generator and reset

**The generator:** `synthetic/generate.py --seed 1042`. It writes:
- the HubSpot loader JSON: companies, contacts, owners, deals and amendment history;
- the Oracle SQL: AR invoices, credit memos and payout history (parked with the emulator; the demo's business database is `synthetic/erp_db.py`'s, below);
- the Anaplan import CSVs (a one-time load through the UI);
- the Excel calculator;
- the Jira ticket bodies.

It's deterministic: the same seed always gives byte-identical output.

**The first slice (ADR 0004):** `synthetic/cr1042.py` writes `synthetic/out/cr1042.json`: the two policies, DL-4471 and DL-4502, R-017's quarter, the boundary and exception examples, readings A–D, D-0142 and the glossary. `make seed` loads it into a project's `example` rows and the decision ledger, until the CRM and ERP plugins supply them.

**The business database (ADR 0013 §12):** `synthetic/erp_db.py` (standard library, seed 1042) writes `synthetic/out/erp_db.sql`, which `demo-erpdb` runs at its first start (`make dbs`). Every value is synthetic.

**Starting over:** `docker compose down -v` deletes the local data; then `make quickstart` and `make demo` load the sample again.

## 5. The behavior contract (what PACTIQ produces at approval)

The "missing layer" is a **shared, executable behavior contract, made visible before changes go live**. PACTIQ builds it from the approved decisions, before any screen or configuration exists:

| Artifact | Contents | Runs where |
|---|---|---|
| `contract.md` (OKF) and `contract.json` | The approved behaviour statement; decisions D1–D4 with who, when and evidence; scope; effective date; fingerprint | The Contract screen (11 §5); Jira attachment |
| `scenarios.csv` | **Normal, boundary and exception** scenarios: inputs mapped to the expected payout, each tagged with the decisions it exercises. Covers A–D, exactly 100% of quota, a credit posted after payout, an amendment after the period, and a split deal. | Any test tool. UI automation attaches it to UI tests later (roadmap). |
| `conformance/` | One check per system:<ul><li>the comp model (a UI probe: import the scenarios, export the payouts, compare);</li><li>`comp-sync` unit tests (`tests/test_comp_sync.py`);</li><li>HubSpot (the amendment flag is present);</li><li>ERP read checks.</li></ul> | CI and the conformance matrix |
| `config/` | **PROTOLAB's configuration logic drafts** for each target system: Anaplan line-item formula changes, a HubSpot property and workflow. For developers to implement; never applied automatically. | Developer handoff |
| `monitors.sql` | After go-live:<ul><li>payouts sit within the contract's expected range;</li><li>amended deals carry the variance flag;</li><li>credits are netted.</li></ul> | Scheduled, read-only. Results show on the Contract screen. |
| `README.md` | What each check proves, linked to its decision | Jira attachment |

**Intended differences:**
- Before the build, the conformance checks fail on exactly the scenarios meant to change. That's the developers' to-do list.
- After the build, they pass.
- Scenarios meant to stay the same are checked in the same run.

**Monitoring** is the "implement and monitor" step. The contract's monitors keep running after go-live and raise exceptions that fall outside the expected range.

**As built for the MVP (ADR 0012):** the contract is a `contract` row that code builds at the owner's approval, from the pinned simulation: the approved statement, the params with their sources (a param still assumed after the one guess round shows as "assumed, not decided"), the decisions, the scenarios with their expected outcomes (a scenario the runs disagree on is left out, with its reason), each system's configuration draft, and the conformance cells (each system's as-is against the to-be, with cited lines or formulas and both execution traces). Signatures are `contract_signed` events pinned to the fingerprint. `monitors.sql`, the Jira attachment, the tests PR and the OKF export are later.

**Roadmap:** once the target screens exist, UI automation reads `scenarios.csv` and the contract, writes UI tests, runs them, and posts the results back into `verifying`.
