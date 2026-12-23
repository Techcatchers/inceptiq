# 0019 · Azure DevOps Repos: a second code integration, by Microsoft sign-in or a personal access token

**Status:** accepted, 27 Nov 2026
**PRD:** 04 §2.1, §3, §4, §6 · 05 (connection) · 13 §5 · **Builds on** ADR 0001 (SDK), 0003 (OAuth, one connection per project, refresh on use), 0005 and 0018 (the code index and its keys), 0013 §2 (the credentials flow) · **Migration:** none

## Context

- **The user:** add Azure DevOps Repos beside GitHub. Offer two sign-ins side by side:
  1. **Microsoft Entra ID OAuth, the primary route.** Azure DevOps' own OAuth apps closed to new registrations in April 2025, so this is a multi-tenant Entra app registered in the deployment's own tenant, authority `organizations`, resource `499b84ac-1321-427f-aa17-267ca6975798`, plus `offline_access` for refresh. Our app goes in `.env` as GitHub's does: `IQ_PLUGIN_AZURE_DEVOPS_CLIENT_ID`, `IQ_PLUGIN_AZURE_DEVOPS_CLIENT_SECRET`.
  2. **A personal access token (PAT), the fallback.** It has Code (Read) scope and is pasted by an admin in a form, the way ADR 0013's database connect works. Saving verifies it.
- **Why both:** an org's Entra tenant may need an admin's consent that the person connecting can't give. OAuth stays primary because of our connector rule: one-click connectors, and businesses never paste app keys.
- **The example repo** in this ADR is `https://dev.azure.com/kestrel-co/Order%20To%20Cash/_git/Order%20To%20Cash`. Project and repo names may contain spaces. It is read-only, like every system of record.
- **Verified:** an Entra access token for this resource, from the Azure CLI's sign-in, sent as `Authorization: Bearer`, gets 200 on `GET https://dev.azure.com/<org>/_apis/git/repositories?api-version=7.1`. So the org is Entra-backed and Bearer works for REST. Our own app's consent in a tenant is **not** verified: the Azure CLI is a pre-consented Microsoft first-party app, and we must not reuse its client ID.
- **What exists:**
  - **The manifest.** `Manifest.auth` is one value. The SDK's `_connect_errors` allows the three OAuth calls (`oauth2`) or `verify_credentials` (`db_credentials`), never both.
  - **Core's two places that tell the routes apart:**
    - `credentials._check_fields` refuses any plugin whose auth isn't `db_credentials`.
    - `service.open_connection` picks between tokens and stored secrets by the manifest's `auth`.
  - **Every stored connection opens through `open_connection`:** sync, tickets, plans, tables and health.
  - **A row records its route already.** `upsert_connection` writes every column on each connect. So an OAuth connect leaves `secrets` and `details` null, and a credentials connect leaves the tokens null and always writes `details`. `ConnectionRow.details` is documented as "a credentials connection's facts; `None` for OAuth", and `ConnectionOut.credentials` is non-null exactly then.
  - **The ref shape.** `workspace.repo_dir` is the only place that assumes `owner/name`: it splits on `/` and checks each part against `[A-Za-z0-9._-]+`, so a space fails. Its path is also the ADR 0018 object key (`…/<owner>__<name>/<commit>/…`), and the cache sweep globs `*/*/*__*`.
  - **Refs as labels.** A ref is shown to people and to models: `call_detail` uses `label=s.object`, and `repo_map.render(s.object, …)`.
  - **`Plugin.line_url(ref, sha, path, …)`** gets no connection config, so a ref must hold everything a link needs.

## Decision

### 1. One plugin, two routes: `fallback_auth` in the manifest (Q1)

