# 06 · Architecture

**Diagrams:**
- [`diagrams/architecture-high-level.svg`](diagrams/architecture-high-level.svg): people, INCEPTIQ, the connected systems and the platform;
- [`diagrams/architecture-low-level.svg`](diagrams/architecture-low-level.svg): the components, the facades, the request → event → job → LOGIQ → PROTOLAB's two runs → PACTIQ's contract flow, and the main tables.

Both also come as PNG.

## 1. Repository layout

The repo is a monorepo. `core/` holds everything the base platform needs, and nothing vendor-specific.

```
inceptiq/
  core/                         # base platform (Python package: inceptiq-core)
    api/                        # FastAPI app and every router: profile, integrations, crs, questions, approvals, store, knowledge
      auth/                     # built-in env auth and custom vendor auth
    db/                         # SQLAlchemy models, Alembic migrations, every repository (repos/), pgvector setup, seed
    cr/                         # the CR loop (ADR 0004): intake (the understand stage), answers, the read models for each tab
    lifecycle/                  # state machine, events, fingerprint: pure. Time limits come later, as scheduled jobs on core/queue
    engine/                     # deterministic rule and payout engine (integer cents, half-up per step)
    risk/                       # rubric, floors, policy, RACI routing
    knowledge/                  # ledger services, graph queries, OKF renderer, retrieval
    agents/                     # ADK agents: LOGIQ, PROTOLAB, PACTIQ, and the tool facade
    integrations/
      sdk/                      # inceptiq-sdk: interfaces, record types, manifest schema, testkit
      registry.py               # entry-point discovery, catalog sync, enable per project
    settings.py                 # pydantic-settings; fails at boot on bad config
    logging.py · http.py · tracing.py · cache.py   # the facades (13 §3)
    redis.py · queue.py · workspace.py · indexer.py · codetext.py   # more facades: Redis, saq, git, the code indexer, the clone's text index (ADR 0004, 0005)
    blobs.py · index_store.py   # object storage, and the code index per commit in it through the worker's cache (ADR 0018)
    tests/
  plugins/                      # each one is its own package: own pyproject, own tests, depends on the SDK only
    github/ jira/ hubspot/ m365/ anaplan/ anaplan_cua/ oracle_fusion/ database/
  sandbox/                      # the no-egress service that runs PROTOLAB's model-written code, standard library only, own Dockerfile (ADR 0012 §2)
  web/                          # Next.js app (12)
  evals/                        # ADK eval sets, custom metrics, datasets (pointers), baselines (08)
  synthetic/                    # generator, schemas, the demo business database (erp_db.py, ADR 0013), reset scripts (07)
  infra/                        # GCP provisioning (Terraform), Cloud Run service definitions
  docs/                         # prd/ (this spec), adr/, SELF_REVIEW.md
  .claude/                      # agents/, hooks/, rules/, settings.json · CLAUDE.md · AGENTS.md · DESIGN.md · PRODUCT.md at the root
  docker-compose.yml            # local stack (§6)
  .pre-commit-config.yaml · pyproject.toml (uv workspace) · .github/workflows/ci.yml
```

**Dependency direction:**

| Package | May import |
|---|---|
| `web` | The `core/api` HTTP API only |
| `core/api` | Services in `core/*` |
| `core/cr` | `core/agents`, `core/lifecycle`, `core/risk`, `core/knowledge`, `core/engine`. Those three domain packages never import each other, so the loop that needs them all sits above (ADR 0004). |
| Those services | `core/db` repositories |
| `core/agents` | Tools via the facade only |
| `plugins/*` | `inceptiq-sdk` only |

`core/` never imports a plugin. Import-linter rules in CI enforce this (13 §5).

### 1.1 Facades: zero direct dependencies in domain code

**Domain code** (lifecycle, engine, risk, knowledge, the agents' logic, plugins' mapping logic) **imports no third-party library directly.** Every external library or service sits behind one facade module, so swapping a tool changes that one module and nothing else.

