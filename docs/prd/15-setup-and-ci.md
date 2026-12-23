# 15 · Setup, CI and versioning

How the repo is put together, the checks every change passes, and how versions move. To run INCEPTIQ, start with the [README](../../README.md); to put it on a server, read [the deployment guide](../deployment.md).

## 1. Get it running

`make setup` installs the Python and web dependencies and the git hooks. `make quickstart` writes the settings file and starts the local stack. **The lockfiles (`uv.lock`, `web/package-lock.json`) are the pins:** commit them with any dependency change.

## 2. Tooling

| Concern | Python | Web |
|---|---|---|
| Format | ruff format | Prettier (`prettier-plugin-tailwindcss`) |
| Lint | ruff, with the curated rule set in `pyproject.toml` (security, async, timezone, complexity caps, no `print`) | ESLint flat config: Next core-web-vitals, typescript-eslint strict-type-checked, the facade `no-restricted-imports`, `no-console` |
| Types | pyright: strict on `core`, standard elsewhere | TypeScript with `strict`, `noUncheckedIndexedAccess`, `noUnusedLocals` and `noUnusedParameters` |
| Architecture | import-linter (13 §5) | ESLint facade rules (12 §7) |
| File length | `scripts/check_py_module_length.py` (400) | ESLint `max-lines` (400) |
| Tests | pytest with the anyio plugin, coverage gates, hypothesis, pytest-recording, time-machine | Vitest with coverage thresholds, Testing Library, MSW; Playwright with axe |
| Hygiene | ruff `ERA` (commented-out code) | knip (unused files, exports, dependencies) |
| Secrets | gitleaks and `detect-private-key` in the hooks | the same |

## 3. Editor

`.vscode/` makes VS Code show what CI shows: the same ruff, Pylance, ESLint and TypeScript configs, formatting on save, and launch configs for the API, the worker, the current test file and the web app. Its unwanted extensions (black, isort, flake8, pylint, mypy) would flag what CI accepts.

## 4. Git hooks

The config is `.pre-commit-config.yaml`.
- **On commit:** whitespace, YAML, TOML and JSON checks, the large-file guard, gitleaks, ruff, pyright, the import contracts, module length, ESLint, Prettier and `tsc`.
- **On the commit message:** the subject is a Conventional Commit (§10).
- **On push:** `make test-unit`.
- **Your own private names, optional:** put names that must never be published, one a line, in `.git/info/vendor-denylist`. A commit that adds a file holding one is refused. Git never commits that file, so the list stays on your machine, and CI can't check it.

CI runs the other checks too, so `--no-verify` only moves the failure. Hook revisions change only through `pre-commit autoupdate`, in their own PR.

## 5. Instructions for coding agents

`AGENTS.md` holds the ten rules, for people and for coding agents. `CLAUDE.md` imports it and adds the workflow. `.claude/` is committed:

- **`rules/`** are short rules by path. PRD 12, 13, 14 and 16 hold the detail, so there's one source per fact.
- **`agents/`** are six subagents: `architect`, `designer`, `ui-dev`, `backend-dev`, `qa-tester` and a read-only `code-reviewer`. Each starts with an empty context, so the main session builds and tests most changes itself, and a subagent is for a review with fresh eyes, a decision or design that comes before the code, or work that splits cleanly.
- **`settings.json`** allows the checks, asks before commits, pushes and dependency changes, and denies `.env` files, force pushes and pushes to `main`.
- **`hooks/guard.py`** asks before a destructive command, and refuses to delete the home directory or write to a disk.

## 6. CI (GitHub Actions)

**`.github/workflows/ci.yml`,** on every pull request and on `main`, and weekly:

| Job | What it runs |
|---|---|
| `changes` | Whether only the docs changed (`scripts/docs_only.py`). If so, every job below `workflows` is skipped, and a skipped job counts as passed |
| `commits` | Pull requests only: every subject is a Conventional Commit (§10) |
| `workflows` | actionlint and zizmor over the workflows themselves |
| `python` | ruff, format check, pyright, import contracts, module length, unit tests with coverage, the critical-coverage gate |
| `python-integration` | Postgres with pgvector, Redis and a storage emulator: integration tests, then plugin contract tests |
| `web` | `npm run check`, then `npm run build` |
| `openapi-drift` | Regenerates the TypeScript API types and fails on any difference |
| `terraform` | `fmt -check`, `init -backend=false`, `validate` |
| `images` | `make images`, then `make scan`: Trivy, where a fixable high or critical vulnerability fails |
| `quickstart` | The README's own steps on a fresh clone, through to the sample project |
| `production` | Builds and starts `docker-compose.prod.yml`, then signs in through it |

