# Product

## Platform

web

## Stack
- **Web:** Next.js 16 (App Router, static export), React 19, Tailwind CSS v4 and HeroUI v3, in a light theme only.
- **Backend:** FastAPI on Python 3.14, with Google ADK agents and LiteLLM as the model facade.
- **Data and hosting:** PostgreSQL with pgvector, on one server with Docker or on Google Cloud.

Already decided; see `docs/prd/06-architecture.md`.

## Users
People are **business users of a project**, each in one or more of the org's departments, with a **sign-off flag per department** (ADR 0014). No fixed stakeholder roles: a business names its own departments.
- **Requester** (the requirement owner, e.g. Sales leadership): raises the change request, is asked first, and approves its intent by approving one behaviour on Simulate. That builds the contract.
- **Sign-off people** of a department (e.g. Finance for comp-plan rules and customer credits, Sales Ops for CRM rules, Engineering for the code): answer their department's questions, may assign one to a member, and sign the contract for their department.
- **Members** who don't sign off see their department's questions read-only, and answer and sign for it once assigned one of its questions.
- **Tagged people:** anyone the requester tags signs the contract themselves.
- **Sales rep:** raises payout disputes, e.g. "Why am I $6,000 short?"
- **Developers and testers:** receive the behavior contract and its conformance checks.

**Signing (ADR 0014 §4; first):**
- Every department the CR involved signs once, by any one of its sign-off people (the requester too, when she is one) or an assignee of one of its questions: a department asked, assigned in, sent a stated answer for approval, or mentioned, and each department a fired risk floor brings in (e.g. commission expense brings in Finance). Every tagged person signs too.
- With no department involved and no one tagged, the requester's approval closes it alone, at any risk level, and the contract says so.
- Each signature is pinned to the contract's fingerprint. A change to any decision or scenario makes a new version and resets every signature; so does a newly involved department or tag during sign-off.

## Product Purpose
INCEPTIQ, *business logic conformance & simulation*, makes intended behaviour explicit before code is built:
1. It exposes ambiguity in a change request.
2. It simulates the competing interpretations and shows their business impact.
3. It records the approved decisions, with evidence, in an executable behavior contract that's enforced across systems.

**Success:** fewer disputes, more consistency, shorter lead time.

## Positioning
- An intelligence layer, not another agent that answers questions about business data.
- LLMs answer questions, and comp platforms calculate payouts. INCEPTIQ validates the business logic behind them, across CRM, comp and finance, before go-live, and complements the comp platform.

## Operating Context
- **Change requests** arrive as Jira tickets, or through the Home box "What should we change in <project>?".
- **The logic lives in** the systems a project connects: code (GitHub, Azure DevOps Repos), planning models (Anaplan) and databases (Postgres, MySQL, SQLite, BigQuery).

## Capabilities and Constraints
- **The three agents:**
  - **LOGIQ** investigates the rules, the ambiguity and the dependencies.
  - **PROTOLAB** simulates the interpretations and drafts configuration logic.
  - **PACTIQ**, the contract agent, builds the behavior contract and its Contract screen.
- **LLMs never state a figure.** Code does: the engine, or code a model writes from cited sources and a sandbox runs (ADR 0012).
- **Systems of record are read-only.** The sample data is synthetic only.
- **Integrations are separate plugins,** grouped by project namespace and listed in the app's store.

## Brand Commitments
- **Names:** INCEPTIQ; the agent names LOGIQ, PROTOLAB and PACTIQ.
- **Promise:** "Enter the logic. Explore the possibilities. Return with the truth."
- **Visual direction:** light, minimal and calm, in the spirit of nextjs.org. One accent; Geist (see DESIGN.md).

## Evidence on Hand
- **The synthetic company and its scenarios:** `docs/prd/07-synthetic-company-and-test-packs.md`. The hero is CR-1042 with deal DL-4471 and scenarios A–D ($24K / $18K / $20K / $18K).
- **No real customers, testimonials, pilots or pricing exist.** Never fabricate them.

## Product Principles
1. **Expose, don't assume.** Anything unclear becomes a question with numbers, never a guess (0 rules guessed).
2. **Evidence for every number.** Each figure links to its source or to the engine's computation.
3. **The business decides; the system proves.** Approvals are explicit, pinned to a version, and enforced by conformance checks.
4. **Ask once.** Answered decisions are reused until something they relied on changes.
5. **Read-only.** INCEPTIQ never writes to a system of record.

## Accessibility & Inclusion
WCAG 2.2 AA: keyboard-complete, visible focus, never colour alone, respect for reduced motion, and zero axe violations in end-to-end tests.