- **Manifest.** Add an optional field, `fallback_auth: Auth | None = None`. The validator allows only `api_key`, and only beside `auth = "oauth2"`. Add one property, `Manifest.takes_credentials`, which is true when `auth is db_credentials` or `fallback_auth is api_key`. This plugin declares `auth = "oauth2"` and `fallback_auth = "api_key"`.
- **SDK contract (`validate._connect_errors`).** A plugin with `fallback_auth` writes the OAuth three **and** `verify_credentials`. Every other rule stands: `db_credentials` writes `verify_credentials` alone, and no other auth writes it.
- **Core: three small edits, no vendor named.**
  - `credentials._check_fields` accepts a plugin where `manifest.takes_credentials` is true. Today it accepts `db_credentials` only. The route, the form, `_stored` and `_details` are reused unchanged. `service.pin` passes config with no `host` unchanged, so the address guard never runs for this plugin.
  - `service.open_connection` decides **per row**: a plugin whose auth is `db_credentials`, or a row whose `details` isn't null, opens with its stored secrets. Every other row opens with core's token source. The existing invariant becomes the rule, and a core test pins it (§9).
  - The OpenAPI schema and `web/lib/api/schema.d.ts` regenerate for the new manifest field.
- **Which route a row used:** `details` is null for OAuth and set for the PAT. No column and no migration. Each connect writes every column, so switching routes in either direction clears the other route's tokens or secrets. The web reads the same fact from `ConnectionOut.credentials`.
- **The plugin's models:**
  - `AzureDevopsConfig`:
    - `client_id`;
    - `sign_in_tenant`, default `organizations` (see below);
    - `organization: str | None`, a `connection_field` the PAT form gives. It accepts the bare name or a pasted `https://dev.azure.com/<org>/…` URL, which it reduces to the name.
  - `AzureDevopsCredentials`:
    - `client_secret`, from the deployment;
    - `pat: SecretStr | None`, a `connection_secret`.
  - **Choosing the route:** `open()` uses the PAT when `pat` is set, otherwise core's token source. The two never meet: core passes either stored secrets or tokens, never both.
- **The `sign_in_tenant` setting.** It is one optional setting, `IQ_PLUGIN_AZURE_DEVOPS_SIGN_IN_TENANT`, which must be `organizations` or a tenant GUID. With `organizations`, Entra issues the token from the user's home tenant. A guest in another org's tenant would then get a token that org refuses. Setting the GUID fixes that without a code change.
- **Refresh and reconnect, per route:**

  | | OAuth (Entra) | PAT |
  |---|---|---|
  | Stored | access and refresh tokens, expiry (ADR 0003 §3) | `secrets.pat`; `details.secrets_set` (who pasted it, when) |
  | Renewal | refreshed on use; Entra rotates the refresh token, and core's row lock already handles rotation | none: it lasts until the date the admin chose, at most a year, or shorter by org policy |
  | When it dies | a refused refresh sets `needs_reconnect`; non-admins can ask an admin (ADR 0003) | a 401 is `AuthError`; health stores `failed` with `health_code = auth_refused`, as a refused database password does (ADR 0013 §9); jobs fail; the admin pastes a new token |
  | Expiry warning | none needed | none possible: reading a PAT's `validTo` needs the `vso.tokens` scope, which a Code (Read) token lacks |

  **Why the PAT doesn't use `needs_reconnect`:** that would need a per-plugin branch in `service.refresh`, or a change to ADR 0013's database semantics. The admin's action is the same either way: give access again.
- **The PAT's costs, named for the user:**
  - The admin renews it by hand.
  - It has no refresh.
  - It needs a new paste when it expires or is revoked, and INCEPTIQ learns of either only at the first 401.
  - INCEPTIQ can't check its scopes, so a broader PAT is accepted. Our code still only reads (§4).
  - It is stored in plaintext on the row, like the database password; sealing at rest is parked with the production layer (ADR 0003).
  - It reads as the person who made it.

  The ADR and the form's copy both say it is a fallback.

### 2. The ref: `org/project/repo`, and one change to `workspace.repo_dir` (Q2)

**No option needs zero core change.** Option (a), a `project/repo` ref with the org in config, still fails `workspace.part()` on the space in "Order To Cash". It also leaves `line_url` without the org it needs, because `line_url` gets no config. So:

- **The ref is `<org>/<project>/<repo>`, with names as Azure DevOps shows them, spaces kept.** Example: `kestrel-co/Order To Cash/Order To Cash`.
  - It is the label people and models see.
  - `line_url` and `checkout` rebuild every URL from it.
  - No part can hold `/`, because Azure DevOps forbids it in org, project and repo names.