**Allowed everywhere** (these are the foundation, not tools):
- the Python standard library;
- `pydantic` (contracts);
- in `web/`, React and Next.js themselves.

| Facade | Wraps today | Could swap to |
|---|---|---|
| `core/llm` | **LiteLLM** (the Router, in process): every chat model, Claude and Gemini, plus embeddings | Any provider LiteLLM supports, by config only |
| `core/agents/runtime` | **Google ADK**: the only package that imports `google.adk`. Agents are declared as our own `AgentSpec`, and the adapter builds the ADK objects. | Another agent framework, with only the adapter changing |
| `core/db` | SQLAlchemy 2 (async), psycopg 3, Alembic, pgvector | Another Postgres driver or ORM |
| `core/http` | httpx, plus tenacity for retries | Any HTTP client |
| `core/logging`, `core/tracing` | structlog; OpenTelemetry | Any logger or exporter |
| `core/queue` | **saq on Redis**: all background work, with timers as scheduled jobs (ADR 0002) | Another queue or scheduler |
| `core/redis` | redis-py: the queue's connection today, the cache's later | Any Redis-compatible store |
| `core/blobs`, `core/secrets` | Cloud Storage, honouring `STORAGE_EMULATOR_HOST` (ADR 0018); Secret Manager and KMS | S3, Vault and so on |
| `core/index_store` | The code index's layout in the bucket (`text.db` per repo, commit and indexer) and the worker's cache of it (ADR 0018) | Another object layout |
| `core/search` | pgvector plus Postgres full-text search | Another vector store |
| `core/indexer` | The CodeGraph CLI (v1.2.0, provisional), and its SQLite file read directly; it returns our own node and edge records (ADR 0005) | tree-sitter, if CodeGraph does not win caller and callee recall on the E4 set |
| `core/codetext` | SQLite FTS5 from the standard library: BM25 over each clone's file and function text | Postgres full-text search, or identifier bags with no stored source |
| `core/workspace` | git: a fresh blobless clone per sync in a temporary directory, removed on every exit (ADR 0018 phase 2) | The tarball API at a SHA |
| `core/sandbox` | The `sandbox` service over `core/http` (`IQ_SANDBOX_URL`): checks model-written code's AST, sends it to run, and validates the untrusted result (ADR 0012 §2). Imported only by `core/cr`'s prototype, rederive and guess pricing. | Cloud Run with gVisor; WASM |
| `inceptiq_sdk.http` | httpx plus tenacity, for plugins | Any HTTP client |
| `inceptiq_sdk.sql` | SQLAlchemy Core, for plugins: open, reflect, and run code-built reads; it names no engine, and the drivers (psycopg, PyMySQL, `sqlite3`) are the database plugin's declared dependencies, loaded from the URL (ADR 0013 §1) | Another SQL toolkit |
| `core/cache` | An in-process TTL cache (`cachetools`) | Redis, through `core/redis` |
| `core/api` | FastAPI: the only place it's imported | Another ASGI framework |
| `web/lib/*`, `web/ui/*` | TanStack Query, zod, HeroUI v3 and React Aria, date-fns, Recharts | Any of them, with only the wrapper changing |

**How it's enforced:**
- Backend: import-linter's "forbidden import" contracts (13 §5).
- Frontend: ESLint's `no-restricted-imports` (12 §7).

A PR that imports a wrapped library outside its facade fails CI.

## 2. Agents on Google ADK

**Version:** ADK Python, Apache-2.0, **pinned at v2.14.0**. The docs are at adk.dev.

