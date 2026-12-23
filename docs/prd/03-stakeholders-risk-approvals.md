# 03 · Stakeholders, risk and approvals

## 1. Who gets involved

This is decided by **relevance plus risk**. It's computed, and every entry has a reason, including "not involved".

1. **Domain tags on graph entities.** For example: `invoice_lines` → Finance, HubSpot deals and quotes → Sales, the Anaplan demand plan → Supply planning/Ops.
   - LOGIQ proposes each tag from names and docs.
   - A person confirms it once.
   - It's stored as an edge (05 §2).
2. **Ownership edges** come from:
   - CODEOWNERS and commit history;
   - Jira component leads;
   - HubSpot owners and teams;
   - Anaplan model owners;
   - database table comments.
3. **A department per question area (ADR 0014).** A key's area (`comp`, `finance.credits`, `crm.deal`, `code.author_membership`, or else its first two segments) maps to the most relevant of the project's departments: compensation → Finance, code ownership → Software/IT. LOGIQ's Matcher picks it, and code checks the pick, which is cached per project and area. Two equally relevant departments, or none, mean the requester. The question goes to that department's sign-off people, who may assign a member of the department.
4. **Relevance per domain** combines:
   - the share of the impact set in that domain, weighted by money and number of people affected;
   - explicit triggers: any price change → Finance is consulted; a price customers can see → Sales is informed; a sensitive attribute in a targeted segment → Legal is consulted (§2.3).
5. **The output is a RACI:**
   - **Accountable:** the requirement owner.
   - **Responsible:** the teams that own the affected code.
   - **Consulted:** domains at or above the relevance threshold, or with open questions in their area.
   - **Informed:** everyone else who is touched.
   - **Signers:** every department the CR involved, plus every person the requester tagged (§3).
6. **The level involves no one; a fired floor involves a department (ADR 0014).** Each floor (financial reporting, employee pay, a sensitive attribute) has an area, which the same Matcher and cache resolve to a project department; that department signs, even if no question went there. The CIO and CFO take part like anyone else: as sign-off people of a department the CR involves, or when tagged.
7. **Learning stays visible.** We record who actually answered or overturned each question key, and suggest routing changes. A person approves every policy change, so nothing drifts silently.

**Identity and the app role come from auth** (06 §5): built-in users and vendor groups map to viewer, editor or admin, and nothing else. **The business configures everything else (ADR 0014):**
- Departments are one org-wide list.
- An admin adds the people of each project by username or email, each with one or more departments and a sign-off flag per department.
- A department is created from the person's modal.
- The app role is shown for information only.

There are no fixed stakeholder roles.

## 2. Risk levels

### 2.1 Change type sets the floor

| Type | Example | Lowest possible level | Typical duration |
|---|---|---|---|
| A config or data value | The commission rate for one team, 8% → 9% | Very Low | days |
| Logic in existing code or config | CR-1042: commission basis and the policy at close | Low | 1–3 weeks |
| A new capability in an existing system | A per-team accelerator schedule | Medium | weeks |
| Additive schema change | A new column | Medium | weeks |
| Destructive schema change, or data migration | Re-key payout history from booking date to close date | **High** | 1–3 months |
| Integration change | A new HubSpot → comp-model sync field (amendment date) | Medium | weeks |
| Platform, framework or vendor change | CR-1050: move commission calculation into a dedicated comp platform | **Very High** | months to years |

### 2.2 Scoring (plain code, so the same evidence always gives the same level)

**Impact (1–5)** is the highest of these five factors. Thresholds are set per org; these are the defaults:

| Score | Money per year through the logic | People affected | Systems touched | Criticality | How reversible |
|---|---|---|---|---|---|
| 1 | under $10k | under 10 | 1 | internal only | a toggle |
| 2 | under $100k | under 100 | 2 | — | a redeploy |
| 3 | under $1M | under 1,000 | 3–4 | customers can see it | a config migration |
| 4 | under $10M | under 10,000 | 5–6 | — | a data migration |
| 5 | $10M or more | 10,000 or more | 7 or more | financial reporting or regulated | irreversible |

**Likelihood (1–5)** is the rounded average of five factors. Each factor is normalised to 1–5 by thresholds set per org.

| Factor | Measured by |
|---|---|
| Complexity of the code touched | Churn (commits per file over 365 days) and number of call sites |
| Open or assumed answers | Their count |
| Test coverage | The gap on the impact set |
| Defect history | Fix commits on the touched files over 365 days |
| Coordination | The number of owning teams |

Churn and defect history are read from file nodes' `attrs`, which the code sync fills from git history (ADR 0005 §6).

**Inputs and default bounds after exploration (ADR 0007 §4).** They are measured over the impact set: the files holding the functions the change lands in. The bounds are for scores 1–4 (above the last: 5), and live in `org.settings["risk_thresholds"]`. An absent fact is unmeasured, never 0.

