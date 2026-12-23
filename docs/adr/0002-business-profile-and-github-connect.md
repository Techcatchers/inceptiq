# 0002 · Business profile, the first database slice, and connecting GitHub

**Status:** accepted, 12 Nov 2026. Partly superseded by [ADR 0003](0003-oauth-connectors.md)
**PRD:** 03 §1, 04 §1–§3, 05 §2 and §6, 06 §1 and §5, 11 §1 and §4, 13 §2–§7, 16 §3 · **Extends:** [ADR 0001](0001-plugin-sdk-and-registry.md) §2 and §4, in this ADR's own PR

## Context

The user's test: create a business profile, connect GitHub, grant one, several or all repos, and index a fork of ERPNext (about 1M lines with Frappe). Plugins come one at a time, GitHub first. The customer is us, and team members answer questions live, so real logins must map to stakeholder roles and departments. Nothing in `core/db` exists yet. Constraints: no vendor names in `core/`; systems of record are read-only; every library behind a facade; no silent fallbacks; modules ≤ 400 lines. Out of scope: the store's catalog, webhooks, writeback, the other six plugins, the agent loop.

## Decision

### 1. `core/db`: SQLAlchemy 2.1 async + psycopg 3 + Alembic, six tables now

- **Layout:** `core/db/engine.py` (`init_engine`, `get_session`, `session_scope`), `models.py` (ORM, one `MetaData(naming_convention=…)`), `rows.py` (the pydantic models repositories return), `repos/{profile,connections,graph}.py`, `bulk.py` (`COPY`), `migrations/` (`env.py`, `versions/`), and `alembic.ini` at the root.
- **Repositories live in `core/db/repos/`,** because only `core.db` may import SQLAlchemy. `DbSession` is defined in `core/api/deps.py`, because only `core.api` may import FastAPI.
- **One URL for both.** `postgresql+psycopg://` works sync and async, so Alembic runs sync with the app's `DATABASE_URL`. A one-shot compose service `migrate` (`alembic upgrade head`) runs before `api` and `worker`; `make migrate` does the same on a host.
- **Keys:** `uuid` from the standard library's `uuid.uuid7()`; `node.id` is `bigint`. Prefixed IDs stay for CRs, questions and decisions. Every table has `org_id` or reaches it through `project_id`.

| Table (migration) | Columns |
|---|---|
| `org` (0001) | `id`, `slug`, `name`, `domains text[]`, `logo bytea`, `logo_media_type`, `settings jsonb`. A unique index on `((true))` allows one row. |
| `project` (0001) | `id`, `org_id`, `slug` (unique per org), `name`, `settings jsonb` |
| `person` (0001) | `id`, `org_id`, `login` (unique per org), `display_name`, `app_role`, `stakeholder_roles text[]`, `domains text[]`, `identities jsonb` (`{"<plugin_id>": "<login there>"}`), `last_seen_at` |
| `connection` (0001) | `id`, `org_id`, `plugin_id`, `external_id`, `account`, `config jsonb`, `scopes text[]`, `manage_url`, `health` (`ok`, `failed`), `health_detail`, `checked_at`, `resources jsonb`, `resources_at`, `created_by`. Unique on (`org_id`, `plugin_id`, `external_id`). |
| `project_integration` (0001) | PK (`project_id`, `connection_id`), `plugin_id`, `plugin_version`, `scope jsonb` (`{"all": bool, "resources": [ref]}`), `enabled`, `sync jsonb` (§7) |
| `node`, `edge` (0002) | As 05 §2. `node` is unique on (`project_id`, `system`, `ref`). `edge` has PK (`src`, `dst`, `kind`), FKs with `ON DELETE CASCADE`, and 05's two indexes. |

