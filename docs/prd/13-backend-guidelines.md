# 13 · Backend guidelines (Python, FastAPI, ADK)

These rules apply at all times. CI and the git hooks enforce them (15), and the editor matches the CLI exactly (15 §3).

## 1. Stack

Exact versions are locked in `uv.lock`. These were current on 7 Nov 2026.

| Area | Choice |
|---|---|
| Runtime | **Python 3.14**. FastAPI's classifiers stop at 3.14, so don't use 3.15 until it's tested. Use a **uv** workspace (uv 0.13). |
| API | **FastAPI 0.162**, **Pydantic 2.14**, **pydantic-settings 2.16** |
| Data | **SQLAlchemy 2.1** (async) with psycopg 3, **Alembic 1.20**, pgvector |
| Background work | **saq** on **Redis** (`core/queue`, `core/redis`). No Pub/Sub or Cloud Tasks (ADR 0002). |
| Agents and models | **google-adk == 2.14.0** (pinned) and **LiteLLM** (pinned exactly to a known-good version, never 1.82.7 or 1.82.8) |
| I/O | httpx and tenacity (through `core/http`), structlog (`core/logging`), OpenTelemetry (`core/tracing`) |
| Lint and format | **ruff 0.17** (lint, format, import sort) |
| Types | **pyright 1.1.414** as the CI gate. VS Code's Pylance uses the same engine and the same `[tool.pyright]` config, so the editor matches CI. `ty` is beta: optional in the editor, never a gate. |
| Architecture | **import-linter** contracts (§5) |
| Tests | **pytest 9**, the **anyio** pytest plugin (as FastAPI's docs use), pytest-cov, hypothesis, asgi-lifespan, pytest-recording (vcrpy), time-machine |
| Hooks | **pre-commit 4.7** (15 §4) |

## 2. Structure and caps

**Structure**
- Organise code by **domain** (`core/lifecycle`, `core/risk` and so on), not by technical layer.
- Each domain package has `service.py` (logic) and `schemas.py` (pydantic). Plain CRUD needs no service.
- **Repositories live in `core/db/repos/`,** because only `core.db` may import SQLAlchemy. **Routers live in `core/api/`,** because only `core.api` may import FastAPI (ADR 0002).

**Caps.** These are enforced by ruff and `scripts/check_py_module_length.py`:

| Rule | Limit |
|---|---|
| Module length, excluding blank lines and comments | **400 lines**. Copied or generated code gets no exemption. |
| Function complexity (`C901`) | ≤ 10 |
| Branches (`PLR0912`) | ≤ 12 |
| Statements (`PLR0915`) | ≤ 50 |
| Arguments (`PLR0913`) | ≤ 6. Group the rest into a pydantic model or dataclass. |
| Returns (`PLR0911`) | ≤ 6 |

**Define before call.** Within a module, a function is defined above its callers.

## 3. Facades (zero direct dependencies)

Domain code imports only the standard library, pydantic and `core.*` facades. Every third-party library or service is wrapped by exactly one facade (06 §1.1), and import-linter enforces it (§5).

| Need | Go through | Antipattern |
|---|---|---|
| Any model (chat or embedding) | `core/llm`, by alias | Importing `litellm`, `anthropic` or `google.genai`; provider model IDs in code |
| The agent framework | `core/agents/runtime` | Importing `google.adk` in agent modules |
| Data | Repositories through `core/db` | Raw SQL in services; ORM objects leaking out of repositories |
| HTTP | `core/http` in core, and `inceptiq_sdk.http` in plugins: timeouts, tenacity retries with jitter, `Retry-After` honoured | A bare `httpx` or `requests`; hand-written retry loops |
| A connected database, in a plugin | `inceptiq_sdk.sql` (SQLAlchemy Core; it names no engine): reflection, and reads built from a validated `RowQuery` with bound values (ADR 0013 §1) | Importing `sqlalchemy` or a driver (`psycopg`, `pymysql`) in a plugin; SQL text from a caller or a model |
| Logs | `core/logging.get_logger` | `print`, `logging.getLogger` |
| Traces | `core/tracing`: `job` around a queue job that runs agents. Agent runs and model calls trace themselves (16 §6) | A direct `opentelemetry` import; OpenTelemetry's global tracer, which ADK's spans go to |
| Background work and timers | `core/queue` (saq on Redis, through `core/redis`; `REDIS_URL` is required at boot) | Importing `saq` or `redis` elsewhere; `asyncio.create_task` or `BackgroundTasks` for real work |
| Git, code indexing and code text search | `core/workspace`, `core/indexer`, `core/codetext` | Running `git` or the indexer's CLI anywhere else; reading a clone's files outside `core/workspace` |
| Storage, secrets, cache | `core/blobs` (the code index through `core/index_store`; ADR 0018), `core/secrets`, `core/cache` | Google Cloud client libraries in domain code |

**Rules that apply everywhere:**
- **No silent fallbacks.** Misconfiguration fails at boot (pydantic-settings validation).
- **Battle-tested libraries** over hand-written retries, queues or caches.
- **No features nobody asked for.**
- **Vendor-neutral examples** in core code, prompts and tests. Vendor names belong only in plugins.
- **No hard-coded verb or keyword tables** standing in for model inference.

## 4. Database

**Sessions and repositories**
- One async session per request, through the `DbSession = Annotated[AsyncSession, Depends(get_session)]` dependency. Workers use `core/db.session_scope()`.
- **Repositories return pydantic domain models, never ORM objects.** Prevent N+1 queries with `selectinload`.

**Migrations**
- **Every schema change goes through an Alembic migration.** Migrations are reversible and reviewed.
- A shared `MetaData(naming_convention=…)` gives stable constraint names.

**Types and integrity**
- `event` is **insert-only**, enforced by the database role's grants plus a trigger.
- **Money is integer cents.** Never a float.
- Times are `timestamptz`, in UTC.
- IDs are prefixed strings (`CR-`, `Q-`, `D-`).

**Queries**
- Heavy graph queries are written SQL-first (`WITH RECURSIVE … CYCLE`), live in a repository, and have an integration test plus an `EXPLAIN` check.
- The `db.slow_query` event fires above 500 ms.

## 5. Import contracts (import-linter, run in CI and in the hook)

1. **Plugins depend only on the SDK.** `iq_*` packages may not import `core`. They may not import `httpx` or `tenacity` either: plugin HTTP goes through `inceptiq_sdk.http`. Nor `sqlalchemy`, `psycopg` or `pymysql`: plugin database reads go through `inceptiq_sdk.sql`, and the drivers are only declared in the plugin's `pyproject.toml` (ADR 0013 §1).
2. **Core doesn't know plugins.** `core` may not import `iq_*`.
3. **Facade ownership.** Every module outside the owning facade is forbidden from importing `litellm`, `google.adk`, `sqlalchemy`, `alembic`, `psycopg`, `redis`, `saq`, `httpx`, `tenacity`, `structlog`, `opentelemetry`, `google.cloud`, `cachetools` or `fastapi`. The contract sets `include_external_packages = true`. A second contract allows `google` only in `core.agents.runtime` (ADK) and `core.blobs` (storage) across all of `core` (ADR 0018 §1).
4. **Agents are independent.** `core.agents.logiq`, `core.agents.protolab` and `core.agents.pactiq` may not import each other.
5. **Layers:** `core.api`, then `core.cr` (the CR loop, ADR 0004), then `core.agents`, then the domain services (`core.lifecycle`, `core.risk`, `core.knowledge` and `core.integrations`, which never import each other), then `core.engine`, then `core.db` and the other facades (`core.redis`, `core.queue`). `core.index_store` sits with `core.codetext` above `core.workspace`, and `core.blobs` with `core.redis` at the bottom (ADR 0018 §1).
6. **The SDK stands alone.** `inceptiq_sdk` may not import `core` or any `iq_*` package, so a plugin installs without core (ADR 0001). Inside it, only `inceptiq_sdk.sql` imports `sqlalchemy` (ADR 0013 §1).

The contracts name each plugin package: `iq_github`, `iq_azure_devops`, `iq_jira`, `iq_hubspot`, `iq_m365`, `iq_anaplan`, `iq_anaplan_cua`, `iq_oracle_fusion` and `iq_database`. A new plugin joins `root_packages` and every plugin module list in `pyproject.toml` (ADR 0019).

## 6. Testing

| Layer | What and how | Marker |
|---|---|---|
| **Unit** | Pure logic. No network, no database, no model. Fast (the whole suite runs in under 30 s). | *(default)* |
| **Property** | hypothesis on the engine (rounding after each step, floors) and on the risk rubric (floors only ever raise the level; the same evidence always gives the same level) | *(default)* |
| **Integration** | Real PostgreSQL with pgvector (a docker compose service locally, a service container in CI). Each test runs in a transaction that's rolled back. Migrations run once per session. | `integration` |
| **API** | `httpx.AsyncClient(transport=ASGITransport(app))` inside asgi-lifespan's `LifespanManager` (AsyncClient alone doesn't run lifespan). `app.dependency_overrides` for settings and auth. | `integration` |
| **Plugin contract** | The SDK testkit (`PluginContract`) in recorded mode: raw payloads packaged in `iq_<name>/recorded/`, with sockets blocked (ADR 0001). **No live calls.** pytest-recording cassettes are only for testing a live source. | `contract` |
| **Live smoke** | Opt-in only (`-m live`), against test accounts. Never in the default run. | `live` |
| **Agents** | 14 §9 | — |
| **Evals** | `evals/` (08). Separate from the unit suites. | — |