| Factor | Raw input | Default bounds |
|---|---|---|
| Systems touched | Connections with at least one impact-set file | 1, 2, 4, 6 |
| Complexity | The higher score of the largest churn and the largest call-site count | 2, 5, 12, 24 · 2, 5, 10, 25 |
| Test coverage | Files with no test file reaching them, as a percentage | 0, 25, 50, 75 |
| Defect history | The sum of fix commits | 0, 2, 5, 10 |
| Coordination | Distinct owning teams | 1, 2, 3, 4 |

Questions with a `code.` key (is a commit author in the org?) don't count as open answers.

These follow the just-in-time defect-prediction features in the literature (08 §5).

**Level** = impact × likelihood:

| Score | Level |
|---|---|
| ≤ 4 | Very Low |
| 5–8 | Low |
| 9–12 | Medium |
| 15–16 | High |
| 20–25 | Very High |

### 2.3 Floors and phases

**Floors can only raise a level:**
- a destructive migration is at least High;
- a platform or framework change is Very High;
- an effect on financial reporting is at least High;
- a sensitive attribute (age, gender, ethnicity, other protected classes) in a targeted segment is at least High;
- any unreadable system marks the level provisional and raises it one step. "Unreadable" means a read that failed. A factor with no source yet (nothing connected, or a repo not indexed) is *unmeasured*: it's left out of the score, named on the risk card, and marks the level provisional without raising it (ADR 0004).
- a change to **employee pay** (commissions, bonuses) is at least Medium. Commissions are wages in many jurisdictions; California, for example, requires commission agreements in writing.
- a change to **commission expense** is an effect on financial reporting, because capitalised contract costs fall under ASC 340-40.

**Floors raise the level and give their reason, and a floor with an area brings in its department (ADR 0014).** The financial-reporting, employee-pay and sensitive-attribute floors each carry an area. The Matcher resolves it to one of the project's departments, cached per project and area, and that department becomes an involved signer department even if no question went there. An area matching no department, or two equally, brings nobody in, and the owner sees "Financial reporting needs a department: none in this project matched". The change-type floors have no area. The level itself adds no signer.

**Phases.** The level is computed at triage (from the text alone), again after exploration, and again whenever the CR's fingerprint changes. Every result is kept with its timestamp.
- **provisional** until sign-off. Business review can move the level, because it adds evidence: PROTOLAB's scenarios can raise new questions, its configuration drafts make the systems touched and the reversibility concrete (the touched systems are the contract's `systems[]`: change targets, consumers, data sources and new structure, derived by code; ADR 0012 §9), and the business can edit the behaviour. PROTOLAB never rates; PACTIQ re-scores with the same code. A changed level re-scores the card; it doesn't change who signs (ADR 0014).
- **final:** the level pinned to the signed fingerprint.

**Who does what.** The LLM proposes the change type and extracts the facts. Everything else in this section is code.

### 2.4 The risk card

The card shows:
- the level, with its icon and label (never colour alone);
- the top 3 drivers, each with an evidence link;
- the floors applied;
- the estimated duration;
- whether it's provisional or final.

## 3. Approvals and alerts

**Who signs (ADR 0014; replaces the per-level approvers table):**
- **The requirement owner** approves the intent (the behaviour approval).
- **Every department the CR involved signs,** through any one of its sign-off people, or a member a sign-off person assigned to one of its questions. A department counts as involved when a question was asked of it, assigned in it or sent to it for approval, or when the requester asked or mentioned it.
- **Every department a fired floor brought in signs** (§2.3).
- **Every person the requester tagged signs individually,** even after their department has signed and even without a sign-off flag.
- **An earlier contract's signers sign when this CR changes what they signed** (ADR 0015): its frozen signer set joins, when any inherited scenario is changed. When none is, they're only notified.
- **No department involved (by a question, a tag or a floor) and no one tagged:** the contract closes at the owner's approval, **at any risk level**, and never silently. It's stored as `approved_alone`, and the Contract and CR pages say "Approved by the requester alone at <level> risk: no department was involved", listing every floor that matched no department.
- **Channels and time limits** stay as before: in-app; email and chat are *should*; escalation is roadmap.

**Rules:**
- **Approvals are pinned to the fingerprint** (02 §1).
- **The owner approves intent** ("these outcomes match my intent"); each signing department approves the behaviour for its area.
- **A stated decision needs its authority (ADR 0010):** a decision the requester stated on another department's question must be approved by that department before the contract is signed (`→ approved_for_dev` is refused until then), so no rule in a final contract is guessed.

**What a CIO alert contains, on one screen:**
- what changes, in business terms;
- the top 3 drivers;
- the money and people at stake;
- the estimated duration;
- four actions: approve, approve with conditions, reject, ask for a review.

**Avoiding alert fatigue:**
- an alert only fires when the state changes;
- duplicates are merged;
- Low and Medium go into a daily digest;
- executives see only what the policy sends them.

**Calibration (roadmap).** Compare the predicted level with what actually happened after release: incidents, reverts, slips, and DORA's change-fail rate. Threshold changes then need a person's approval.