- **`node` and `edge` belong here.** They are what a sync writes, and loading them is the Postgres half of the 1M-line measurement. `fact`, `snapshot` and the ledger come with the agent-loop ADR.
- **`connection.secret_ref` is not created.** A GitHub App connection stores no secret: the `installation_id` is an identifier, and the app's key stays in env. The column arrives with `core/secrets` and the first plugin that has a refresh token to keep.
- **Not in the slice:** `expires_at` (installations don't expire), `plugin_catalog`, pgvector.

### 2. Business profile

- **One org per deployment for the MVP.** `PUT /api/org` creates the row on its first call. Every signed-in user sees every project; there is no per-project membership yet.
- **Departments are `org.domains`,** the same list as 03 §1's domain tags and `person.domains`. No department table.
- **The logo is a column:** PNG, JPEG or WebP, at most 256 KB. No SVG (it can carry script) and no `core/storage` yet.
- **A login becomes a `person` in two places, one upsert (`repos.profile.ensure_person`):**
  - creating the org seeds every user in `UI_AUTH_USERS_JSON`, so the admin can map teammates before they sign in;
  - `GET /api/auth/status`, when authenticated, upserts the caller. This is the only path for vendor auth and for users added to env later.
- **Who wins:** `app_role` always mirrors auth. `stakeholder_roles`, `domains` and `identities` are seeded on insert (from `stakeholderRoles`) and from then on belong to the profile. Status returns the row's `stakeholderRoles`.
- **`identities`** links a person to their login in a connected system, so an `owns` edge from `user:<login>` reaches a person. The key is a plugin ID held as data, or `email`, which is matched to commit authors by its hash (§7).

| Endpoint | Body → response | Write access |
|---|---|---|
| `GET /api/org` · `PUT /api/org` | `{slug, name, domains[]}` → `Org{id, slug, name, domains[], has_logo}`; 404 until created | admin |
| `GET /api/org/logo` · `PUT /api/org/logo` | raw image body → 204 | admin |
| `GET /api/people` · `PATCH /api/people/{id}` | `{display_name?, stakeholder_roles?, domains?, identities?}` → `Person`. No create or delete: people come from auth. | admin |
| `GET /api/projects` · `POST /api/projects` · `PATCH /api/projects/{id}` | `{slug, name}` → `Project` | admin |

Routers are `core/api/profile.py` and `core/api/integrations.py`. They call the repositories directly; plain CRUD gets no service module.

### 3. The seam: SDK additions, generic routes in core, vendor code in `iq_github`

Written against the SDK and registry as built (`plugin.py`, `registry.py`). **These changes ship in this ADR's PR.**
- **`Plugin.connection_fields`** names the optional config fields that only a connection row may set (GitHub: `installation_id`). Boot rejects them from env, a row may set nothing else, and `finish_connect` may return no other key.

```python
# inceptiq_sdk/connect.py  (Record = the SDK's frozen base model)
class ConnectResult(Record): external_id: Str1; account: Str1; config: dict[str, JsonValue]
                             scopes: list[str] = []; manage_url: str | None = None; hinted: bool = False
class Resource(Record):      ref: Str1; name: str; attrs: dict[str, JsonValue] = {}
class Checkout(Record):      clone_url: Str1; sha: Str1; auth_header: SecretStr   # "Authorization: …", never stored
                             owners_paths: list[str] = []; provenance: Provenance
# Plugin: arguments typed Any, as open() is. Both raise VerbNotSupported unless overridden.
async def begin_connect(self, config: Any, credentials: Any, *, state: str, redirect_uri: str,
                        verify_only: bool = False) -> str
async def finish_connect(self, config: Any, credentials: Any, *, params: Mapping[str, str],
                         redirect_uri: str) -> list[ConnectResult]
# Connection: both raise VerbNotSupported unless overridden. Neither is a verb, so neither becomes an agent tool.
async def resources(self) -> list[Resource]
async def checkout(self, resource: str) -> Checkout
# Scope gains one field, so core can build any plugin's scope:  resources: list[Str1] = []
```

- **`validate_plugin`** gains one check: `begin_connect` and `finish_connect` are overridden together or not at all.
- **Registry.** A connection is per row, not per plugin:
  - `connection(plugin_id, *, key: str = "", config: Mapping[str, JsonValue] | None = None)` caches on (`plugin_id`, `key`) and passes `settings.config | config` to `plugin.connect()`. A merged `mode` that differs from `modes()[plugin_id]` raises.
  - `_call` becomes public `call(plugin_id, verb, arguments, *, key="", config=None)`. `VerbSpec.call` stays keyless until the agent-loop ADR binds it to a project.
  - `begin_connect(plugin_id, *, state, redirect_uri, verify_only=False)` and `finish_connect(plugin_id, *, params, redirect_uri)` run `plugin.parse_config(settings.config, settings.credentials)` and raise `ModeNotSupported` when it returns no credentials (recorded mode).
  - `drop(plugin_id, key)` closes and forgets one connection.
- **A project may use a plugin when** it is in `IQ_PLUGINS_ENABLED` **and** its `project_integration.enabled` is true.
- **`core/integrations/service.py`** owns the connect flow and refresh; `sync.py` owns the sync job. They are the second caller of plugins after the agent tools.
- **`iq_github`:** `github.py` (the `Plugin`; not `plugin.py`, which the package's `plugin` entry-point object would shadow), `auth.py` (App JWT, token cache, code exchange), `source.py` (live and recorded), `mapping.py` (pure), `connection.py`.
  - Config: `mode`, `app_slug`, `client_id`, `installation_id: int | None` (from the row). Credentials: `client_secret`, `private_key`. A validator requires `app_slug` and `client_id` in live mode.
  - Manifest: `category = "code"`, `capabilities = ["export_config"]`, `auth = "oauth2"`, `freshness = "per_cr"`, `data_classes = ["pii"]`.
  - `export_config` returns one `Node(kind="repo")` per resource in the scope (default branch, visibility, language, `pushed_at`). The code itself reaches core through `checkout` (§7).

### 4. The connect flow

| Endpoint | Does |
|---|---|
| `GET /api/integrations` | Installed manifests, with `enabled` and `mode` |
| `POST /api/integrations/{plugin_id}/connect` (admin) | Step 1 → `{redirect_url}` |
| `GET /api/integrations/{plugin_id}/callback` (admin) | Steps 3–6; always answers 302 |
| `GET /api/connections` | Rows. `resources` is returned to admins only. |
| `POST /api/connections/{id}/refresh` (admin) | `health()` and `resources()`, stored and returned |
| `DELETE /api/connections/{id}` (admin) | Deletes our rows only. Uninstalling happens on GitHub (`manage_url`). |
| `GET` · `PUT /api/projects/{pid}/integrations[/{connection_id}]` (PUT: admin) | `{scope, enabled}` → `ProjectIntegration{…, missing[], sync}` |
| `POST /api/projects/{pid}/integrations/{connection_id}/sync` (editor) | 202 `{queued[], already_queued[]}` (§7) |

`redirect_uri` is `IQ_PUBLIC_URL` + the callback path; locally `http://localhost:3000/api/integrations/github/callback`, which `next dev` rewrites to the API.

1. **Start.** Core makes `nonce = secrets.token_urlsafe(32)` and `state = HMAC-SHA256(key=server_key, msg="<nonce>:<user>:<plugin_id>")`.
   - **`server_key` = sha256(the auth token secret ‖ a digest of the plugin's deployment credentials).** Both are known only to this deployment. A nonce-keyed HMAC isn't enough: someone who plants the cookie (cookie tossing from a sibling subdomain, or plain HTTP without HSTS) knows its nonce and could compute the state. The credentials are mixed in because vendor auth has no token secret of its own.
   - The nonce goes in a cookie: `iq_connect` = `install.<nonce>`, httpOnly, SameSite=Lax, 10 minutes, path `/api/integrations`.
   - `begin_connect` returns `https://github.com/apps/<slug>/installations/new?state=<state>`.
2. **GitHub.** The user picks the account, then "All repositories" or "Only select repositories", then installs and authorizes.
3. **Return.** GitHub sends the browser to the Callback URL with `code`, `installation_id` and `setup_action`. **`state` may not come back: GitHub doesn't document it for the install URL.** The session cookie rides along because it is a top-level GET.
4. **State, before any `code` is exchanged.** Core recomputes `state` from the server key, the cookie's nonce and the session's user, and compares in constant time.
   - **Valid:** delete the cookie and go to step 5.
   - **Missing or wrong, on an install return (`setup_action=install`) with the step-1 cookie still there:** discard the `code`, set a fresh nonce and state in a `verify.<nonce>` cookie, and redirect once to `begin_connect(…, verify_only=True)` = `https://github.com/login/oauth/authorize?client_id=…&state=…&redirect_uri=…`. The user has just authorized, so GitHub returns at once with a `code` and our `state`. A `verify` cookie never earns a second redirect.
   - **Missing or wrong, on an update return (`setup_action=update`):** an admin changed repo access on GitHub, which may come back here with no cookie. Redirect to `/integrations/?connect=github&updated=1` and exchange nothing; the page refreshes.
   - **Anything else** (no cookie, or a wrong state without `setup_action`): redirect with `error=state` and call nothing.
   - **Why:** without a `state`, an attacker's `code` would attach the attacker's installation to the victim's org.
5. **Verify (`finish_connect`).**
   - Exchange `code` at `POST /login/oauth/access_token`, **in one attempt**: a code works once, so a retry after a lost reply would burn it. The user token lives in a local variable, is used once and is never stored or logged.
   - `GET /user/installations` with that token, all pages, returns one `ConnectResult` per installation the user can reach (account, permissions, `suspended_at`, `html_url` as `manage_url`).
   - **The query's `installation_id` is only a hint.** If present it must be in that list (`hinted=True`), else `AuthError` and `error=unverified`.
6. **Store.** Core upserts `connection` on (`org_id`, `plugin_id`, `external_id`): the hinted result if there is one; otherwise every result not yet stored; otherwise it refreshes the stored ones. An empty list gives `error=not_installed`. It logs `plugin.connected` and redirects to `/integrations/?connect=github`, where the web opens the scope step.

- **Other returns:** `error=access_denied` → `error=denied`; any other `error` → `error=unverified`. `setup_action=request` (an org owner must approve) → `error=pending`.
- **No database transaction is held across a GitHub call,** in the callback or in refresh: core reads, commits, calls the plugin, then writes in a fresh transaction.
- **Logs never carry the callback's query.** uvicorn runs with `--no-access-log`, and core logs one `http.response` per request with the route template, the status and the duration.
- **"Change repo access on GitHub"** opens `manage_url` in a new tab. The Integrations page calls `refresh` when an admin opens it and when the tab regains focus. We don't rely on GitHub redirecting after an update; if it does, step 4's update return handles it.
- **Health** is `GET /app/installations/{id}` with the App JWT: 404 means removed and `suspended_at` means suspended. Either stores `health = failed` with the reason, shows red, and blocks sync. Non-admins see the stored value and `checked_at`.
- **Tokens.**
  - The App JWT is RS256 with `iss` = the client ID, `iat` = now − 60 s, `exp` = now + 9 min.
  - `POST /app/installations/{id}/access_tokens` is **always sent with `permissions: {contents: read, metadata: read}`, and with `repositories: [<the one being read>]` for every read of one repository** (its metadata, a checkout). Listing the grant (`resources()`, `GET /installation/repositories`) is the one mint without `repositories`, because a one-repo token can only list that repo.
  - Tokens are cached in a dict on the `Connection`, keyed by repo, until 5 minutes before `expires_at`. They are opaque strings: never stored, never logged, no assumed length.

### 5. Plugin HTTP: `inceptiq_sdk/http.py`

```python
class HttpClient:
    def __init__(self, base_url: str, *, headers: Mapping[str, str] | None = None, timeout: float = 30.0,
                 max_attempts: int = 4, max_wait: float = 60.0): ...
    async def request(self, method, url, *, params=None, json=None, headers=None) -> Response: ...  # status, headers, content, json()
    async def aclose(self) -> None: ...
```

- It wraps httpx and tenacity, and is the only module plugins may use for HTTP. It takes one more keyword, `transport`, for tests (`httpx.MockTransport`).
- **It never follows a redirect: a 3xx raises `UpstreamError(status)`.** GitHub answers a renamed repo with a 301.
- **Retries:** any request error (`httpx.RequestError`), 429, 502–504, and a 403 that carries `Retry-After` or `x-ratelimit-remaining: 0`.
- **The wait:**
  - `Retry-After`, as seconds or an HTTP date;
  - else, **only at the primary limit (`x-ratelimit-remaining: 0`)**, `x-ratelimit-reset` minus now. GitHub sends `x-ratelimit-reset` on every response, so a 502 with quota left must not wait for the reset;
  - else exponential backoff with jitter, and **at least 60 s for a 429 or 403** (a secondary limit without `Retry-After`).
- **A wait longer than `max_wait` raises `RateLimited(retry_after)` at once** instead of sleeping. 401 raises `AuthError`. Any other 4xx or 5xx raises a new `UpstreamError(status)`.
- **Errors never quote a response body or a query string.** A plugin that can't parse a payload raises `UpstreamError` too (`"unexpected … payload"`), never pydantic's error; its payload models set `hide_input_in_errors`.

### 6. A project's repo scope

- **`scope = {"all": bool, "resources": ["owner/name", …]}`.** Effective scope is `connection.resources` when `all`, else `scope.resources ∩ connection.resources`. Core computes it on every read and passes the plugin one resource per call.
- **When access shrinks, nothing narrows silently and nothing is deleted.** `missing = scope.resources − connection.resources` is returned on the project integration, which shows red: "Access removed on GitHub: owner/name". An admin restores access on GitHub or removes the repo from the scope. Sync skips missing repos; their nodes stay until the admin removes the repo.
- With `all`, the scope follows the grant. A renamed repo shows as missing; the admin re-picks it.

### 7. Code indexing: a blobless clone in core, on a Redis queue

**The queue**
- **`saq` on Redis runs all background work,** not only syncs: the agent loop's stages, reminders and deadlines (as scheduled jobs) go on the same queue, so Pub/Sub and Cloud Tasks go. It is asyncio-native and maintained (0.26.5 on 29 Oct 2026, four releases this year), and it has what the jobs need: retries with backoff, a job key that refuses a duplicate, timeouts, and a sweeper that re-queues a job whose worker died.
- **Two facades.** `core/redis.py` is the only module that imports `redis`, and the cache will reuse it later; `core/cache.py` doesn't move now. `core/queue.py` is the only module that imports `saq`: `enqueue(job, *, key, **kwargs) -> bool` (false when that key is already queued or running) and `worker(functions)`, started and stopped in `core/worker`'s lifespan.
- **The API enqueues one `sync_repo` job per repo** in the effective scope, with `key = "sync:<project>:<connection>:<ref>"`, so one repo never syncs twice at once. The worker runs one job at a time (`# Note:` raise it once memory is measured).
- **Job settings:** 3 retries with backoff, for `RateLimited`, `UpstreamError` and transport errors only; a 30-minute timeout. Failed health or `AuthError` fails the job without a retry.
- **Status** stays in `project_integration.sync`, written by the job with one `jsonb_set` per repo:
  `{resources: {"<ref>": {status (queued, running, ok, unchanged, failed), attempt, queued_at, started_at, finished_at, error, sha, files, lines, nodes, edges, edges_dropped, edges_unresolved, clone_bytes, tree_bytes, index_db_bytes, fetch_s, index_s, load_s}}, pg_bytes}`.
  **These are the 1M-line numbers:** the first real sync of the fork records them, and each run logs `plugin.sync`.

**The job (`core/integrations/sync.py`)**
1. `health()`, then `checkout(ref)`: the plugin resolves the default branch's head SHA and mints a token. An unchanged SHA ends the job as `unchanged`.
2. **`core/workspace.py`** is the only module that runs git. The first time it runs `git clone --filter=blob:none --no-checkout`; after that, `git fetch`. Then `git checkout --detach <sha>`. The tree is `IQ_WORKSPACE_DIR/<project>/<plugin_id>/<owner>__<name>/`, a named volume on the worker.
   - **Owner and name are validated before they become path parts:** each must match `^[A-Za-z0-9._-]+$`, and `.` and `..` are rejected.
3. **`core/codegraph.py`** is the only module that runs the CLI: `codegraph init` the first time, then `codegraph sync`, which re-reads only the files the checkout changed. v1.2.0 has no export command, so it reads `codegraph.db` read-only with `sqlite3`.
   - **The index lives outside the worktree,** or a committed `.codegraph/` is deleted before `init` and `sync`: a repo must never supply its own index.
   - **SQLite opens with `mode=ro` (a `file:` URI) and `PRAGMA trusted_schema=OFF`,** so the file's schema can't run functions it defines.
4. **History, with no API calls:** `git log --since=<365 days> --no-merges --no-renames --name-only`, parsed in `core/workspace.py`.
5. **Load:** nodes and edges stream through `COPY` into temp tables, then one upsert and one anti-join delete per repo, in one transaction. Edges whose endpoint isn't stored are counted as `edges_unresolved`.

Signatures: `workspace.checkout(tree: Path, source: Checkout) -> CheckoutStats`, `workspace.history(tree, *, days) -> list[FileHistory]`, `codegraph.index(tree) -> IndexStats`, and `codegraph.read_nodes` / `read_edges(tree, *, object, provenance) -> Iterator[Node | Edge]`.

**Git safety**
- **The token is passed only through the process environment:** `GIT_CONFIG_COUNT=1`, `GIT_CONFIG_KEY_0=http.<clone_url's origin>/.extraHeader`, `GIT_CONFIG_VALUE_0=<auth_header>`. It is never in a URL, in argv or in `.git/config`. The plugin builds the header (`Authorization: Basic base64(x-access-token:<token>)`); core only passes it on.
- **The environment is built from scratch:** `GIT_TERMINAL_PROMPT=0`, `GIT_CONFIG_NOSYSTEM=1`, `GIT_CONFIG_GLOBAL=/dev/null`, `GIT_LFS_SKIP_SMUDGE=1`, and no `GIT_TRACE*` or `GIT_CURL_VERBOSE`.
- **Against the repo itself,** every command carries `-c core.hooksPath=/dev/null -c core.symlinks=false -c core.fsmonitor=false -c submodule.recurse=false -c protocol.allow=never -c protocol.https.allow=always -c http.followRedirects=false`. Submodules are never fetched. `clone_url` must be `https://`.

**What is stored**

| Source | Stored as |
|---|---|
| CodeGraph `file` | `Node(kind="file", ref="<object>:<path>")`, with `attrs` `{commits, authors, fix_commits, last_commit_at}` over the 365 days: churn and defect history for 03 §2.2 |
| `module`, `class`, `struct`, `interface`, `trait`, `protocol`, `function`, `method`, `enum`, `route`, `component` | `Node(kind="symbol", ref="<object>:<qualified_name>", attrs={symbol_kind, path, start_line, end_line, language})` |
| `calls`, `instantiates` · `extends`, `implements`, `overrides` | `calls` · `implements`, with `attrs.relation` |
| `contains` · `imports` | `contains` · `imports`: **two new `EdgeKind`s** |
| Every other CodeGraph node or edge kind | Dropped, and counted in `edges_dropped` |
| CODEOWNERS, read from the checkout at `owners_paths` | `Node(kind="person" \| "team", ref="user:<login>" \| "team:<org>/<slug>")` and `Edge(owns, attrs={"basis": "codeowners", "pattern": …})`. The last match wins, matched with `PurePosixPath.full_match`. |
| Git history | For each file, its top author: `Node(kind="person", ref="author:<sha256 of the lowercased email>", name=<display name>)` and `Edge(owns, attrs={"basis": "commits", "commits": n, "of": total})` |

- **`fix_commits`** counts commits whose subject has the Conventional Commits type `fix`, `hotfix` or `revert`. If fewer than half the commits in the window follow the convention, it is `null`, not 0.
- **Budget, to be measured, not promised:** a 10 GB workspace volume; first clone and checkout in 10 minutes or less; a full index in 15; a load in 5; `node` plus `edge` at 2 GB or less. A miss triggers 06 §4's fallback discussion.
- **The image** gains git and the pinned CodeGraph v1.2.0 Linux bundle (its own Node, about 190 MB), with `codegraph telemetry off`.
- **`Settings`** gains `database_url`, `redis_url`, `db_echo`, `public_url`, `workspace_dir` and `codegraph_bin`. Push webhooks wait for a public URL; the agent-loop ADR enqueues `sync_repo` once per CR.
- **When verbs are bound to a project** (the agent-loop ADR), core overwrites `scope.resources` with the effective scope (§6) on every call. It never takes them from the model's arguments.
- **The registry reopens a cached connection whose row config changed,** so the worker's own registry never runs on a stale row; `drop()` only closes one sooner.

### 8. Registering the app (by hand, about 5 minutes)

At `https://github.com/organizations/<org>/settings/apps/new`:

| Field | Value |
|---|---|
| Name | `INCEPTIQ (dev)`. Names are global; the slug is in the app's public URL. |
| Homepage URL | `http://localhost:3000` |
| Callback URL | `http://localhost:3000/api/integrations/github/callback` |
| Request user authorization (OAuth) during installation | ~~**On.** This disables the Setup URL; leave it empty.~~ **Off** since 19 Nov: GitHub connects at the install page, so set the **Setup URL** to the callback address and tick **Redirect on update** (ADR 0003 §4, amended 19 Nov). |
| Expire user authorization tokens · Device flow | On · off |
| Webhook → Active | **Off** |
| Repository permissions | **Contents: Read-only** and **Metadata: Read-only**. Nothing else, and no organization or account permissions. Later, opt-in: Pull requests: Read and write. |
| Subscribe to events | None |
| Where can it be installed | **Any account.** The app is public: a team member or the org installs it and grants their own repos. |

Then generate a client secret and a private key, and set:
`IQ_PLUGINS_ENABLED=["github"]`, `IQ_PLUGIN_GITHUB_MODE=live`, `IQ_PLUGIN_GITHUB_APP_SLUG`, `IQ_PLUGIN_GITHUB_CLIENT_ID`, `IQ_PLUGIN_GITHUB_CLIENT_SECRET`, and `IQ_PLUGIN_GITHUB_PRIVATE_KEY` (`base64 < key.pem | tr -d '\n'`). The app ID isn't needed, because the client ID is the JWT's issuer.

### 9. Access and read-only

- **Admin only:** every write in §2 and §4 uses `require_admin`. "Sync now" needs editor, which the gate already enforces.
- **A public app is safe to leave open.** Anyone can install it on GitHub, but an installation does nothing until an INCEPTIQ admin binds it, and step 5 only binds installations that admin's GitHub user can reach.
- **Project isolation:** every plugin call takes its resources from the effective scope (§6); the token is minted for that one repo; `node` and `edge` rows carry `project_id`. The full granted list is shown to admins only.
- **Read-only, three ways:** the app requests no write permission; every token is minted with read permissions, so a later Pull requests grant can't leak into reads; `writeback` isn't overridden, which the contract test checks. Deleting a connection never calls GitHub.
- **No token reaches a model:** `checkout` isn't a verb, and `auth_header` is a `SecretStr`.

## Rejected

| # | Alternative | Why not |
|---|---|---|
| 1 | `repository.py` in each domain package (13 §2) | It would import SQLAlchemy outside the facade. |
| 1 | `node` and `edge` wait for the agent loop | A sync would have nowhere to write, and half the measurement would be missing. |
| 2 | Create `person` only on first sign-in (06 §5) | The admin couldn't map a teammate who hasn't signed in yet. |
| 4 | An OAuth App | It can't limit access to selected repos (04 §3). |
| 4 | Trust the callback's `installation_id`, or rely on `state` returning from the install URL | The first can be spoofed; the second isn't documented. |
| 7 | A tarball per sync, plus 200 commit requests for history | It re-downloads 100 MB or more each time, held in memory, and defeats incremental indexing. `git log` is free. |
| 7 | The plugin runs git or CodeGraph | Neither is vendor-specific, and a plugin would need a workspace and two binaries. |
| 7 | The token in the clone URL or a credential helper | It would land in argv, `.git/config` or a file. |
| 7 | The clone handle as a `Batch` record | Core stores what a `Batch` holds, and verbs become agent tools. A token must reach neither. |
| 7 | `arq` | It pins `redis<6`, so the cache couldn't share a current client. |
| 7 | Plain redis-py | Retries, duplicate keys and dead-worker recovery by hand: more than 100 lines, and 13 §3 prefers a tested library. |
| 7 | An in-process task, or Pub/Sub and Cloud Tasks | Redis runs all background work. |
| 8 | `IQ_PLUGIN_GITHUB_PRIVATE_KEY_PATH` | The plugin would read a file, which 0001 §6 rules out, and the container would need a mount. |

## Consequences

- Stale nodes are deleted on re-sync. When `fact` arrives they must be tombstoned instead, because facts hang off nodes.
- Two definitions with one qualified name in a file collapse into one node.
- Commit authors' emails are never stored, only their SHA-256 and the display name. `# Note:` the hash is unsalted, so a known address can be confirmed; salt it per org if that matters. On a fork, most authors are upstream and map to nobody.
- `saq` caps `redis` below 8, so the lock gets redis-py 7.x. Its support for Python 3.14 is unverified until `uv lock` and the tests run.
- If our row is lost while the app stays installed (`make db-clean`), connecting again binds it: step 6 stores any installation the user can reach.
- Recorded mode has no connect flow and no `checkout`; tests insert the `connection` row and clone a local repository.
