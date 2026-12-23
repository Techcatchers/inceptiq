<h1 align="center">INCEPTIQ</h1>

<p align="center"><b>Change management for business logic.</b><br>
See what a change to your pricing, commission or planning rules really does, before anyone builds it.</p>

<p align="center">
<a href="https://github.com/Techcatchers/inceptiq/actions/workflows/ci.yml"><img alt="CI" src="https://github.com/Techcatchers/inceptiq/actions/workflows/ci.yml/badge.svg?branch=main"></a>
<a href="https://github.com/Techcatchers/inceptiq/actions/workflows/security.yml"><img alt="Security" src="https://github.com/Techcatchers/inceptiq/actions/workflows/security.yml/badge.svg?branch=main"></a>
<a href="https://scorecard.dev/viewer/?uri=github.com/Techcatchers/inceptiq"><img alt="OpenSSF Scorecard" src="https://img.shields.io/badge/dynamic/json?url=https%3A%2F%2Fapi.scorecard.dev%2Fprojects%2Fgithub.com%2FTechcatchers%2Finceptiq%2F&query=%24.score&label=openssf%20scorecard&color=blue"></a>
<a href="LICENSE"><img alt="Apache 2.0 licence" src="https://img.shields.io/badge/licence-Apache--2.0-blue"></a>
<img alt="Python 3.14" src="https://img.shields.io/badge/python-3.14-3776AB?logo=python&logoColor=white">
<img alt="Node 24" src="https://img.shields.io/badge/node-24-5FA04E?logo=nodedotjs&logoColor=white">
<a href="CONTRIBUTING.md"><img alt="Pull requests welcome" src="https://img.shields.io/badge/PRs-welcome-brightgreen"></a>
</p>

<p align="center">
<a href="#try-it"><b>Try it</b></a> ·
<a href="#what-it-connects-to"><b>Connectors</b></a> ·
<a href="#how-it-works"><b>How it works</b></a> ·
<a href="#test-results"><b>Test results</b></a> ·
<a href="#put-it-on-a-server"><b>Deploy</b></a> ·
<a href="#documentation"><b>Documentation</b></a> ·
<a href="#contributing"><b>Contributing</b></a>
</p>