| Agent | Built from | Tools |
|---|---|---|
| **LOGIQ** | Clarifier, a per-system Explorer, Impact mapper. **As built (ADR 0007):** the Clarifier and one Explorer, both on `workhorse` with no tools; code finds the change and maps the impact (ADR 0005 §4), and the Explorer reads the chosen functions' source and raises the questions the code reveals. **A Suggester (ADR 0009)** on `everyday`, with no tools, writes Home's starter suggestions from a digest of the project's graph after a sync. | Plugin verbs (auto-wrapped), graph queries, glossary and decision lookups, engine "readings" |
| **PROTOLAB** | Scenario drafter, Simulator, Reviewer, Configuration drafter. **As decided (ADR 0012 §3):** one Frame call on `workhorse` (record schema, outputs, cited params, scenarios, generated records, statement), then, **since PROTOLAB 0.6.0 (§12, 22 Nov), two generators** (`workhorse`, `crosscheck`), each with its own cases and Logic and its configuration draft, and an `evaluator` scoring them per section on a strict schema; code picks per system, and a close call is asked of the business; no tools | None: it writes code and inputs, and the sandbox runs them (`core/sandbox`); code checks the cites, the AST, the boundaries and the exercise claims, and picks a run per system |
| **PACTIQ** (the contract agent) | Contract builder, Conformance writer, Risk rater, Sign-off router, Monitor writer, Learnings writer. **As decided (ADR 0012):** code, with no model call: the contract is built at the owner's approval, conformance compares each system's as-is with the signed to-be, and the close step runs no model | Contract assembly (approved behaviour, decisions, scenarios, configuration drafts), per-system conformance checks, the risk rubric and policy (code), sandbox Jira and GitHub writeback, the OKF renderer, the Contract screen API |

**Design rules:**

1. **The lifecycle lives in the ledger, not in agent sessions.**
   - Each ADK run is short and handles one stage, triggered by a queued job: an event, or a scheduled job for a timer.
   - ADK's tool confirmation is experimental and documented as unsupported on both persistent session services. `LongRunningFunctionTool` ends the run and resumes when the response arrives.
   - Sessions are therefore throwaway, and `DatabaseSessionService` on Cloud SQL is used only for debugging.
2. **Tools with side effects are idempotent.** ADK resume runs tools "at least once", so each one uses an idempotency key derived from the CR and the step.
3. **Structured output only.** Every agent returns a pydantic schema, which is validated before anything is stored. A validation failure retries once, then becomes a *finding*, not a crash.
4. **LLMs never state a figure.** Every result comes from code: the engine, risk scoring and routing, which agents call as tools, or model-written code run in the sandbox from cited sources (ADR 0012). A model may write inputs (cited parameters, generated records), never results.
5. **Guardrails as callbacks:**
   - `before_tool_callback` blocks writes outside the scopes granted and enforces the per-run token cap;
   - `after_model_callback` validates the schema and strips PII.
6. **Built-in Google tools** (Search, Code Execution) allow only one per agent and mostly can't sit in sub-agents. Where needed, wrap one in a small Gemini sub-agent behind `AgentTool`.
7. **Tracing** is ours, not ADK's (16 §6, [ADR 0020](../adr/0020-tracing.md)): a job, its agent runs and their model calls are one trace, and each `agent_run` row stores its `trace_id`. ADK's own spans can quote a prompt, so they go nowhere.

**Models.** Every model goes through **LiteLLM** (`core/llm`):
- Agents and code ask for a **model alias**, never a provider model ID.
- The aliases map to LiteLLM model strings in a single config file, `config/models.yaml`, which is loaded into an in-process LiteLLM `Router`. The Router also handles retries, timeouts, explicit fallbacks and budgets.
- ADK agents receive models as `LiteLlm` objects built by the facade (`core/agents/runtime`), Gemini included. That gives one path for every provider.

| Alias | Used for | Model today (IDs in `config/models.yaml`) |
|---|---|---|
| `workhorse` | LOGIQ extraction, PROTOLAB drafting, PACTIQ's contract builder, the main coding agent | Claude Opus 5.5 at its default effort, `medium` (a `frontier` alias at a higher effort was removed on 26 Nov, unused; it returns when an agent needs it) |
| `everyday` | Views, outputs, routine sub-agents | Claude Sonnet 5.5 |
| `crosscheck` | PROTOLAB's generator 2 (§12, since 0.6.0): Run 2 and its own cases (ADR 0012) | Gemini 4 Neon |
| `evaluator` (ADR 0012 §12.3) | Scores PROTOLAB's two runs per section, blind; never writes code or a figure | Gemini 4 Hydrogen (chosen by the 21 Nov Evaluation eval over Gemini 3.5 Flash and Claude Sonnet 5.5) |
| `fast` | ADK user simulator, LLM judges, bulk drafts | Gemini 3.5 Flash |
| `embed` | Embeddings | `gemini-embedding-2` (3,072 dimensions) through LiteLLM's embedding API |