- **`workspace.repo_dir`:**
  - A ref that is a safe `owner/name` keeps today's directory, `<owner>__<name>`. GitHub's paths and ADR 0018 keys are byte-identical, so nothing re-indexes and no object is orphaned.
  - Any other ref gets `_ref__<first 32 hex of sha256(ref)>`. A GitHub login can't start with `_`, so the two never collide. The name still matches the sweep's `*/*/*__*`, and Purge's prefix ends in `/`.
  - `Note:` comment. Nothing parses a directory name back into a ref (checked: `index_store`, `sync`, `repos()`).
- **No org picker.** With the org in the ref, one OAuth connection lists the repos of every org the account reaches (profile, then accounts; §4). The scope step groups them by `<org> / <project>`, so nobody picks an org. The PAT route reads the one org typed in the form.
- **Cost:** a renamed project or repo shows as "access removed" in the scope (ADR 0003's `missing`), and an admin picks it again. GUID refs would survive a rename, but they would show as GUIDs wherever a ref is a label (rejected, below).

### 3. Microsoft sign-in

- **Authorize:** `GET https://login.microsoftonline.com/{sign_in_tenant}/oauth2/v2.0/authorize` with:
  - `client_id`, `response_type=code`, `response_mode=query`, `redirect_uri`, `state`;
  - `prompt=select_account`, so a reconnect can switch accounts;
  - `scope`.
  - `connect_starts_at_install` stays false.
- **Exchange and refresh:** `POST …/oauth2/v2.0/token` (form) through `token_client`, one attempt. A 400 or 401 (`invalid_grant`, `invalid_client`) is `AuthError`. The exchange must return a refresh token (`granted()`). Entra sends no refresh expiry, so `refresh_expires_in` is `None`.
- **Scope, recommended:** `499b84ac-1321-427f-aa17-267ca6975798/vso.code 499b84ac-1321-427f-aa17-267ca6975798/vso.profile offline_access`. This is an open question for the user (Q-1).
  - Microsoft's scope table says Entra apps use the same Azure DevOps scopes as the old OAuth apps.
  - It lists `user_impersonation` as "full access … very powerful".
  - With `vso.code` (read) and `vso.profile` (accounts), the OAuth route is read-only **by the grant**, as GitHub's app is. Without them it would be read-only only by our code.
  - Low-privilege scopes are also likelier to pass a tenant's user-consent policy.
  - If task 0 shows `git fetch` or the accounts call refused under them, use the user's `user_impersonation`, as briefed.
- **`finish_connect`:**
  - **The profile:** `GET https://app.vssps.visualstudio.com/_apis/profile/profiles/me?api-version=7.1` gives `id` → `external_id` and `emailAddress` (else `displayName`) → `account`.
  - **The orgs:** `GET https://app.vssps.visualstudio.com/_apis/accounts?memberId={id}&api-version=7.1` gives them, with their names joined → `tenant`.
  - **No orgs:** `AuthError`, so the web shows its failure step with the PAT link (§11).
  - **`manage_url`:** `https://myapplications.microsoft.com/`.
  - **Scopes:** the token response's `scope`.

### 4. The REST calls: api-version 7.1, GET only (Q3)

Every client sends `Accept: application/json`, `User-Agent: INCEPTIQ` and `X-TFS-FedAuthRedirect: Suppress`. Without that header a bad credential can come back as a 203 or 302 sign-in page instead of a 401. A 203, or a 2xx body that isn't JSON, is `AuthError` anyway. The SDK never follows a redirect.

| Call | Use |
|---|---|
| `GET https://app.vssps.visualstudio.com/_apis/profile/profiles/me` and `…/_apis/accounts?memberId=` | OAuth only: `finish_connect`, `health` (ok when at least one org) and the org list for `resources` |
| `GET https://dev.azure.com/{org}/_apis/connectionData` | PAT only: `authenticatedUser.id` and `providerDisplayName`, for `verify_credentials`' `external_id` and `account`. Task 0 checks it answers under Code (Read). If it doesn't, `external_id` is the org's name and `account` reads "personal access token" (decided here, not a fallback at run time). |
| `GET https://dev.azure.com/{org}/_apis/git/repositories` | **`resources`**: one call an org, all projects, no paging. Each repo has `id`, `name`, `project.name`, `defaultBranch` and `isDisabled`; repos with `isDisabled` are skipped. **PAT `health`** is this call. **`verify_credentials`:** a 404 is `ConfigError` on `organization`, worded inline; a 401 is `AuthError`, worded `auth_refused`. **OAuth:** an org that refuses with 401 or 403 (another tenant, conditional access) is skipped, and `health.detail` counts the skipped orgs. |
| `GET https://dev.azure.com/{org}/{project}/_apis/git/repositories/{repo}` | **`checkout` and `export_config`.** `defaultBranch` is `refs/heads/<x>`. An empty repo has none, which is `UpstreamError(None, "the repository is empty")` for that ref's sync. |
| `GET …/repositories/{repo}/refs?filter=heads/<x>` | **The default branch's head.** The filter is a prefix match, so take the entry whose `name` equals `refs/heads/<x>` exactly, and its `objectId` (40 hex) is the SHA. Also the `repo` node's `source_version` in `export_config` (`never-pushed` when empty). |

- **`resources()` attrs:** `project_name` (`<org> / <project>`, already in `SHOWN` for non-admins), `repo`, `default_branch` (short, or null) and `web_url`.
- **`revision` isn't written:** code syncs compare the checkout's SHA, as GitHub's do.
- **Quoting:** each name is a path segment, `quote(name, safe="")`, so a space is `%20`.
- **Clone URL:** built, never taken from `remoteUrl`, which carries `<org>@` as userinfo. It is `https://dev.azure.com/{q(org)}/{q(project)}/_git/{q(repo)}`, so the demo's is `…/Order%20To%20Cash/_git/Order%20To%20Cash`.
- **Read-only:** a source's `_get` is the only method that sends to Azure DevOps. Microsoft's token POST is the plugin's only other request, and it goes to the identity platform, not the system of record. Git only fetches (`workspace`'s safety options are unchanged).