**`.github/workflows/security.yml`,** on the same events: CodeQL over the Python, the TypeScript and the workflows; a review of new dependencies; `make audit` over the locked ones; and gitleaks over every commit. **`scorecard.yml`** publishes the OpenSSF Scorecard for `main`.

**A known vulnerability that can't be fixed yet** goes in `security/audit-accepted.txt`, with why and until when. Anything not listed there fails `make audit` or `make scan`.

Actions are pinned by commit, and Dependabot moves the pins a week after each release. No job needs a secret, so a fork's pull request runs all of them. Tests that call a real model or vendor are skipped unless their variables are set.

## 7. Evals

- **`evals/harness.py`** wraps ADK's evaluator, registers the custom metrics and writes the result rows (08 §3).
- **`evals/_smoke/`** is a dummy agent with one case and one metric: `make eval AGENT=_smoke` checks the harness.
- **`evals/datasets/`** holds the versioned rows. A sealed answer key is never committed.

## 8. The local stack, a server and Google Cloud

| File | What it holds |
|---|---|
| `docker-compose.yml` | The local stack (`make up`): Postgres, Redis, the storage emulator, the API, the worker, the sandbox and the web app. The API and worker reload from `core/` and `plugins/`. Every port is open to your machine only. |
| `docker-compose.prod.yml` | One server: built images, automatic HTTPS, and nothing published but ports 80 and 443. See [the deployment guide](../deployment.md). |
| `docker/api.Dockerfile` | One image for the API, the worker and jobs; each overrides the command |
| `web/Dockerfile` | The dev server, the static export, and the production site |
| `.dockerignore` | Keeps `evals/datasets` and `.env` out of every image |
| `infra/terraform/gcp/` | Google Cloud: Cloud SQL, Cloud Run, Memorystore, Cloud Storage. Validated in CI, but not yet applied from this repo: read its README first. |

`terraform apply` is always run by a person. `.env.example` documents every setting, and a real `.env` is never committed.

## 9. Done means

- [ ] `make check` is green, and so is CI.
- [ ] Tests ship with the change, and an agent change ships with its eval (14 §6).
- [ ] Every commit is a Conventional Commit that says why (§10).
- [ ] `docs/SELF_REVIEW.md` has been gone through.

## 10. Versions and commits

- **Semantic Versioning 2.0.0 for the product,** progressing like this:

  | Stage | Versions | Python (PEP 440) |
  |---|---|---|
  | **dev** | `0.MINOR.PATCH-dev.N` | `0.1.0.dev1` |
  | **beta** | `1.0.0-beta.N` | `1.0.0b1` |
  | **rc** | `1.0.0-rc.N` | `1.0.0rc1` |
  | **release** | `1.0.0` | `1.0.0` |

  Dev stays on `0.x` because pre-release labels sort alphabetically (`dev` would come after `beta`).
- **During dev,** bump **MINOR** for features and anything that breaks a contract (API, schema, plugin SDK), and **PATCH** for fixes. From beta onward, normal Semantic Versioning rules apply.
- **One product version** covers `core/`, `web/` and the agents. Set it in `web/package.json`, and in the root and `core` `pyproject.toml` files using the Python spelling.
- **Separately versioned:** `inceptiq-sdk` and each plugin.
- **Tags:** `v<version>`, annotated.

**The git history is the change log.** There's no changelog file, so the commit messages must read well on their own.

- **Conventional Commits:** `type(scope): summary`, with `feat`, `fix`, `docs`, `style`, `refactor`, `test`, `perf`, `build`, `ci`, `chore` or `revert`, and `!` for a breaking change. The body says *why*.
- **Anything a deployer must do** (a migration by hand, a new setting) goes in a `Deploy notes:` footer of the commit that needs it.
- **A release's notes** come from the history, `git log --no-merges --format='- %s' v<last>..HEAD`, grouped by type, in the tag's message and the GitHub release.
- **Enforced twice:** the `commit-msg` hook refuses a commit whose subject isn't a Conventional Commit, and the CI job `commits` fails a pull request that has one.