**Rules**
- **Coverage gates:**

  | Code | Minimum |
  |---|---|
  | `core/engine`, `core/risk`, `core/lifecycle` | 90% |
  | `core` overall | 80% |
  | Each plugin | 70% |

- **No sleeping in tests.** Use time-machine for time limits and expiry.
- **Synthetic or scrubbed fixtures only.**
- **Async tests** use `@pytest.mark.anyio` with the `asyncio` backend.
- **Hygiene:** after debugging, `make db-clean` drops throwaway schemas.

## 7. FastAPI best practices

These are drawn from the official FastAPI docs, plus a paraphrase of the community guide `zhanymkanov/fastapi-best-practices`, which has no licence and so is linked, not copied.

**App setup**
- **App factory and lifespan.** `create_app()` builds the app. Connection pools and clients start and stop in a `lifespan` async context manager. `startup` and `shutdown` events are deprecated.
- **Routers by domain:** an `APIRouter` per domain, with `prefix` and `tags`, joined with `include_router`. Set `[tool.fastapi] entrypoint = "core.api.main:app"` so `fastapi dev` and the VS Code extension can find the app.

**Dependencies**
- Use `Annotated` aliases: `DbSession`, `CurrentUser`, `SettingsDep`, `ProjectScope`.
- **Chain dependencies for validation**, for example `valid_cr(cr_id) → CR`, so 404s and 403s happen in one place. Dependencies are cached per request.

