# Self-review: run this before handing over any change

**Who:** anyone making a change, a person or a coding agent. Run it after the work is done and **before** reporting back.

**How:** go through every section. Each item ends with one of:
- **✓**: done, with evidence;
- **n/a**: doesn't apply;
- **✗**: not done. Say why in the pull request.

**Steps:**
1. Go through every section in order. Don't skip any.
2. Run the commands it asks for and keep their real output: `make check`, `pre-commit run --all-files`, the focused tests, and an eval subset for agent changes.
3. For UI changes, pass the UI quality gates (`docs/prd/12-frontend-guidelines.md` §13):
   - screenshot the changed screens at 1440, 880 and 390, and look at them.
4. Fix what you can. Anything still ✗ goes under "Not done or risks"; never present it as done.
5. Put the summary (§11) in the pull request.

**Honesty rules:**
- Never claim something was verified unless it actually ran. Name what was skipped.
- Report failing tests and checks, with their output.

## 0. Scope
- [ ] I re-read the request. Everything asked for is done. **Nothing unrequested slipped in:** no extra features, refactors or dependencies.
- [ ] Wherever a rule had to bend, I **stopped and asked** instead of quietly working around it. The rules are `AGENTS.md`, PRD 12–16, design approval and read-only systems.

## 1. Read my own diff
- [ ] I read `git diff` (and any untracked files) top to bottom, file by file.
- [ ] Every change has a reason I can state in one line. Nothing is stray: no debug edits, no reformatting of files I didn't otherwise touch.

## 2. Correctness
- [ ] I traced the real flow end to end: inputs, outputs, error paths, empty states, boundaries. For the payout engine, that means exactly-100%-of-quota, amendments after close and credits after payout.
- [ ] **Bug fixes target the root cause.** I grepped every caller of the function I touched.
- [ ] **No silent fallbacks.** Misconfiguration fails loudly.
- [ ] **Data rules hold:**
  - money is integer cents;
  - times are timezone-aware UTC;
  - tools with side effects are idempotent;
  - events are insert-only.
- [ ] **Numbers come from code**, never from the LLM: the engine, the risk scoring, the routing.

## 3. Tests and evals (evidence required)
- [ ] I added or updated tests for the change, at the right layer: unit, integration, contract or end to end.
- [ ] **I ran them,** and the pull request lists each command with its result. Failures and skipped tests are reported as they are.
- [ ] **For agent, prompt or model changes:** the eval set exists, I ran the subset (`make eval AGENT=… SUBSET=5`), there's no regression against the last recorded run, and cost per run is measured (14 §6).
- [ ] **For contract and payout logic:** the scenarios, including boundary and exception ones, pass in the engine.

## 4. Tooling is green
- [ ] `make check` passes: ruff, format, pyright, the import contracts, file length, unit tests and the coverage gates.
- [ ] `pre-commit run --all-files` passes, and VS Code shows **0 problems** in the files I touched.
- [ ] For web changes: `npm run check` and `npm run build` pass.

## 5. Architecture rules
- [ ] **No direct third-party imports** outside their facade. Models go through LiteLLM aliases only (`config/models.yaml`).
- [ ] **No vendor names in `core/`** (code, prompts or tests). Plugins import only `inceptiq_sdk`.
- [ ] **Size and order:** files are at most 400 lines, functions sit within the complexity caps, and each function is defined above its callers.
- [ ] **No hard-coded verb or keyword tables.** Policy lives in code or config, never in prompts.

## 6. UI changes
- [ ] **Big change?** If so, a maintainer **approved the design before coding**. The pull request links to it.
- [ ] **Design system only:** tokens only, `rem` units, shared components from `web/ui/` (any new shared one added there), light theme. Risk and status always show an icon plus a label.
- [ ] **I looked at it** (12 §13): screenshots of every changed state at 1440, 880 and 390, each one looked at for overlap, overflow, stray wraps and sideways scroll at 390. Every new view has a skeleton, an error state and an empty state.
- [ ] **Edges measured:** a repeated list or table has an e2e that checks its rows share their x at each width, with an optional value missing (`web/e2e/request-rows.spec.ts`).
- [ ] **Core layout principles** (`DESIGN.md`, all twelve), each checked:
  - aligned to a shared grid, with no content-sized columns in repeated rows;
  - one primary, and the next step at the top;
  - quiet by default: at most one emphasis per row, no chip on most rows, and any new chip has a reason in the PR;
  - the title first, one meta line;
  - no layout shift between tabs or states; empty cells in rows keep their width;
  - no empty tracks in one-off layouts;
  - clamped text, no badge wrapped alone;
  - one component per pattern;
  - plain, specific copy, no "…" in labels, relative times;
  - popovers float, never push;
  - ring, never a border and a shadow;
  - container queries, nothing scrolling sideways at 390, 3:1 for controls.
- [ ] **Accessibility:** zero axe violations; keyboard paths and focus are checked.
- [ ] **New assets** are copyright-free and listed in `web/ATTRIBUTIONS.md`.

## 7. Security, privacy and data
- [ ] **No secrets, tokens or personal data** in code, logs, fixtures, prompts or screenshots. Fixtures are synthetic.
- [ ] **Read-only to systems of record.** Writeback goes only through opt-in scopes, to sandbox targets.
- [ ] **Access is checked before display.** SQL is parameterised, and agent Markdown is sanitised.
- [ ] **Schema changes** come with a reversible Alembic migration and an integration test.

## 8. Logs and observability
- [ ] Logs go through the facade, using **registered events**, and carry `cr_id`, `run_id`, `request_id` and the trace. There's no `print` or `console`.
- [ ] Agent runs write an `agent_run` row and spans, without logging raw prompts or outputs.

## 9. Docs and versioning
- [ ] **Every commit is a Conventional Commit that says why:** the history is the change log. Anything a deployer must do is in a `Deploy notes:` footer. Any proposed version bump follows 15 §10.
- [ ] I updated the PRD, README or an agent's README if behaviour, decisions or next steps changed. Comments explain *why*, not *what*.

## 10. Cleanup
- [ ] **Nothing left behind:** no debug code, scratch files, stray containers, throwaway database schemas (`make db-clean`) or background processes.
- [ ] **No dead code:** ruff `ERA` and knip are clean. No TODO without a linked ticket.

## 11. The summary

```
What changed:     <one or two lines on what and why>
Files:            <list, or the diff stat>
Verified by:      <commands run and their results; for UI, the 12 §13 gates and screenshot paths>
Not done or risks: <anything ✗, skipped checks, known issues, follow-ups>
Needs a decision: <scope, design, rule exceptions>
Version:          <suggested bump, if any · Deploy notes, if any>
```
