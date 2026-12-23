# AGENTS.md: rules for people and coding agents

INCEPTIQ is change management for business logic. Its full spec is in `docs/prd/` (start at its README), and its decisions are in `docs/adr/`. When a guideline document and this file disagree, the guideline document wins.

## Read before changing code
| Area | Read |
|---|---|
| Frontend (`web/`) | `docs/prd/12-frontend-guidelines.md` |
| Backend (`core/`, `plugins/`) | `docs/prd/13-backend-guidelines.md` |
| Agents (`core/agents/`, prompts, models) | `docs/prd/14-agent-engineering-guidelines.md` |
| Logging and debugging | `docs/prd/16-logging-and-debugging.md` |
| Integrations and plugins | `docs/prd/04-integrations.md` |
| Design system and product facts | `DESIGN.md` · `PRODUCT.md` |
| Setup, CI and versions | `docs/prd/15-setup-and-ci.md` |
| **Before a pull request** | `docs/SELF_REVIEW.md` |

## Ten rules
1. **Zero direct dependencies in domain code.** Every library sits behind its facade (`core/llm`, `core/db`, `core/http`, `web/lib/*`, `web/ui/*`), and the import contracts enforce it.
2. **Every model goes through LiteLLM by alias** (`config/models*.yaml`). No provider model IDs anywhere else.
3. **LLMs never state a figure.** Every result comes from code: our engine, risk and routing, or model-written code run in the sandbox from cited sources (ADR 0012). A model may write inputs (cited parameters, generated records), never results.
4. **Files stay at 400 lines or fewer** (components and Python modules). Split before you hit the limit.
5. **Big UI changes need an approved design first.** Use the design-system tokens only, and list every asset in `web/ATTRIBUTIONS.md`.
6. **Logs use the structured schema** with registered events. No `print` or `console`. Never log secrets or personal data.
7. **No silent fallbacks.** Bad config fails at boot.
8. **Tests ship with the code.** Agent changes ship with their eval set (14 §6).
9. **Vendor names belong only in `plugins/`.** Never in `core/` code, prompts or tests.
10. **Leave it tidy.** `make check` must be green and `docs/SELF_REVIEW.md` gone through before a pull request. Mocks, screenshots, reports and run outputs stay out of the repo.

## Git
The details are in `docs/prd/15-setup-and-ci.md` §10.
- **Never push to `main`.** Work on a `feature/<slug>` or `bugfix/<slug>` branch and open a pull request. A maintainer merges it, with a merge commit.
- **The commits are the change log:** Conventional Commits that say why, and a `Deploy notes:` footer for anything a deployer must do. There's no changelog file.
- **A pull request is ready only when its CI is green.**

## Working rules for coding agents
- **Never commit, tag or push without the user's approval.** Propose the message and scope, then wait.
- **No AI attribution** in commits or pull requests: no `Co-Authored-By`, "Generated with" line or session link.
- **Never delete a branch,** local or remote, and no bare `git stash`: use `git stash push -m "<topic>"`.
- **After committing, check `git log -1`:** a hook can refuse a commit quietly.
- **Every subagent names its model:** `opus` at most, `sonnet` for routine work.
- **Invented data only:** no customer, employer or real person in code, tests, prompts or docs. Use `example.com` hosts and made-up names.
- **Destructive commands ask first.** A hook asks before force pushes, hard resets, recursive deletes outside the project, `terraform destroy`, and dropping a table or a volume. Don't work around it.

## Docs that must stay true
Update these in the change that makes them wrong: `README.md`, the guides in `docs/`, the README of the package you touched, `docs/prd/` and `docs/adr/` when a rule or a decision changes, and `PRODUCT.md` and `DESIGN.md`.

## Commands
`make quickstart` · `make demo` · `make setup` · `make check` · `make fmt` · `make test-int` · `make test-contract` · `make e2e` · `make eval AGENT=logiq SUBSET=5` · `make audit` · `make images scan` · `make tidy` · `make logs CR=CR-1042` · `make tf-validate`
