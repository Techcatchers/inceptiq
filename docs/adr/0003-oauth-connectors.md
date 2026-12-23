# 0003 · OAuth connectors: one platform app per integration, one connection per project, tokens refreshed on use

**Status:** accepted, 13 Nov 2026
**PRD:** 04 §2–§3 and §6 · 05 §2 · 11 §4 · FR-1, FR-19, FR-20 · **Supersedes** [ADR 0002](0002-business-profile-and-github-connect.md) §1 (`connection`, `project_integration`), §3's `iq_github` config, §4's health and installation tokens, §6's storage, §8's key. The rest of 0002 stands.

## Context

The user's model (13 Nov): "Every integration will work in an oauth fashion only where the user authenticates the app with the required access and that integration is available to use for that particular project inside the org for everyone access to that project. Access and refresh tokens are stored in db with expiry checks on next usage requirement call which refreshes or reasks user to reconnect the integration app as expected. Business onboarding has to be as simple as possible." And: "keep this simple by enabling and disabling plugins, that's all." For GitHub they chose stored, refreshed user tokens over installation tokens minted from an app key.

Constraints: the ten rules (facades, no vendor names in `core/`, no silent fallbacks, read-only, ≤ 400 lines); tokens never reach a browser, a log, an error or a model; never a client's Anaplan tenant. Data is synthetic and the stack is local for now.

### What GitHub documents

