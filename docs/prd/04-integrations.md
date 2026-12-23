# 04 · Integrations

## 1. Principles

- **Three verbs per system.** Every integration provides some of these:
  - `export_config`: how the system works today;
  - `export_transactions`: what actually happened;
  - `probe`: give it inputs and read the result.

  We take the cheapest route the system offers: **its API, then a file export, then the screen, by UI automation.** If the logic can't be read at all, we infer it from probes.
- **Read-only by default.** Writes (Jira comments and attachments, GitHub PRs) are opt-in, one scope at a time.
- **Filter before the model sees it.** Plugins return only fields related to the CR. HubSpot alone has hundreds of default properties.
- **Everything has provenance.** Every record a plugin returns carries `source_system`, `source_ref`, `source_version` and `observed_at` (05 §3).
- **No vendor names in `core/`.** Everything vendor-specific lives in its plugin.

## 2. Plugins, the store and project namespaces

### 2.1 Plugin model

Integrations are **separate packages**. They're built and versioned independently of the base project, so third-party developers can build one without touching core.

| Part | Spec |
|---|---|
| **SDK** | `inceptiq-sdk`, published from `core/integrations/sdk`. It holds the interfaces, the record types (`Node`, `Edge`, `Fact`, `Snapshot`, `ProbeResult`), the manifest schema and a test kit. **A plugin depends on the SDK only, never on core internals.** It also holds `http`, the only HTTP client a plugin may use, and `connect`: `begin_connect`, `finish_connect`, `refresh_tokens`, `resources` and `checkout` (ADR 0002, ADR 0003). A `db_credentials` plugin writes `verify_credentials(config, credentials, *, upload=None)` instead of the OAuth three: it opens the database, checks the role is read-only and returns the account, with no tokens; its secret fields (`connection_secrets`, the password) are supplied only by the stored connection (ADR 0013 §2). **A plugin with `fallback_auth` writes the OAuth three and `verify_credentials`**: the credentials form is its second route beside the sign-in, and a stored row opens by the route it used (ADR 0019 §1). `sql` is the only database client a plugin may use (SQLAlchemy Core behind it; the drivers are the plugin's declared dependencies, never imported), and `tables` holds the `table` node's attrs, `RowQuery` and `Rows` (ADR 0013 §1, §6, §8). |
| **Discovery** | Standard Python entry points. A plugin's `pyproject.toml` declares `[project.entry-points."inceptiq.integrations"] hubspot = "iq_hubspot:plugin"`, and core loads installed plugins at boot with `importlib.metadata.entry_points(group="inceptiq.integrations")`. |
| **Manifest** | Kept in the package as `inceptiq-plugin.toml`:<br>• `id`, `name`, `version`, `publisher`, `description`, `icon`, `homepage`;<br>• `category`: crm, erp, planning, docs, code, tickets, database or browser;<br>• `capabilities`: which of the three verbs, plus `webhooks` and `writeback.<kind>`;<br>• `auth`: `oauth2`, `api_key`, `db_credentials`, `cua_tenant` or `custom`;<br>• `fallback_auth` (optional): only `api_key`, only beside `auth = "oauth2"`: a token an admin pastes in the credentials form when sign-in isn't available (ADR 0019 §1);<br>• the scopes, split into required and optional;<br>• `config_schema`: JSON Schema that drives the Connect form;<br>• `freshness`: `webhook`, `scheduled` or `per_cr`;<br>• `data_classes` touched (pii, financial);<br>• `min_core_version`. |
| **Interface** | `connect(config, credentials) → Connection`, `health()`, and `export_config(scope)`, `export_transactions(query)` and `probe(input)` as the manifest declares. Optionally `subscribe(webhook_url)` and `writeback(kind, payload)`. Everything is async and returns SDK record types. `connect` is on the `Plugin`; the verbs are on the `Connection` it returns. Calling a verb the manifest doesn't declare raises (ADR 0001). |
| **Modes** | A running connection is always live. `recorded` (raw payloads shipped in the package, replayed through the same mapping code) is opened only by the contract tests; there is no runtime switch and no `IQ_PLUGIN_<ID>_MODE` (ADR 0003). |
| **Agent tools** | Core wraps each enabled plugin verb as an ADK `FunctionTool`, with a namespaced name like `hubspot.export_config`. **Agents gain tools when a project enables an integration**, with no agent code changes. `Connection.read_rows` (a database's rows, for simulation) is a method, **not a verb**, like `matches` and `checkout`, so it never becomes a tool; the database's `export_config` is sync-only, never a tool, so neither rows nor samples reach a model (ADR 0013 §7, §8). |
| **Test kit** | `inceptiq-sdk[testkit]` provides contract tests every plugin must pass: manifest validity, record shapes, provenance fields present, no writes without a writeback scope, and recorded-fixture replays. CI runs these on every plugin (13 §6). |
| **Isolation** | First-party plugins run in-process for the MVP. **Roadmap:** third-party plugins run out of process as an MCP server that implements the same verbs (ADK `McpToolset`), so untrusted code and other languages are isolated. |

### 2.2 The integrations store

- **The catalog** is a `plugin_catalog` table holding the manifest, publisher, review status, version and install count.
- **First-party plugins** are listed and installed.
- **Third-party plugins** are listed after review. The checklist covers: scopes justified, read-only by default, the data classes declared, contract tests passing, and a security contact.
- **Adding to a project** means: pick the plugin, click Connect and sign in to the system (a database: fill in its read-only role's credentials, which saving tests; ADR 0013 §2), set the project's scope (which repos, Jira projects, HubSpot pipelines, Anaplan models; a tickets plugin's scope may add an intake filter, such as a JQL, whose matching issues become CRs: ADR 0011), run the health check, and enable it. The business registers no app, and fills in no form except a database's credentials (ADR 0003, ADR 0013).
- **For the MVP:** list the 8 first-party plugins (§3), plus 2 roadmap tiles marked "coming soon" (Salesforce and ServiceNow, through Google Integration Connectors).

### 2.3 Project namespaces

- **An org has projects,** for example `comp-fy27` and `snop-2027`. Each project enables its own set of integrations, each with its own scope.
- **A connection belongs to one project** (ADR 0003). An admin authorizes it once, and everyone with access to that project uses it. A second project connects again, even to the same account.
- **Tokens** (access and refresh, with their expiries), or a database's credentials, are stored on the connection. Each use checks the expiry and refreshes if needed; a refused refresh marks the connection "reconnect needed" and an admin signs in again. Nothing refreshes in the background. A database password is plaintext on the row like the tokens, write-only in the API, and sealing is parked with them (ADR 0013 §2).
- **Namespacing:**
  - Graph nodes, facts, snapshots and CRs carry a `project_id`.
  - Decisions are org-scoped, so answers carry over between projects (02 §6). The glossary is per project (`project.settings`; decided 23 Nov), so one project's vocabulary never biases another's: LOGIQ's Clarifier reads only its own project's.
- **Display:** the UI groups integrations by project namespace: `comp-fy27 / hubspot`, `comp-fy27 / anaplan (via UI)` (11 §4).

## 3. First-party plugins for the MVP

Every plugin connects the same way (ADR 0003): **our** OAuth app, configured by us in `.env`; an admin signs in once per project; the tokens are stored and refreshed on use. **The exception is `database`,** which connects by a read-only role's credentials (ADR 0013). `azure_devops` signs in the same way and also takes a personal access token an admin pastes, the fallback (ADR 0019). The ones marked *planned* are designed here and not built: a contribution can start from them.

| Plugin | How the customer connects | Minimum scopes | Token lifecycle | Freshness |
|---|---|---|---|---|
| `github` | Our **public GitHub App**. One "Connect GitHub": the admin authorizes, installs it on all or selected repos if it isn't yet, and returns to pick the project's repos (ADR 0003 §4). | Contents: read and Metadata: read. Add Pull requests: write if they opt into PRs. | **The authorizing user's token:** 8 hours, with a 6-month refresh token that rotates on every use. It reads only what both the user and the app can. Tokens are opaque: don't assume a length. | MVP: once per CR, plus "Sync now". The push webhook follows the GCP deploy. |
| `azure_devops` | **Our multi-tenant Microsoft Entra app** (authority `organizations`, or one tenant's ID), authorization code: "Sign in with Microsoft" reaches every organization the person belongs to, with no org picker; their repos are grouped by `<org> / <project>`. **Or a personal access token** (Code (Read)) an admin pastes with the organization, the fallback; saving verifies it (ADR 0019). | Sign-in: `vso.code` and `vso.profile` on Azure DevOps' resource, plus `offline_access`: read-only by the grant. PAT: Code (Read); INCEPTIQ can't check a PAT's scopes. | Sign-in: refreshed on use; Entra rotates the refresh token and sends no refresh expiry; a refused refresh is `needs_reconnect`. PAT: no refresh, lasting until the date its maker chose (at most a year); a refusal is `failed` / `auth_refused` and an admin pastes a new one. | Once per CR, plus Sync now |
| `jira` | **Atlassian OAuth 2.0 (3LO)**, authorization code. Other orgs can install it once sharing is switched on. | `read:jira-work`, `read:jira-user` (for `GET /myself`, the connecting user's name; 26 Nov), `offline_access`. Add `manage:jira-webhook` with webhooks and `write:jira-work` for comments, each one Reconnect (ADR 0011). | Refresh tokens **rotate**: store the new one every time (a 10-minute reuse interval). They expire after 90 idle days. | MVP: polled every 30 s, reading as the user (ADR 0011 §3). Webhooks follow the GCP deploy, as a trigger to read; they expire after 30 days, so renew them on a schedule |
| `hubspot` (planned) | **OAuth app.** Private distribution (an allowlist of up to 10 accounts) for now. | `crm.objects.{contacts,companies,deals}.read`, `crm.lists.read`, `crm.schemas.{contacts,companies,deals}.read`, `crm.objects.owners.read` | Standard. Exact lifetimes unverified. | Record webhooks, plus a nightly diff of property and list definitions |
| `m365` (planned) | **Multi-tenant Entra app**, delegated permissions | `Files.Read.All`, `Sites.Read.All`, `Mail.Read`. These need no admin consent when delegated, but a tenant policy can block them. `Sites.Selected` is the least-privilege option. | Standard Entra | Graph delta queries |
| `anaplan` | **Anaplan's OAuth 2.0 API,** authorization code, with our client in the org-owned tenant (ADR 0003 §5). It reads each in-scope model's structure: modules, line items with formulas, lists, action names (ADR 0006). GET only; never list items. **At simulation it reads cell values** for the modules holding the line items a change touches, keyed by list-item codes, never names, at most 200 rows a read (ADR 0012 §3a). | The authorizing user's access. **Reading structure needs a workspace administrator.** | Access tokens last 35 minutes. Refresh tokens are per client: non-rotatable (ours) or rotatable. | Once per CR |
| `anaplan_cua` (planned) | **A UI-automation tenant** (UI only for the MVP). | The authorizing user's model access | — | Once per CR (UI) |
| `oracle_fusion` (planned) | **Parked** (§5; ADR 0013 decision 2): no emulator for the MVP. Real pods: the customer's admin creates a confidential app in the OCI IAM identity domain (authorization code, client credentials or JWT assertion). | For client credentials, the client ID must also exist as a Fusion user of the same name | Access tokens last 1 hour | Nightly config extract |
| `database` | **Read-only database access** (ADR 0013): Postgres, MySQL (MariaDB too), SQLite (an uploaded file, at most 20 MB, never a path), or one BigQuery dataset through the deployment's Google application default credentials. One database per project. Saving tests the connection. Rows are read through code-built, parameterised queries; no model writes SQL. | Postgres/MySQL roles are checked at connect and every health check and refused if they can write; their sessions are read-only. BigQuery emits only generated `SELECT` queries, capped at 100 MB billed per query; IAM must grant Data Viewer on the dataset and Job User on the billing project. | Server passwords are stored on the connection; SQLite stores the upload; BigQuery stores no credential or key | The schema when the scope is saved, on Sync now and on reconnect; rows fresh per simulation, capped (ADR 0012 §3a) |

**MVP accounts:**
- a HubSpot developer test account;
- a new Jira Free site , with projects `REQ` and `DISP` (decided 15 Nov, ADR 0011; `REQ`, so a Jira key never looks like a CR ID);
- Microsoft 365 in the org tenant if IT grants consent, otherwise a personal Microsoft account (same API);
- a GitHub org on the free plan;
- an Anaplan workspace the org owns;
- `demo-erpdb`, a MariaDB in compose's `dbs` profile with tables shaped like the ERPNext fork's, as the business database (ADR 0013 §12). There is no Oracle Database Free.

**Our OAuth apps' credentials** come from `.env`, with one prefix per plugin, for example `IQ_PLUGIN_GITHUB_CLIENT_ID`. `IQ_PLUGINS_ENABLED` switches each integration on or off, and boot fails if an enabled one lacks a value (ADR 0003 §1).

**Rate limits to respect:**
- HubSpot: 100 requests per 10 s per app on Free/Starter, and 250k per day.
- Jira: OAuth apps fall under points-based quotas (from 2 Mar 2026). On 429, back off using `Retry-After`.
- GitHub: 5,000 requests per hour.
- Google: Sheets is 60 per minute per user; Sheets isn't in scope for the MVP.

**Scopes can see more than the user.** HubSpot tokens and Jira webhooks aren't limited to the installing user's permissions. Our access check runs before anything is displayed.

## 4. Per-system notes

**HubSpot**
- **Deals and amendments:** read closed deals with `propertiesWithHistory=amount,closedate,dealstage`, so amendments after close are visible with their timestamps, alongside the owner (the rep) and the pipeline.
- **Configuration:** deal properties, including calculated-property formulas; pipelines; and workflows that change `amount`.
- **Read-only.** The "amended after close" flag that the contract recommends is a configuration draft for developers to add. INCEPTIQ never writes to HubSpot.

**Microsoft 365**
- Word has no content API: download the `.docx` and parse it.
- Excel: read cell formulas through the Graph range `formulas`.
- Outlook: `/me/messages`.

**Jira**
- Use `GET /rest/api/3/search/jql`; the old `/search` endpoint is being removed.
- Never stored: issues with a security level, comments with a `visibility` restriction, emails, attachments' content, the change history and custom fields (ADR 0011 §2).
- Writes go to a **sandbox** Jira only: comments and attachments (the findings, the contract and its checks, the PR link). Disputes such as DISP-311 are read as inputs.

**GitHub**
- The PR shows the Actions results. Skip the Checks API, which needs a GitHub App with write permission for checks.

**Azure DevOps (ADR 0019)**
- Refs are `<org>/<project>/<repo>`, names as Azure DevOps shows them, spaces kept; every URL is rebuilt from the ref with each name quoted as one path segment (never `remoteUrl`, which carries `<org>@`).
- REST at api-version 7.1, GET only, with `X-TFS-FedAuthRedirect: Suppress` (without it a refused credential is a 302 to a sign-in page); a 203 or a non-JSON 2xx is a refusal. `connectionData` serves only `7.1-preview`. A missing organization is a 404 in plain text.
- **The refs filter is a prefix match:** `refs?filter=heads/main` also returns `refs/heads/main-old`, so take the exact name.
- **No CODEOWNERS and no no-reply addresses:** required reviewers are branch policies, which we don't read, so owners come from the repo's recent authors, matched by email.
- An organization that refuses a signed-in person (another tenant, conditional access) is skipped and counted in health, never an error for the rest.

**Anaplan (the API first, ADR 0006; then UI automation)**

The `anaplan` plugin reads each in-scope model's structure through the API, and a formula tokenizer in the plugin builds the line item → line item edges, cross-checked against Anaplan's own `referencedBy`. The API names no target for an import and no source model, so those edges, and probing, are UI automation's steps below.

1. **Follow the change; don't map the tenant.** Find the models in scope from:
   - the integration jobs in GitHub (Anaplan Connect scripts, ETL configs);
   - each model's Actions list (model-to-model imports name their source);
   - a confirmation from the comp owner.
2. **Two exports per model in scope:**
   - the **Line Items** tab: every line item in every module, with formula, format, summary method and dimensions;
   - the **Actions** tab: imports, exports and processes.

   UI automation records each export once per model. Alternatively, the admin exports by hand. With the API connected, the Line Items export is only needed where no workspace administrator can connect; the Actions export still supplies each import's target and source.
3. **A formula reference parser** (plain code) builds the edges: line item → line item, import → line item, model → model. "Scattered" then becomes a traced list. The parser finds dependencies only; probes confirm what a formula actually computes.
4. **Differential probing for the as-is rule:**
   - The engine picks a small **probe set**: one synthetic deal per open decision, chosen so the candidate readings give different payouts. For example:
     - P1 is booked in Q4, closed in Q1 and unamended, at $300K. That isolates the policy date: 6% gives $18,000, 8% gives $24,000.
     - P2 closes and is then amended from $300K to $225K. That isolates re-basing: $24,000 versus $18,000.
     - Further deals isolate the credits and the quota threshold.
   - UI automation uploads the probe set through an import action into a **sandbox copy** of the comp model, then exports the payout view.
   - For each decision, exactly one reading matches. If none does, it's a finding for a person.
   - The probe set is what exposes **"right number, wrong reason"**: DL-4471's $18,000 comes from the old policy, not the amendment.
5. **Check the build changed only what was approved.** After the build, re-export Line Items and diff it. Any changed line item that isn't in the approved plan is flagged before the ALM sync to production.
6. **Pilot path:** with an API integration user, `GET /models/{id}/lineItems?includeAll=true` returns the formulas, so step 2 becomes one call per model.

**UI automation rules**
- Exploration and exports only, for the MVP.
- Probe through import and export files, not by typing into cells. Typed values replay exactly as recorded, and grid cell editors are fragile; list-cell editors only take a keyboard commit.
- Freeze the sandbox model, and measure the export and probe 20 times in a row in week 2.
- Every run must enforce at least one hard assertion on a value. "Steps completed" isn't a pass.
- Run it on the local Docker stack or an org-owned account. **Never use a customer's deployment, cloud account or tenant.**
- Keep Anaplan-specific steps in test definitions, never in platform code.

## 5. The Oracle Fusion emulator

**Parked (ADR 0013, decision 2, 15 Nov).** Oracle isn't a database engine for now, and Oracle Database Free is gone from compose. The demo's ERP data is `demo-erpdb` (§3), and the emulator's credit memos become ERPNext credit notes (returns against a Sales Invoice). The plan below is kept for a later pilot.

**Why emulate:** we have no Fusion access, and Oracle offers no free sandbox. The real closed systems (HubSpot, Anaplan) carry the feasibility claim. The emulator proves the adapter contract.

**1. Fusion-shaped Receivables tables in Oracle Database Free.** These are the UAT/extract database: in practice, Fusion data reaches a customer's own database through bulk extracts (BI Cloud Connector), which is exactly what the `database` plugin reads.
- Customer accounts.
- AR invoices, one per closed deal, carrying the deal reference.
- **Credit memos**, each with a reason code, an amount and dates, plus its application status:
  - **applied** to a specific invoice; or
  - **on-account**, meaning unapplied.

  The difference between the two is exactly what `comp-sync` gets wrong.
- Field names follow the 26D Receivables REST resources. Confirm the exact resource names before building it.

**2. A read-only REST stub for credit memos.**
- It lists and gets credit memos with their application details, in the shape of the 26D Receivables REST payloads.
- It's read-only. There's no probe: the ERP supplies the transactions, and the comp model is the system we probe.

**3. Contract tests** from Oracle's published example payloads.

**4. Labelling:** "Emulated" appears on screen wherever its data shows.

## 6. Onboarding checklist (per customer)

For this build the customer does one thing per integration: **an admin clicks Connect in a project and signs in** (ADR 0003). We configure the apps. **A database is the exception:** the business creates a read-only role (the connect form offers a copyable script per engine) and an admin enters its credentials; saving tests them (ADR 0013).

**Azure DevOps, once per deployment (ADR 0019):** we register a multi-tenant Entra app (accounts in any organizational directory), with a Web redirect URI `<origin>/api/integrations/azure_devops/callback`, the delegated Azure DevOps permissions `vso.code` and `vso.profile`, and a client secret (at most 24 months) in `.env`. A tenant whose policy needs an administrator to approve the app can use a personal access token instead.

1. **Per project:** connect each integration, pick its scope (a database's tables, and its personal-data marks), then run the health checks.
2. **Verify:** the Integrations page shows every connection green, "Connected as …", with its scopes.
3. **Reconnect** when a connection says so: an admin signs in again; the scope is kept.

**Later, before real customers:** systems with no app that serves every customer (Anaplan's per-tenant OAuth client, the Oracle Fusion confidential app, the UI-automation key) need a one-time admin setup per customer. That design is parked (ADR 0003, "Rejected / later"). The read-only database user is in now (ADR 0013); private connectivity to it (VPN, peering) is still later, and on GCP a public host must allow our static egress IP.
