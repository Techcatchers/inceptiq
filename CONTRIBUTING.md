# Contributing

Thanks for helping. Bug reports, connectors, evals and documentation are all welcome. For anything larger than a fix, please open an issue first, so we agree on the approach before you spend time on it.

## Set up

You need Docker, [uv](https://docs.astral.sh/uv/getting-started/installation/) and Node.js 24. uv installs Python 3.14 itself.

```sh
git clone https://github.com/Techcatchers/inceptiq.git && cd inceptiq
make setup        # Python and web dependencies, and the git hooks
make quickstart   # writes .env and starts everything at http://localhost:3000
make demo         # adds a sample project
```

The API reloads when you change `core/` or `plugins/`, and the web app when you change `web/`. The worker, which runs the agents, doesn't: `docker compose restart worker`. To see each agent run and model call as a timeline, turn on [Traces in `.env`](.env.example). You don't need a model key to work on most of the code: the tests use stand-ins.

## Where things are

| Folder | What it holds |
|---|---|
| `core/` | the API, the worker, the three agents and the rules around them |
| `plugins/` | one package for each connected system |
| `web/` | the Next.js app |
| `sandbox/` | the locked-down container that runs model-written code |
| `evals/` | the tests of the agents, against real models |
| `synthetic/` | the invented company behind the sample project |
| `docs/prd/` | the spec; `docs/adr/` has the decisions and their reasons |
| `infra/`, `deploy/` | Google Cloud Terraform, and the one-server web front door |

`AGENTS.md` lists the ten rules every change keeps, and which guide to read for the area you're changing. Coding agents read the same file, and Claude Code also picks up the subagents, rules and safety hook in `.claude/`.

## Before you open a pull request

```sh
make check          # lint, types, import rules, unit tests: what CI runs first
make test-int       # tests against Postgres and Redis; needs `make up`
make test-contract  # if you changed a plugin
make e2e            # browser tests, if you changed web/; needs `make up`
```

- Fork the repo, and work on a `feature/<slug>` or `bugfix/<slug>` branch.
- **The commits are the change log,** so use [Conventional Commits](https://www.conventionalcommits.org/) and say why in the body: `fix(web): keep the filter in the URL`. Anything a deployer must do goes in a `Deploy notes:` footer. A hook and CI check the subjects.
- Go through [`docs/SELF_REVIEW.md`](docs/SELF_REVIEW.md). It's the list reviewers use.
- **Changing an agent, a prompt or a model** needs its eval run: `make eval AGENT=logiq SUBSET=5`. That calls real models and costs money, so if you can't run it, say so and a maintainer will.

CI has to be green before a merge (a change to the docs alone skips the long checks), and a maintainer reviews every pull request.

## What never goes in

- Names, IDs, data, code or documents from an employer, a client or a real project. Use invented data only, in code, tests and screenshots.
- Keys, tokens, `.env` files, and real people's names or email addresses.
- Code or assets you can't license under Apache-2.0. List every asset in `web/ATTRIBUTIONS.md`.

## Adding a connector

Copy `plugins/jira`, and read [ADR 0001](docs/adr/0001-plugin-sdk-and-registry.md) for the interface. A connector depends only on the plugin SDK, reads and never writes, and ships recorded replies, so its tests need no account. `make test-contract` checks all of that.

## Licence

INCEPTIQ is under the [Apache License 2.0](LICENSE). By contributing, you agree that your contribution is too.