### 5. Git auth headers (Q4)

`Checkout.auth_header` is a `SecretStr` holding the whole header line, built just before it is returned:
- **OAuth:** `Authorization: Bearer <token>`, from core's token source after the REST calls, as GitHub does it, so a refreshed token is the one git gets.
- **PAT:** `Authorization: Basic <base64(":" + pat)>`. The REST calls send the same header, built per request from the `SecretStr`. Neither is ever logged, put in a URL, or put in an error.

Task 0 confirms `git ls-remote` with each header on the demo URL, including `http.followRedirects=false`.

### 6. Owners and authors (Q5)

- **`owners_paths = []`.** Azure DevOps has no CODEOWNERS; its required reviewers are branch policies, which we don't read. A stray `.github/CODEOWNERS` would name GitHub handles, which match nobody here.
- **`noreply_domain = None`.** Azure DevOps has no no-reply addresses, so commits carry real emails.
- **Impact's "who owns it"** shows the repo's recent authors from git history (365 days), matched to people by email hash (ADR 0007). An unmatched author gets the one-time author question.
- **For the demo:** add the team's commit emails to people's identities, or answer the author questions once.

### 7. `line_url` (Q6)

Pure, from the ref:

`https://dev.azure.com/{q(org)}/{q(project)}/_git/{q(repo)}?path=/{q(path, safe="/")}&version=GC{sha}&line={start}&lineEnd={end or start}&lineStartColumn=1&lineEndColumn=1&lineStyle=plain`

- It is `None` unless the ref has exactly three non-empty parts and `sha` is 40 lowercase hex.
- With no `start`, the URL stops after `version`.
- The query is built with `urlencode(…, quote_via=quote, safe="/")`.

### 8. Vendor names (Q7)

**Where vendor names appear:**
- **"Azure DevOps", "Microsoft" and "Entra"** are only in `plugins/azure_devops/`, `.env.example`'s comments and `web/features/integrations/catalog.ts`'s copy.
- **The token form's words** are in its component, under `web/features/integrations/`, the same as the database form's.
- **Core's diff names none.**
- **Core's tests** use a fake plugin with a fallback route and a three-part ref.

### 9. Tests (Q8)