**Changing a model means editing `config/models.yaml`,** and that change must pass the evals of the agents that use it before it merges (14 §5).

**`IQ_MODELS` picks the file.** Every file defines the same aliases, so no code knows which is in use:

| `IQ_MODELS` | File | Paid through |
|---|---|---|
| unset | `config/models.yaml` | An Anthropic and a Gemini API key |
| `gemini` | `config/models.gemini.yaml` | A Gemini API key alone |
| `vertex` | `config/models.vertex.yaml` | Vertex AI, `global`: Claude and Gemini on Google Cloud |

**Pin LiteLLM.** Versions 1.82.7 and 1.82.8 on PyPI contained malicious code (March 2026).

**ADK's user simulator** defaults to `gemini-flash-latest`. Set its model through the harness config in `evals/harness.py` to the `fast` alias. If ADK can't take a LiteLLM model there, `evals/` is the one place a direct Gemini model string is allowed, and it's documented in the harness.

## 3. Request flow

```
Home composer / Jira webhook ──► core/api ──► lifecycle (event: received)
                                                │
                       Redis queue (saq)   ◄────┘
                                │
                     Cloud Run worker ──► ADK agent run (one stage)
                                │             │ tools
                                │             ├─► plugin verbs (registry) ─► external systems / UI automation
                                │             ├─► engine, risk, knowledge (code)
                                │             └─► writes: facts, questions, decisions (ledger)
                                ▼
                      event appended ──► the web polls the CR ──► scheduled jobs (time limits)
```