> [!TIP]
> **See it for yourself:** with Docker running, `make quickstart` starts everything and `make demo` adds a sample project. [Here's how](#try-it).

![Eight example orders, each with today's total, the total after the change, and whether two independent runs agree](docs/images/simulate.png)

<p align="center"><sub>"Apply a 5% loyalty discount to repeat customers, capped at $500 per order". An illustration: the company, the orders and the figures are invented.</sub></p>

## Why

"Pay commission on the amended deal amount" sounds clear. Then Sales, Finance and the comp team each read it differently, the rule turns out to live in a planning model *and* a sync job, and the difference shows up in someone's pay.

## What it does

INCEPTIQ sits between the request and the build. You describe a change in plain words, and it:

1. **Reads the systems you already run:** your code, planning models and databases.
2. **Asks only what it can't find out,** and asks the person who owns the answer.
3. **Shows where the change lands,** down to the function and the formula, with the risk.
4. **Simulates it** on example records, so you see today's result beside the new one.
5. **Turns the approved behaviour into a contract:** decisions, scenarios, checks and sign-offs that developers build against.
6. **Remembers it,** so the next request starts from what was already decided.

It only ever reads from your systems. It never writes to them.

<details>
<summary><b>See where a change lands</b></summary>

![The functions a commission change touches, what each one does, the lines cited, who worked on it, and whether it has tests](docs/images/impact.png)

</details>

## Try it

You need [Docker](https://docs.docker.com/get-docker/) (with 8 GB of memory for it) and Python 3.9 or later, which Macs and most Linux machines have. On Windows, use WSL.

```sh
git clone https://github.com/Techcatchers/inceptiq.git && cd inceptiq
make quickstart
make demo
```

`make quickstart` asks which AI models to use, takes your keys, makes random passwords, and starts everything. The first run takes about ten minutes, mostly downloads. `make demo` adds a sample project: an invented company's people, decisions and sales database.

Then open **http://localhost:3000** and sign in as `admin`, with the password the first command printed (it's also in `.env`). Ask for a change, such as *"Pay commission on the amended deal amount"*, and see what INCEPTIQ makes of it and asks back.

**To see a change simulated,** connect the code or the planning model that holds the rules: a simulation runs your real logic, and the sample has only data. For a quick try, put a copy of [`evals/logiq/fixtures/commission_repo`](evals/logiq/fixtures/commission_repo) (a small, invented commission engine) in a repository of your own, and [connect that](docs/connectors.md).

**Model keys.** Everything but the AI steps works without one.

| Choice | You need |
|---|---|
| Claude and Gemini (recommended) | an [Anthropic key](https://console.anthropic.com/settings/keys) and a [Gemini key](https://aistudio.google.com/apikey) |
| Gemini alone | a [Gemini key](https://aistudio.google.com/apikey) |
| Google Cloud | a project with Vertex AI, and `gcloud` signed in |

A simulation costs roughly $1 in model use with the recommended setup. Our [test results](#test-results) were measured with Claude and Gemini on Google Cloud; Gemini alone hasn't been measured yet.

`docker compose down` stops it and keeps your data. Add `-v` to delete the data too.

## What it connects to

Databases (Postgres, MySQL, SQLite, BigQuery), Azure DevOps Repos, GitHub, Jira and Anaplan. [The connector guide](docs/connectors.md) has the steps for each. Anything else is a small Python package: [add a connector](CONTRIBUTING.md#adding-a-connector).

## How it works

![You ask for a change. LOGIQ reads your systems, finds the logic and asks what it can't find out. PROTOLAB simulates today's result beside the new one: two programs, written apart, run in a locked sandbox and are compared. PACTIQ gets it agreed in a contract, with its risk and sign-offs. Developers build to it, and what was decided is remembered for next time](docs/images/how-it-works.svg)

**No AI model ever states a figure.** Models write small programs from the sources they cite, a locked-down sandbox runs them, and code compares the results. Two models work independently, and a third, which can't tell whose work is whose, judges the differences. When they disagree on something that matters, you're asked.

Every step is recorded: who asked, who answered, what was decided, and on what evidence.

It's built with FastAPI, Postgres, Redis, Google ADK, LiteLLM and Next.js. [The architecture](docs/prd/06-architecture.md) has the detail.

## Test results

| **97%** | **78%** | **94%** | **$1** |
|:---:|:---:|:---:|:---:|
| of the gaps in a request found, in each of three runs over 24 cases | of the files a real fix changed, found from 10 ERPNext issues (plain text search: 65%) | agreement between the two simulations in the worst of 12 cases | in model use for a simulation, roughly |

<sub>Measured in November 2026 with Claude and Gemini on Google Cloud, on small sets of cases we put together.</sub>

**What it still misses:** when a request is wrong about how things work today, INCEPTIQ catches it in 5 of our 6 cases, short of the 90% we aim for. Every result is in [LOGIQ's](core/agents/logiq/README.md#eval-results) and [PROTOLAB's](core/agents/protolab/README.md#eval-results) notes, and [how we test](docs/prd/08-evals.md) has the method.

## Put it on a server

One Linux server, one domain, automatic HTTPS:

```sh
python3 scripts/setup_env.py --domain iq.example.com
docker compose -f docker-compose.prod.yml up -d --build --wait
```

[The deployment guide](docs/deployment.md) covers people, backups, updates and what to know before you rely on it.

## Status

INCEPTIQ is **pre-1.0**. It works end to end, and interfaces and data formats can still change between versions. The [commit history](https://github.com/Techcatchers/inceptiq/commits/main) is the change log, and a commit you need to act on says so under `Deploy notes:`.

**Planned, not built yet:**
- replaying past records, to prove that the simulation of today's logic is right;
- attaching the contract's checks to the Jira ticket and the pull request;
- watching the results after a change goes live;
- tuning the risk levels from what happened after release.

**Your model provider receives parts of what you connect,** such as code and formulas, but never database rows: [what is sent](docs/deployment.md#before-you-rely-on-it).

## Documentation

| | |
|---|---|
| [Connect your systems](docs/connectors.md) | Each connector's steps, and the access it needs |
| [Run it on a server](docs/deployment.md) | Settings, people, backups, updates, and what to know first |
| [The specification](docs/prd/README.md) | What it does and why, the architecture and the guidelines |
| [The decisions](docs/adr/README.md) | 19 records: each choice, what was rejected and what followed |
| [AGENTS.md](AGENTS.md) | The rules people and coding agents work by |

## Contributing

Issues and pull requests are welcome: [fork the repo](https://github.com/Techcatchers/inceptiq/fork) and start with [CONTRIBUTING.md](CONTRIBUTING.md). Questions and ideas go in [Discussions](https://github.com/Techcatchers/inceptiq/discussions). Taking part means following the [code of conduct](CODE_OF_CONDUCT.md). To report a security problem, follow [SECURITY.md](SECURITY.md) instead of opening an issue.

If INCEPTIQ is useful to you, a ⭐ helps other people find it.

## Licence

[Apache License 2.0](LICENSE). Copyright 2026 Rishabh Agrawal.
