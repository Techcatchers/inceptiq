<h1 align="center">INCEPTIQ</h1>

<p align="center"><b>One rule book for all your business logic.</b><br>
It brings the rules in your connected systems together. Simulate any change, see what it touches and what it risks,<br>
and get it signed before anyone builds it.</p>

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
<a href="#how-it-works"><b>How it works</b></a> ·
<a href="#try-it"><b>Try it</b></a> ·
<a href="#what-it-connects-to"><b>Connectors</b></a> ·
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

A business rule rarely lives in one place. Part of it is in a planning model, part in the code, part in a database, and the reason behind it is in someone's head.

So *"pay commission on the amended deal amount"* sounds clear, until Sales, Finance and the comp team each read it differently. Nobody is sure who has to approve it, and the difference shows up in someone's pay.

Then people move on. Someone works out a rule in March and leaves. In October a colleague needs the same change, and starts again from nothing.

INCEPTIQ brings those rules together, gets each department's answer and signature on a change before it's built, and keeps the whole story for whoever comes next.

## How it works

![Eight steps, fed by your systems as one knowledge graph and every decision so far. Ask for a change in plain words. LOGIQ clarifies it: finds the rules, then asks what only people know. PROTOLAB simulates today beside after. The business decides, or adds a case or changes a rule and goes round again. Each department involved signs PACTIQ's contract. Developers build it. The contract's checks run on what was built. The next change starts from what was decided](docs/images/how-it-works.svg)

1. **Ask.** Describe the change in plain words. You don't need to know which system holds the rule.
2. **Clarify.** LOGIQ reads your systems, shows what the change touches, down to the function and the formula, and asks people only what it can't find out.
3. **Simulate.** PROTOLAB shows today's result beside the new one, on everyday records and the edge cases it found.
4. **Decide.** Approve the behaviour, add a case of your own, or change an answer. Then it goes round again: more questions if they're needed, and a new simulation.
5. **Sign.** PACTIQ turns the approved behaviour into a contract: the decisions, the scenarios, the risk and the checks. Every department involved signs it.
6. **Build.** Developers make the change in your own systems. INCEPTIQ only ever reads from them.
7. **Check.** The new code or planning model is tested against the contract, so you know that what was built is what was signed.
8. **Learn.** Every question, answer and signature is kept, with who and when. A later request reuses those decisions, and is checked against the contracts already signed.

It's built with FastAPI, Postgres, Redis, Google ADK, LiteLLM and Next.js. [The architecture](docs/prd/06-architecture.md) has the detail.

<details>
<summary><b>See where a change lands</b></summary>

![The functions a commission change touches, what each one does, the lines cited, who worked on it, and whether it has tests](docs/images/impact.png)

</details>

### How a simulation is checked

**No AI model ever states a figure.** A simulation is deterministic: every number comes from running code, and the same program gives the same result for the same record and date. So a rule like *"pay double commission on the 25th"* can be tried on any date you pick.

No model marks its own work, either:

![Model 1 writes the frame, its cases and a program. Model 2, given the frame, adds its own edge cases and its own program. The sandbox runs both programs on every case, with no network. A third model judges both blind, twice, with the order swapped. Code picks the better one, or asks you when it's close](docs/images/how-a-simulation-is-checked.svg)

1. **Two models work apart.** The first writes the frame: what a record holds, the rules with their sources, and the first cases. The second adds edge cases of its own. Then each writes its own program for how things work today and after the change, without seeing the other's.
2. **Every case runs through both programs,** in a locked-down sandbox with no network. Code checks each program and marks every result where the two differ.
3. **A third model judges them blind.** It isn't told which model wrote which, or shown their code. It judges twice, with the order swapped, so coming first is no advantage.
4. **It scores fixed categories, from 0 to 4:** faithful to the request and its sources, uses the decided rules, handles the edge cases, explains itself clearly, and suggests the right change.
5. **Code picks the winner** on the first three. If the results differ in a way that matters and the scores are close, it doesn't guess: you're asked.

We test the judge too. On 29 pairs of programs where we know the right answer, it judged the logic correctly 97% to 100% of the time, over three runs.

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

Databases (Postgres, MySQL, SQLite, BigQuery), Azure DevOps Repos, GitHub, Jira and Anaplan. A CRM or an ERP connects through its database or its code. [The connector guide](docs/connectors.md) has the steps for each. Anything else is a small Python package: [add a connector](CONTRIBUTING.md#adding-a-connector).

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
| [The decisions](docs/adr/README.md) | 20 records: each choice, what was rejected and what followed |
| [AGENTS.md](AGENTS.md) | The rules people and coding agents work by |

## Contributing

Issues and pull requests are welcome: [fork the repo](https://github.com/Techcatchers/inceptiq/fork) and start with [CONTRIBUTING.md](CONTRIBUTING.md). Questions and ideas go in [Discussions](https://github.com/Techcatchers/inceptiq/discussions). Taking part means following the [code of conduct](CODE_OF_CONDUCT.md). To report a security problem, follow [SECURITY.md](SECURITY.md) instead of opening an issue.

If INCEPTIQ is useful to you, a ⭐ helps other people find it.

## Licence

[Apache License 2.0](LICENSE). Copyright 2026 Rishabh Agrawal.