**`plugins/azure_devops/tests/`**, mirroring GitHub's:
- **`test_contract.py`** (the SDK's `PluginContract`, recorded mode).
- **`test_settings.py`:**
  - it boots with the two keys;
  - a missing key is named;
  - `sign_in_tenant` accepts only `organizations` or a GUID.
- **`test_live.py`**, on a fake HTTP server like `fake.py`:
  - **Connect:** the authorize URL; one exchange; refresh rotates; a dead refresh is `AuthError`; no orgs is `AuthError`.
  - **Reading:** `isDisabled` skipped; an empty repo; the refs filter's exact match; a 203 and a 401 are `AuthError`; an org's 403 is skipped and counted.
  - **Checkout:** its Bearer and Basic headers appear in the header only; the clone URL is quoted with spaces.
  - **The PAT form:** `verify_credentials` (404 → `organization`, 401 → `AuthError`); the org taken from a pasted URL.
  - **Read-only:** the fake sees only GETs to Azure DevOps' two hosts.
  - **`line_url`** cases.
- **`test_routes.py`:**
  - an OAuth connect stores tokens with null `details`;
  - the credentials route stores `pat` and `details` and reads the resources;
  - switching routes either way clears the other route's tokens or secrets;
  - a refused PAT stores `failed` / `auth_refused`.
- **`test_live_real.py`**, marked `live`: with `IQ_TEST_ADO_ORG` and `IQ_TEST_ADO_PAT` from the environment, it lists the demo repo and runs `git ls-remote` at its head. Never in CI.

**Core and the SDK:**
- the manifest validator (`fallback_auth` only `api_key`, only beside `oauth2`);
- the contract rule (a fallback plugin writes all four calls);
- `open_connection`'s per-row choice;
- `_check_fields` accepting a fallback plugin;
- `repo_dir`: GitHub refs keep their exact path (regression), a three-part ref with spaces gets the digest directory, and the sweep and Purge find it.

**No paid eval:** no agent, prompt or model changes.

### 10. Indexing our own repo (Q9)

- **Nothing deny-listed is in git.** `git ls-files` holds `.env.example` and no `.env`, and nothing under `evals/datasets/sealed/` (only `evals/datasets/e4/dev.jsonl`). gitleaks and `detect-private-key` run on every commit.
- **One gap:** `.gitignore` doesn't list `evals/datasets/sealed/`, so a careless `git add -A` could push the answer key to the remote we now index. **Add the line** (task 1).
- **What else the agents will read:**
  - INCEPTIQ's own Python and TypeScript, including the agents' code, eval runners, test fixtures and the strings in them. Among those are the Evaluation set's injection traps, built by code (ADR 0012 §12).
  - Slices reach models as delimited data, never as instructions (PRD 14), which is the case those traps test.
  - The eval runs read fixtures, not the live index, so no eval score is contaminated.
- **No exclusion is needed for safety.** A per-connection path exclude, such as "skip `evals/`", is a later item if the demo's Impact gets noisy.
- **Size:** about 2,200 tracked files and a 77 MB pack. That is well inside ERPNext, which already indexes. The sync reads the default branch's head, so branch work shows only after it merges.

### 11. The UI

This is a small change inside the approved connect flow.

- **Catalog:** an `azure_devops` entry (category `code`).
  - **Copy:** "Indexes code and commit history to find what a change touches and who has worked on it".
  - **Sign-in line:** "Sign in with Microsoft · or a personal access token".
  - **`signInWith: "Microsoft"`**, so the step reads "Sign in with Microsoft".
  - **`token`** copy for the fallback.
  - **`reads`:**
    - repos, grouped by `project_name`, `item.name` `repo`;
    - an account labelled Organization or Organizations;
    - **no "all" option.** One sign-in reaches every repo the person can read across orgs, so the admin picks.
- **The sign-in step:** a quiet text link under the grants, "Use a personal access token instead". It swaps the card's body for a two-field form:
  - **Organization**, with the hint "the name after dev.azure.com/";
  - **Personal access token**, a password field, with the hint "Create one under User settings, Personal access tokens, with Code (Read) only".
  - The form says it's for when Microsoft sign-in isn't available, and that INCEPTIQ can't renew the token.
  - **Buttons:** "Back to Microsoft sign-in" and **Save and test**, which reads "Testing" while it saves. It posts through `postCredentials`.
  - **Refusals, in our words:**
    - `auth_refused`: "Azure DevOps refused this token. Check it's for this organization, has Code (Read) and hasn't expired."
    - the inline `organization` field: "No organization by that name."
    - `unreachable`: "Azure DevOps didn't answer. Try again."
- **The failure step** (denied or unverified) offers the same link, with "If your organization needs an administrator to approve INCEPTIQ, use a personal access token instead."
- **The connection page, for a PAT row** (`connection.credentials` set):
  - **The account line:** "Connected with a personal access token · Organization `<org>` · set by `<who>`, `<relative time>`".
  - **Actions:** **Paste a new token** (the form, with the org fixed) and **Sign in with Microsoft instead**.
  - **A `failed` / `auth_refused` banner:** "Azure DevOps refused the token. It may have expired or been revoked. Paste a new one." Non-admins see "Ask an admin to paste a new token."
- **`isCredentials` stays false for this plugin.** It means "tables". So scope, reads and done facts behave as GitHub's.

## Options rejected

- **`auth` as a list.** Every `auth is …` check, the web's `Manifest` type and every manifest would change, to express what one optional field says.
- **Two plugins (`azure_devops` and `azure_devops_pat`).** This needs no SDK change, but it shows two tiles for one system. A project could connect both and index the same repo twice. Switching route would be a disconnect that drops the scope. The decision is one integration with two sign-ins.
- **A `connection.auth` column.** It needs a migration to store what `details` already says for every row. Pinned by a test instead.
- **A `project/repo` ref with the org in config (option a).** It fails `part()` on spaces as well, and `line_url` would need the connection's config: an SDK signature change and both callers (`impact_view`, `kb`).
- **GUID refs (`<org>/<repoId>`).** These pass `part()` with no core change and survive renames. But refs are the labels on Impact, the call popup and the Linker's repo map, so people and models would read GUIDs.
- **Percent-encoding names into a safe ref.** It's reversible, but every reader decodes it, and the labels read `Order_20To_20Cash`.
- **Mapping a refused PAT to `needs_reconnect`.** It needs a per-plugin branch in `service.refresh` or a change to ADR 0013's database semantics, for the same admin action.
- **MSAL.** A new dependency for two POSTs.
- **`user_impersonation` by default.** Full access, where Code (Read) and Profile (Read) are enough. It is kept as the fallback if task 0 needs it (§3).

## Consequences

- **A second code host** with no change to exploration, the index, the Linker, PROTOLAB or act 6: they read refs, checkouts and `text.db` as before.
- **Any later plugin can offer a credentials route beside OAuth** with one manifest line.
- **Refs aren't always `owner/name` any more.** Core treats them as opaque strings, and `repo_dir` is the only place that maps one to a path.
- **Azure DevOps refs are longer labels.** A rename needs a re-pick.
- **The PAT route's costs** (§1) are the user's to accept for the demo. OAuth remains the route for customers.
- **Our Entra client secret expires** (at most 24 months). When it does, every OAuth row goes to `needs_reconnect` on its next refresh, as GitHub's would.

## Contracts, schemas, migrations

- **SDK:** `Manifest.fallback_auth`, `Manifest.takes_credentials` and the `_connect_errors` rule, with a minor SDK version bump.
- **Core:** `credentials._check_fields`, `service.open_connection` and `workspace.repo_dir` (§1, §2). The API is unchanged apart from the manifest field in the OpenAPI schema; `schema.d.ts` regenerates.
- **Import contracts:** `iq_azure_devops` added to `root_packages` and every plugin module list in `pyproject.toml`; a workspace member and source `iq-azure-devops`.
- **Env:** `IQ_PLUGIN_AZURE_DEVOPS_CLIENT_ID` and `_CLIENT_SECRET`, both or neither (amended 27 Nov: neither boots the token route alone; `Plugin.check_settings` refuses one without the other, and `Plugin.signs_in` / `Integration.sign_in` say whether sign-in is offered), `_SIGN_IN_TENANT` (optional), and `IQ_PLUGINS_ENABLED` gains `azure_devops`.
- **Migration:** none.