**Async or sync**
- Use `async def` only when awaiting async libraries.
- Blocking SDKs go in a plain `def` route (which runs in the threadpool), or through `asyncio.to_thread`.
- Never block the event loop. Ruff's `ASYNC` rules are on.

**Pydantic**
- One shared `BaseSchema`: `extra="forbid"`, strict types where it matters, UTC datetime serialisation.
- Request and response models are separate from database models.
- Set `response_model` explicitly.

**Settings**
- `core/settings.py` uses `BaseSettings`, with `get_settings()` wrapped in `@lru_cache` and provided as a dependency, so tests can override it.
- Split settings by domain when they grow.

**Errors**
- Domain exceptions map to **RFC 9457** `application/problem+json`: `type`, `title`, `status`, `detail`, `instance` and `request_id`.
- Never leak a stack trace. Log the error with `error.kind` (16).

**Long-running work**
- **No agent runs inside a request.** POST appends an event and returns `202` with the CR ID. The work is enqueued on `core/queue` (Redis) and runs on the worker.
- Don't use `BackgroundTasks` for real work.

**Idempotency.** POSTs that trigger work accept an `Idempotency-Key` header.

**Live updates.** One SSE endpoint per CR (`/api/crs/{id}/events`), which resumes from `Last-Event-ID`. Until it's built, the web polls `GET /api/crs/{id}` while a stage runs (ADR 0004).

**The API contract**
- OpenAPI is the contract, with stable `operation_id`s.
- CI exports `openapi.json`, regenerates the TypeScript types, and fails on any diff (12 §7).

**Security**
- Same-origin CORS.
- Body-size limits.
- Rate limiting on `/api/client-logs`.
- Parameterised SQL only (ruff's `S608` rule).

## 8. Python style

- **Types:** pyright strict on `core/` and `inceptiq_sdk`, and standard elsewhere. No `Any` without a comment explaining why.
- **Tooling is enforced:**
  - `StrEnum` for closed sets;
  - `pathlib` (ruff `PTH`);
  - timezone-aware datetimes only (ruff `DTZ`);
  - no `print` (`T20`);
  - no bare or blind `except` (`E722`, `BLE`);
  - `raise … from` (`B904`);
  - pytest style (`PT`);
  - bandit security rules (`S`, with `S101` allowed in tests).
- **Docstrings** (Google style) on public SDK and facade APIs. Comments explain *why*, not *what*.

## 9. Debugging

The playbook is 16 §7. For the backend specifically:
- **VS Code launch configs** (15 §3): the API under debugpy, the worker, and pytest on the current file.
- **pytest:** `pytest -x --lf -vv`, and `--pdb` to drop into the debugger.
- **SQL:** `IQ_DB_ECHO=1` echoes it for one session.
- **Agents:** `adk web` locally.
- **Logs** always carry `cr_id`, `run_id` and `trace`, so start from the CR's timeline.

## 10. PR checklist

- [ ] `make check` passes: ruff, pyright, import contracts, the module-length check, and unit plus contract tests with the coverage gates.
- [ ] New external libraries are wrapped by a facade, with an import contract updated and a rationale in the PR.
- [ ] Schema changes come with an Alembic migration and an integration test.
- [ ] New log events are registered (16 §3). No secrets or personal data are logged.
- [ ] Agent changes meet 14 §6.
- [ ] Every commit is a Conventional Commit that says why (15 §10).