| # | Fact | Source |
|---|---|---|
| G1 | A user access token lasts **8 hours** (`expires_in` 28800); its refresh token **6 months** (`refresh_token_expires_in` 15897600). Tokens expire only if the app keeps "User-to-server token expiration" on. | [Refreshing user access tokens](https://docs.github.com/en/apps/creating-github-apps/authenticating-with-a-github-app/refreshing-user-access-tokens) |
| G2 | **Refresh tokens rotate:** "Once you use a refresh token, that refresh token and the old user access token will no longer work." | G1's page |
| G3 | Exchange and refresh are one endpoint: `POST https://github.com/login/oauth/access_token`. Exchange: `client_id`, `client_secret`, `code` (+ `redirect_uri`). Refresh: `client_id`, `client_secret`, `grant_type=refresh_token`, `refresh_token`. A dead refresh token answers `bad_refresh_token`: "restart the web application flow". | [Generating a user access token](https://docs.github.com/en/apps/creating-github-apps/authenticating-with-a-github-app/generating-a-user-access-token-for-a-github-app); G1's page |
| G4 | "A user access token can only access resources that both the user and app can access", with only the permissions both have. No scopes are requested. | G3's first page |
| G5 | `GET /user/installations`: the app's installations the user can reach. `GET /user/installations/{installation_id}/repositories`: the repos in one that the user can read. Both paged (`per_page` ≤ 100), both with a user token. | [REST: GitHub App installations](https://docs.github.com/en/rest/apps/installations?apiVersion=2022-11-28) |
| G6 | **Authorize:** `GET https://github.com/login/oauth/authorize?client_id&redirect_uri&state`; `state` comes back with the `code`. **Install:** `https://github.com/apps/<slug>/installations/new?state=…` is documented to "return people back to that state after they install, authenticate, or accept updates". | G3's first page; [Sharing your GitHub App](https://docs.github.com/en/apps/sharing-github-apps/sharing-your-github-app) |
| G7 | With "Request user authorization (OAuth) during installation", GitHub starts the authorize flow right after an install and returns to the **first Callback URL** with a `code`; the Setup URL is unavailable. An `installation_id` in a return can be spoofed: check it with the user token. | G3's first page; [Registering a GitHub App](https://docs.github.com/en/apps/creating-github-apps/registering-a-github-app/registering-a-github-app); [About the setup URL](https://docs.github.com/en/apps/creating-github-apps/registering-a-github-app/about-the-setup-url) |

### What Anaplan documents (checked 12 Nov; the full table, F1–F11 and U1–U9, is in the prod notes)

| # | Fact | Source |
|---|---|---|
| A1 | OAuth clients exist only inside a tenant; a tenant security administrator creates one, of **one grant type**: authorization code (has a secret) or device (none; "disabled with single sign-on"). | [Create an OAuth 2.0 client](https://help.anaplan.com/create-an-oauth-20-client-0984a799-a667-4e70-8759-a134be32f48c) |
| A2 | JSON bodies. `GET {auth}/auth/authorize?response_type=code&client_id&redirect_uri&scope&state`; `POST {auth}/oauth/token`. Scope: `openid profile email offline_access`. | [Authorization code article](https://community.anaplan.com/discussion/156943/anaplans-authorization-code-grant-api-flow-a-seamless-app-to-app-authentication-option) |
| A3 | Hosts differ by region: us1 auth `https://us1a.app.anaplan.com`, API `https://api.anaplan.com`; eu3 `https://eu3.app.anaplan.com`, `https://eu3.api.anaplan.com`. | [URL, IP and allowlist requirements](https://support.anaplan.com/url-ip-and-allowlist-requirements-c8235c7d-8af2-413b-a9ff-d465978806b9) |
| A4 | Access tokens last **2,100 s**. Refresh tokens are per client: **non-rotatable** (never expires, reusable, a refresh returns no new one) or **rotatable** (single use; the chain ends 43,200 s after the first token by default). | [Rotate client secret](https://help.anaplan.com/rotate-client-secret-357f0086-5752-435b-a5bd-5eb6797ffc3f) |
| A5 | `GET {api}/2/0/users/me`, `/2/0/workspaces`, `/2/0/models`. A workspace administrator's token reads every model in the tenant. | [Retrieve your user](https://help.anaplan.com/retrieve-your-user-d5e7ae19-0a8a-44a7-a482-bdee7479e039); [Retrieve models](https://help.anaplan.com/retrieve-models-9287c44b-7383-4ff2-b6fb-da34d77c6017) |

Undocumented, checked on the real tenant below the cut line: PKCE, revocation, whether `http://localhost` is accepted as a callback, the body of a refused refresh (any 4xx but 429 means reconnect).

## Decision

### 1. Platform apps: ours, in `.env`

- **`IQ_PLUGINS_ENABLED`** (JSON list) is the only switch. A plugin not in it has no routes, no tile action and no tools.
- **Each enabled plugin reads our app from `IQ_PLUGIN_<ID>_*`,** parsed at boot by `loading.enable()` as built. A missing or unknown key fails boot; nothing falls back.
  - `github`: `APP_SLUG`, `CLIENT_ID`, `CLIENT_SECRET`. **No private key:** nothing mints a JWT, so `pyjwt` leaves `iq-github`.
  - `anaplan`: `APP_URL` (A3's auth host), `API_URL`, `CLIENT_ID`, `CLIENT_SECRET`. Both URLs must be `https` on `anaplan.com` (the archive's `anaplan_url`).
- **`IQ_PLUGIN_<ID>_MODE` is retired; boot rejects it.** `ConnectionConfig.mode` defaults to `live` and env may not set it. Recorded payloads are opened only by the testkit's contract tests.
- **The loader gives each key to the longest matching plugin ID,** so `anaplan` and `anaplan_cua` can both be installed (today's `_check_ids` refuses the pair).
- Businesses register nothing and enter nothing: they click Connect and sign in.

### 2. A connection belongs to one project

- **One row per (project, plugin):** `connection.project_id`, unique on (`project_id`, `plugin_id`). `project_integration` is folded in: `scope`, `enabled` and `sync` move onto the row. Nothing is shared across projects; a second project connects again.
- **The row is the authorizing user's grant:** `external_id` and `account` are that user in the system (GitHub user ID and login; Anaplan user ID and email), `created_by` the INCEPTIQ login.
- **Admins** (`app_role = admin`, 0002 §9) connect, reconnect, disconnect, set the scope and enable or disable. **Everyone else with access to the project uses it:** reads, agent tools, and "Sync now" for editors.
- **One gate, `require_project(project_id)`,** on every route and every tool binding. Today it passes any signed-in user of the org (0002 §2: no per-project membership); membership, when it exists, lands there only. Connections are only ever loaded by (`project_id`, `plugin_id`), so project A's row can't be reached through project B.

| Endpoint | Does |
|---|---|
| `GET /api/integrations` · `GET /api/projects/{pid}/connections` | Installed manifests with `enabled` · the project's rows, never a token; `resources` and `account` to admins only |
| `POST /api/projects/{pid}/integrations/{plugin_id}/connect` (admin) | → `{redirect_url}`. Also the reconnect. |
| `GET /api/integrations/{plugin_id}/callback` (admin) | One registered URL per plugin; the project rides in the cookie and the `state`. Always 302. |
| `PUT` · `DELETE /api/projects/{pid}/connections/{id}` · `POST …/{id}/refresh` (admin) | `{scope, enabled}` · deletes our row and its tokens · health and resources |

### 3. Tokens: on the row, checked at each use

- **Stored:** `access_token`, `refresh_token`, `expires_at`, `refresh_expires_at` (null when the system doesn't say). **Plaintext for now** (local, synthetic data); sealing at rest is in the prod notes. They are `SecretStr` in code and in no response model.
- **`core/integrations/tokens.py`, one function: `access_token(connection_id, *, rejected: SecretStr | None = None) -> SecretStr`.**
  1. Read the row. More than `REFRESH_SKEW_S = 300` left, and not `rejected`: return the stored token. No lock.
  2. Otherwise, in its own short transaction, **`SELECT … FOR UPDATE`** (`lock_timeout` 15 s). Re-read: if another caller already refreshed (time left, and the stored token isn't `rejected`), return that.
  3. `refresh_expires_at` passed, or no refresh token: go to 5 without a call.
  4. `plugin.refresh_tokens()`: **one attempt, 10 s.** Store what comes back (a `None` refresh token keeps the stored one, A4), commit, log `plugin.token_refreshed`.
  5. **Refused (`AuthError`):** set `health = needs_reconnect`, commit, raise `ReconnectNeeded`. The API answers 409 `reconnect_needed`; a job fails without a retry.
- **Why the lock:** rotating refresh tokens work once (G2, A4), and the api and the worker both use them. It is the one transaction that spans a network call.
- **A 401 on a token we thought fresh:** the plugin calls again with `rejected=<that token>`, once.
- **No background refresh, no in-process cache.** A timeout or 5xx on refresh raises `UpstreamError` and changes nothing.
- **Reconnect** is the connect flow again: it overwrites the row's tokens, account and health, and keeps the scope.

```mermaid
sequenceDiagram
    autonumber
    actor A as Admin (browser)
    actor U as Project user or agent
    participant C as INCEPTIQ core
    participant P as plugin
    participant V as Vendor
    A->>C: POST /projects/{pid}/integrations/{plugin}/connect
    C-->>A: redirect_url + iq_connect cookie (nonce, project)
    A->>V: sign in, approve (GitHub: pick repos)
    V-->>A: 302 callback?code&state
    A->>C: GET callback
    C->>C: recompute state (server key, nonce, user, plugin, project). Wrong: 302 error=state, nothing exchanged
    C->>P: finish_connect(code)
    P->>V: exchange code (one attempt), read the user
    C->>C: upsert connection: tokens, expiries, account, health ok
    C-->>A: 302 /integrations/ (scope step)
    U->>C: read through the project's connection (require_project, then access_token())
    alt more than 5 minutes left
        C->>P: verb(token)
    else expired or near it
        C->>C: SELECT … FOR UPDATE, re-check
        C->>P: refresh_tokens()
        P->>V: POST token endpoint (refresh_token)
        alt refreshed
            C->>C: store the new tokens and expiries, commit
            C->>P: verb(token)
        else refused, or the refresh token expired
            C->>C: health = needs_reconnect, commit
            C-->>U: 409 reconnect_needed (admins: Reconnect; others: "ask an admin")
        end
    end
```

### 4. GitHub: a GitHub App, read with the user's token

- ~~**Connect goes to authorize first** (G6)~~ (**superseded for GitHub, 19 Nov:** see the amendment below; still how a plugin that starts at authorize connects): `https://github.com/login/oauth/authorize?client_id&redirect_uri&state`. The callback exchanges the code (G3, one attempt), then reads `GET /user` and `GET /user/installations` (G5).
  - **No installation yet:** the callback stores nothing and redirects once to `…/installations/new?state=…` (`Stage.INSTALL`). The user picks repos on GitHub; G7 returns them through the same callback with a new `code`. So one click covers a first install, an app already installed, and a reconnect.
  - **Installed:** store the row and open the project's repo picker.

> **Amended 19 Nov: GitHub connects at the install page**.
>
> - **Why:** under authorize-first, GitHub skips its authorize screen for a user who already authorized the app, so Reconnect and connect-again never showed the repo choice.
> - **Flow:** a plugin that sets the SDK's `Plugin.connect_starts_at_install` (GitHub does) starts connect, reconnect and connect-again at `Stage.INSTALL` (`core/api/connect.py`): `…/installations/new?state=…`. There the user installs the app or, if it's already installed, configures its repos and presses Save. GitHub returns to the Setup URL (our callback) with `setup_action=install` or `update` and no `code`. `service.judge` sends such a return, with the `install` cookie present, once to authorize (`REVERIFY`, whether `state` is right, wrong or missing). Authorize comes back with a `code` and our `state` (`Stage.VERIFY`), and the callback exchanges it as before. GitHub skips the authorize screen for a user who already authorized. An `update` return with no connect cookie of ours still exchanges nothing (`UPDATED`). `installation_id` is still never trusted (G7): resources come from `GET /user/installations` with the user token (G5).
> - **G7 still holds** for plugins that start at authorize (Anaplan, the toy). For GitHub it no longer applies, because its precondition is now switched off.
> - **What GitHub documents** ([About the setup URL](https://docs.github.com/en/apps/creating-github-apps/registering-a-github-app/about-the-setup-url)): the Setup URL receives users after an install and, with **Redirect on update**, after an update, which includes adding or removing a repo. "Request user authorization (OAuth) during installation" disables the Setup URL. `state` on `installations/new` passes through (G6).
> - **The GitHub App's settings, in every environment:**
>   - the Callback URL stays first;
>   - "Request user authorization (OAuth) during installation" is **unticked**;
>   - the **Setup URL** is the same callback address;
>   - **Redirect on update** is ticked;
>   - user-to-server token expiration stays on (G1, §4's missing-refresh rule).
> - **Risks, pending the live check:**
>   1. **Configure's Save may be disabled when nothing changes.** If it is, an admin who reconnects without changing repos is left on GitHub's settings page and never returns. That is the stall the old row 4 rejection named. Fallback if confirmed: a product call (open question 5).
>   2. Whether `state` survives on an `update` return. It isn't required: the cookie's `INSTALL` stage alone earns the one re-authorization.
>   3. The Setup URL page says it "is different from the callback URL". Using one address for both is untested.
>   4. A first connect now shows two GitHub screens (install, then authorize), not one.
>   5. An org-owned install by a non-owner still returns `setup_action=request` (`PENDING`), unchanged.
>
>   The live check is task 0 (`plugins/github/tests/test_live.py`): a first install, a reconnect that changes repos, a reconnect that changes nothing, and connect-again after a disconnect.
- **`state` is 0002 §4's,** with the project added: `HMAC-SHA256(server_key, "<nonce>:<user>:<plugin_id>:<project_id>")`, the nonce and project in the `iq_connect` cookie, `server_key` from config as built. 0002's `judge()` stays, including its fallback for an install return that carries no `state`.
- **Resources** are every repo of every installation the user can reach (G5), `ref = owner/name`. Every read sends the user token (G4). **Health** is `GET /user/installations`: none left means `failed`. `manage_url` is the app's install URL.
- **A missing `refresh_token` at exchange** (expiration switched off on the app, G1) is an `AuthError`: we don't store a token that never expires.
- **Read-only:** the app has Contents: read and Metadata: read only, and a user token can't exceed the app (G4). `writeback` isn't overridden.
- Registration is 0002 §8 without the private key.

### 5. Anaplan: the same pattern, our tenant's client, authorization code only

- **Plugin `anaplan`** (`plugins/anaplan/iq_anaplan/`, from the archive), beside `anaplan_cua`. Connection only: `health`, `resources` (workspaces and models), one `Node(kind="model")` per model in scope.
- **Authorization code:** the client is ours, in our org-owned tenant; the callback is `IQ_PUBLIC_URL/api/integrations/anaplan/callback`. It runs through §2's routes and §3's tokens with no core code of its own. Identity is `users/me`.
- **The device grant is not built.** It costs a table (`connect_flow`), two routes, `flows.py`, a polling screen and its tests, for a second way to do the same thing; a client has one grant anyway (A1). It moves above the line only if the tenant refuses an `http://localhost` callback.
- **Register the client as non-rotatable** (A4): no 12-hour chain expiry. Rotatable still works: a refused refresh asks for a reconnect.
- **Never a client's tenant:** the UI shows the connected user and tenant before the scope step. ~~The authorizing user should be a non-admin with the sandbox models only (A5).~~ **Changed by ADR 0006 §8:** reading a model's structure needs a workspace administrator, so the authorizing user is one; the project's scope and a path allow-list keep every read inside the models chosen.

### 6. Schema: migration `0002`, on `0001` (0002's graph tables become `0003`)

| Table | Change |
|---|---|
| `connection` | + `project_id uuid NOT NULL` → `project` (cascade). + `access_token text`, `refresh_token text`, `expires_at timestamptz`, `refresh_expires_at timestamptz`, all nullable. + `scope jsonb`, `enabled boolean`, `sync jsonb`, `plugin_version text`, as they were on `project_integration`. Unique (`project_id`, `plugin_id`) replaces (`org_id`, `plugin_id`, `external_id`). `health` also allows `needs_reconnect`. |
| `project_integration` | Dropped. |
| Existing `connection` rows | Deleted: they have no project and no token. Reconnect. |

### 7. `.env.example` (against the committed file)

- **Remove:** `IQ_PLUGIN_GITHUB_MODE`, `IQ_PLUGIN_GITHUB_PRIVATE_KEY`, and the comment lines about `_MODE` and the key.
- **Add:** `IQ_PLUGIN_ANAPLAN_APP_URL`, `IQ_PLUGIN_ANAPLAN_API_URL`, `IQ_PLUGIN_ANAPLAN_CLIENT_ID`, `IQ_PLUGIN_ANAPLAN_CLIENT_SECRET`.
- **Keep:** `IQ_PLUGINS_ENABLED`, `IQ_PLUGIN_GITHUB_APP_SLUG`, `_CLIENT_ID`, `_CLIENT_SECRET`. Boot rejects the two removed keys when `github` is enabled.

### 8. What the screens must cover

1. **The connection page:** "Connected as `<account>` by `<login>` · access refreshes automatically". When `needs_reconnect`: a banner, with **Reconnect** for admins and "Ask an admin to reconnect" for everyone else. No token expiry is shown.
2. **The store and the project's list:** each tile is per project (not connected · connected · reconnect needed · not enabled in this deployment). "Projects using this connection" goes; a second project shows its own Connect.
3. **GitHub:** leaving for GitHub, the "install on your repos" hop, back to the repo picker. The "Your GitHub App" step never appears.
4. **Anaplan:** "Sign in to Anaplan", the return with `denied`, `state` or `unverified`, then "Connected as `<email>` · tenant `<id>`" before the model picker. The device-code screen is parked with the grant (its draft is in the prod notes).

## Rejected / later

| # | Alternative | Why not |
|---|---|---|
| 1 | Per-org integration apps, sealed secrets, RLS, Secret Manager, ephemeral index jobs | **The production layer, parked.** Not repeated here. |
| 3 | Optimistic refresh without the lock | Two callers would spend one rotating token; the loser's connection dies. |
| 4 | Installation tokens from the app's key (0002 §4) | Stored user tokens were chosen. It also needs a private key in env. |
| 4 | ~~Start at the install URL (0002)~~ **Adopted for GitHub, 19 Nov** (§4's amendment) | ~~An already-installed app shows its settings page and never returns, so reconnect and a second project would stall.~~ With **Redirect on update** ticked and OAuth-during-installation unticked, a Save on the settings page returns through the Setup URL. It may still stall if Save is disabled when nothing changes (pending the live check). |
| 4 | PKCE | The client is confidential and `state` is server-keyed; the install hop can't carry a challenge. |

## Consequences and changes

- A connection reads **what its authorizing user can read** inside what the app was granted. If that person leaves the GitHub org or the Anaplan tenant, the connection needs another admin to reconnect.
- GitHub tokens are no longer minted per repo: project isolation rests on the effective scope (0002 §6) and §2's gate. A later write permission on the app would reach every stored token.
- Disconnect deletes our tokens; it revokes nothing at the vendor. The page says where to revoke.
- A reply lost during a rotating refresh can't be recovered: the next use asks for a reconnect.
- Unverified until the first real run: a `ghu_` token as the Basic password for a git clone (0002 §7); GitHub's ten-tokens-per-user limit, documented for OAuth apps, when one person connects many projects.

- **Dependencies:** none new; `pyjwt` leaves `iq-github`. **Log events:** one new, `plugin.reconnect_requested` (PRD 16 §3); `plugin.connected`, `plugin.token_refreshed` and `plugin.health` were already registered. **Migration:** §6. **Contracts:** `iq_anaplan` joins the import-linter lists.

## As built

Where the code departs from the text above:
- **Three stages, not two:** `authorize` (connect) may hop once to `install` when nothing is installed; an `install` return without our `state` may re-authorize once (`verify`); `verify` earns nothing. The stage is in the `state` MAC, so a state minted for one stage never passes another's cookie. A plugin failure during a hop answers `error=unverified`.
- **SDK shape:** `finish_connect` returns one `ConnectResult`, or `None` for "authorized, nothing installed", which sends the user to `begin_connect(install=True)`; `install` replaces `verify_only`. `ConnectResult.hinted` and core's `choose()` are gone (one row per project). `ConnectResult.tokens` is a `Grant` (a refresh token required), made only by `granted()`, which raises `AuthError` without one: that is the one place the rule lives. `ConnectResult.tenant` names the account or tenant signed in to, when the system has one. `refresh_tokens` belongs to the connect flow: `validate_plugin` requires `begin_connect`, `finish_connect` and `refresh_tokens` together or none. `TokenSource` is `(*, rejected=None)`.
- **Plugins keep only their URLs and payload models:** `HttpClient.request(tokens=)` sends the bearer token and, after a 401, asks once with `rejected=` and retries once; `fixed_token()` serves a connect's one token; `token_client()` is the token-endpoint client (one attempt, `TOKEN_TIMEOUT_S` = 10 s, which core's refresh uses too).
- **`tokens.access_token(registry, connection_id, *, rejected=None, sessions=None)`,** plus `source()` that binds it for a row. Every use after a refused refresh raises `ReconnectNeeded` without a call, and a later health check never overwrites `needs_reconnect` (`record_health` skips such a row): only a reconnect clears it.
- **`require_project` lives in `core/integrations/service.py`** (below `core.api`, so a later tool binding can use it); routes reach it through `CurrentProject`, and `ProjectAccessError` answers 404. There are no tool bindings yet (`VerbSpec.call` is still keyless); `service.open_connection` is the one way to open a stored row with its token source.
- **`connection` keeps `org_id`,** taken from the project at upsert, and gains `created_at`, `tenant`, `reconnect_requested_by` and `reconnect_requested_at` (all in migration 0002). `plugin_version` is NOT NULL. `account` and `tenant` go to admins only; `external_id` and `config` are never sent. Anaplan's tenant is its customer ID: `users/me` carries no customer name.
- **The reconnect request** (§8.1's "ask an admin"): `POST /api/projects/{pid}/connections/{cid}/reconnect-request`, any signed-in role with project access (the gate lets viewers make this one POST), only while `needs_reconnect` (409 otherwise), 204 and idempotent per caller, overwriting who and when; `ConnectionOut.reconnect_request {by, at}` shows it to everyone; a reconnect clears it; `plugin.reconnect_requested` is logged (registered in PRD 16 §3).
- **No token in a database error:** the engine sets `hide_parameters`, and a refused connection or token write raises `StorageError` naming only the constraint or column, raised outside the `except` so the driver's error (whose `DETAIL` quotes the row) isn't even its context.
- **GitHub has no per-connection config** (`installation_id` is gone: resources span every installation the user can reach). `manage_url` is the app's install URL. `app_slug` and `client_id` are required fields, so boot names each missing key.
- **Boot messages:** a missing or empty required setting fails with `set IQ_PLUGIN_<ID>_<KEY>, … in the environment (.env)`; `IQ_PLUGIN_<ID>_MODE` and any unknown key (`_PRIVATE_KEY`) fail with "remove this line".
- **Errors are RFC 9457** for every error a route or the auth gate raises (the gate's 401, 403 and 503, with `loginUrl` as an extension member for vendor auth); a dead authorization is 409 with `type` `reconnect_needed`. An unhandled exception is still Starlette's plain-text 500.
- **Added on request while building:** `IQ_PLUGINS_ENABLED` takes `crm,erp` or a list (`["crm"]`, `['crm']`), empty is none. **Local only** (`AuthSettings.is_local`: `ENVIRONMENT=development` exactly, so GCP's `dev` and `demo` are not local, though `dev` stays development for auth): CORS echoing any origin with credentials, and an optional `IQ_PUBLIC_URL`, replaced by each request's origin (`X-Forwarded-Proto`/`-Host`, else the request; a bad one is 400). Anywhere else `IQ_PUBLIC_URL` is required at boot (Terraform sets it from `var.domain`) and headers are never read. The origin is mixed into the `state` MAC rather than stored in the cookie: a callback on another origin than its connect fails `state`, and every redirect uses the request's own origin, never one a cookie could supply. Compose no longer pins `IQ_PUBLIC_URL`.
- **Anaplan:** the refresh always sends the client secret; Anaplan states no refresh-token lifetime, so `refresh_expires_at` stays null. `begin_connect` ignores `install` (nothing to install).
- **Core's token and route proofs run on the toy plugin** (`iq_toy.TOKENS`, a token endpoint that rotates refresh tokens): `core/integrations/tests/test_tokens.py` (the skew, the lock and its proof, timeouts, two connections waiting on one row lock) and `core/api/tests/test_reconnect.py`. The plugins keep thin GitHub- and Anaplan-specific tests.