**As built so far (ADR 0004):** `core/cr` appends the event and enqueues the stage, and the worker runs `core/cr/intake` (LOGIQ's Clarifier, then the engine, routing and risk in code). The web polls the CR while a stage runs; SSE and the scheduled time limits come with the later stages.

## 4. GCP

| Need | Choice | Note |
|---|---|---|
| API and agents | Cloud Run: an `api` service and a `worker` service | ADK pinned. Sessions in Cloud SQL. |
| All background work: events, timers, escalations, syncs | **Redis (saq)** on Memorystore, consumed by the `worker` (ADR 0002) | Reached by Direct VPC egress. The worker keeps 1 instance with CPU always allocated, because it polls. Timers are scheduled jobs, so no agent session is held open. |
| Code checkouts and indexing | **No clone and no source on the api or the worker** (ADR 0005 §8, the deploy target). Ephemeral, sandboxed Cloud Run Jobs clone to their own temporary disk, index, and exit. The per-repo text index and git bundle go to a per-org Cloud Storage prefix with CMEK and a TTL; the worker reads the text index into memory at query time. **Phase 1 is built (ADR 0018):** `text.db` per repo, commit and indexer in the `code-index` bucket (30-day lifecycle, no soft delete), read through the worker's cache. **Phase 2 is built (ADR 0018):** no clone is kept on the worker (a fresh blobless clone per changed-commit sync, in a temporary directory removed on every exit), the per-org key and CMEK (one Cloud KMS key per deployment), and a reader cache with a 30-minute idle limit; the git bundle is rejected on measurement, and the ephemeral job runner is phase 3 (`IQ_INDEX_RUNNER`, `job` refused at boot). | A temporary clone per sync in the worker's `/tmp`; `fake-gcs` holds the index. |
| Periodic refresh | Cloud Scheduler triggering Cloud Run jobs | Nightly snapshots |
| Ledger, graph, vectors, full-text search | **Cloud SQL for PostgreSQL** with pgvector | One database. Recursive SQL is enough at 1–5M edges. |
| Graph at very large scale (roadmap) | Spanner Graph, Enterprise edition | Only if Postgres is outgrown |
| Raw snapshots | Cloud Storage with object versioning | The hash is the source version |
| Knowledge docs | A Git repo holding the OKF bundle, indexed into Postgres | Review by PR |
| Models and embeddings | Vertex AI, `global`: Claude and Gemini (`IQ_MODELS=vertex`) | See §2 |
| Database connector | The `database` plugin, in the worker (ADR 0013): no service of its own | A public host must allow our egress IP: a **static Cloud NAT address** (a Terraform runtime TODO). Private connectivity (VPN, peering) is a production item. |
| Code sandbox (ADR 0012 §2) | A Cloud Run `sandbox` service with internal ingress and VPC egress to a subnet with no NAT | No secret, no route out; gVisor adds a layer |
| Secrets | Secret Manager and Cloud KMS | OAuth refresh tokens, encrypted per org |
| Evals and telemetry | BigQuery and Looker Studio | Scoreboard and trends |
| Web | Next.js **static export** on Cloud Storage, served by **Cloud CDN** through an external HTTPS load balancer that also routes `/api/*` to the Cloud Run api | One origin, so vendor-auth cookies flow. No web server to run. The API is public at the network level, and the app's auth (§5) is the boundary. |

**Free pieces outside GCP:**
- **CodeGraph:** MIT licence, a local code indexer. It runs on each checkout, and our own node and edge records go into Postgres; its database is deleted after each run. Measured at 1.15M lines: 69 s and 1.2 GB. The fallback is tree-sitter, behind the same facade (ADR 0005).
- **sqlglot:** SQL parsing and column lineage.
- **UI automation:** for systems we can only reach through the UI.

## 5. App sign-in

| Mode | Enabled by | Behaviour |
|---|---|---|
| **Built-in** | `UI_AUTH_USERS_JSON` | Users, passwords and roles come from env. HMAC-signed sliding session (`UI_AUTH_SESSION_TTL_SECONDS`, default 1800). Required whenever `ENVIRONMENT` isn't development. A malformed value fails at boot. |
| **Custom vendor auth** | `CUSTOM_AUTH` (a single-line JSON object) | Fully replaces built-in auth. The backend calls the vendor's `sessionUrl` server-side with the browser's cookies, reads groups from the JWT (`accessTokenPath`, `groupsPath`) and maps them through `groupRoleMap`. Unauthenticated browsers go to `loginUrl`. Also supports `logoutUrl`, `refreshUrl` and `cacheTtlSeconds`. `sessionUrl` must be https. |

**INCEPTIQ's extension:** stakeholder roles, used for routing (03 §1).

| Mode | How stakeholder roles are set |
|---|---|
| Built-in | An optional `stakeholderRoles` array per user in `UI_AUTH_USERS_JSON`, e.g. `{"priya":{"password":"…","role":"editor","stakeholderRoles":["comp-owner"]}}` |
| Custom vendor auth | An optional `groupStakeholderMap` in `CUSTOM_AUTH` |

Either way, these are a **seed**. Creating the org adds every built-in user to `person`, and `/api/auth/status` upserts whoever signs in. `app_role` always mirrors auth. After the first insert, stakeholder roles and domains belong to the business profile, which only admins edit (ADR 0002).

**One frontend contract:**
- `/api/auth/status` returns `{enabled, mode, authenticated, user, role, stakeholderRoles, loginUrl, logoutUrl}`, and always with 200, even signed out. A 401 there would loop.
- `<Can>` gating uses CASL;
- `logout()` is the single sign-out entry point.

**The code:**
- **Frontend:** `web/lib/auth/` and `web/features/auth/` (12 §8).
- **Backend:** `core/api/auth/`, with 44 tests:
  - `config.py`: pydantic models. A bad `UI_AUTH_USERS_JSON` or `CUSTOM_AUTH` fails at boot, auth is required outside development, and vendor URLs must be https.
  - `tokens.py`: HMAC session tokens.
  - `vendor.py`: the vendor session, including `groupStakeholderMap`.
  - `gate.py`: the middleware. Any role may read; every mutation needs at least editor; sliding re-mint.
  - `router.py`: login, status and logout.
  - `deps.py`: `require_admin` for settings, integrations and projects, and `assert_can_delete` (editors delete only their own).

**Rules it keeps:**
- passwords are compared in constant time;
- no tokens in query strings;
- status always returns `authenticated` and `stakeholderRoles`;
- `POST /api/auth/logout` expires the httpOnly cookie.

## 6. Environments

| Environment | What it is |
|---|---|
| **Local** | `docker compose up`, which starts:<br>• `postgres` (17 or later, with pgvector);<br>• `api` (with hot reload);<br>• `worker`;<br>• `sandbox` (no env file, no volumes, read-only, on an `internal: true` network shared only with the worker; ADR 0012 §2);<br>• `web` (`next dev`).<br>Plus a fake GCS (`fsouza/fake-gcs-server`, its objects on the `fake-gcs` volume, and a one-shot `fake-gcs-init` that makes the `iq-index` bucket; ADR 0018; no `workspace` volume, since a sync clones into the worker's `/tmp`, ADR 0018 phase 2), a one-shot `migrate`, and `redis` (the queue, from ADR 0002 step 6). Compose pins its network to `172.30.0.0/24`. **The `dbs` profile** (`make dbs`) adds the databases to connect (ADR 0013 §12): `test-mysql` (`mysql:8.4`, port 3307) and `demo-erpdb` (`mariadb:11.4`, port 3308, the demo's business database). There is no `oracle-free` or `mcp-toolbox`. Real Claude and Gemini keys come from `.env`. |
| **dev** (GCP project `iq-dev`) | Deployed on every merge to `main`. Synthetic data only. |
| **demo** (GCP project `iq-demo`) | A stable copy for showing the product. Synthetic data only. |

## 7. Security

- **Read-only scopes by default.** Writeback needs both the manifest's `writeback.<kind>` and project opt-in.
- **Secrets** live only in Secret Manager or local `.env`, and are never logged. A logging filter redacts anything matching a token or key pattern.
- **Access control:** our check runs before anything is displayed, because scopes can see more than the person asking.
- **The database plugin is read-only twice** (ADR 0013 §3): the role is checked at connect and at every health check, and a role that can write is refused; every session is read-only as well (Postgres `default_transaction_read_only` and `BEGIN READ ONLY`, MySQL `READ ONLY` transactions with `local_infile` off, SQLite `query_only` on an in-memory copy), with statement and connect timeouts. Code builds every statement from a validated `RowQuery` against the live catalog, with bound values and a `LIMIT`; no caller passes SQL text, and SQL written by an LLM is never run.
- **Any host, behind core's address guard** (`core/integrations/netguard.py`, ADR 0013 §4): the host is resolved once and every address must pass; the plugin connects to the pinned IP (no DNS rebinding) while TLS verifies the typed name. Loopback, link-local, the metadata server and INCEPTIQ's own Postgres, Redis and sandbox are always refused; other non-global addresses only inside `IQ_DB_ALLOWED_NETWORKS`, which fails boot when malformed. TLS is `verify` by default; `off` only inside an allow-listed network.
- **Personal data in a connected database** isn't masked: the business picks the database and the read-only user, and connects a masked copy if it wants personal data out. Columns marked as personal data (by name, by a foreign key into a marked column, or by an admin) never send their values to a model; rows and samples never reach a model at all (ADR 0013 §7).
- **Model-written code runs only in the sandbox** (ADR 0012 §2): the code and the generated or read records are untrusted input. Core checks the AST first (an import allow-list, no numeric literal but 0, 1 and −1); each run is a fresh `python -I -S` subprocess with rlimits, a 5 s wall clock, an audit hook refusing sockets, subprocesses and files outside `/tmp`, in a container with no secret, no volume and no egress. Its result is validated before use. The sandbox's security tests gate every change to it.
- **Third-party plugins** run in process only after review. Out-of-process (MCP) isolation is roadmap (04 §2.1).
- **Never use a client's tenant, account or deployment.**
