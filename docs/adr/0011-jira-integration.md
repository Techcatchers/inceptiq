# 0011 · The Jira integration: read a project's issues, make CRs from the ones that match

**Status:** accepted, 15 Nov 2026
**PRD:** 01 FR-1 AC1/AC3, FR-2 AC1, FR-18 AC1 · 02 §2 (`received`) · 04 §1, §2.2, §3, §4 · 05 §2, §3, §6 · 07 §1 · 13 §5 · 16 §3 · **Builds on** ADR 0001 (SDK), 0003 (OAuth connectors), 0005 and 0006 (the one `sync_resource` job, `node`), 0008 §1 (owner replies re-read), 0010 (requester-first routing, `auto_route_roles`). **Migration:** `0010_tickets`, revising `0009_cr_auto_route_roles` (ADR 0010; §7).

## Context

- **Why now:** GitHub (0002/0003/0005) and Anaplan (0006) are on main. Jira is next in the integration order (04, decided 12 Nov). The demo opens with CR-1042 arriving from Jira, and week 3 (23–26 Nov) attaches the contract and its checks to the sandbox Jira (10 §2). This ADR designs the **reads and the ingest**; the write path is a later, opt-in step that nothing here blocks (§9).
- **What exists:** `plugins/jira/` is an empty skeleton. The web catalog lists Jira as `next`, category `tickets` (`Category.TICKETS` is already in the SDK). The generic connect flow drives any plugin that writes `begin_connect`, `finish_connect`, `refresh_tokens` and `resources()`. Core's token store already keeps a rotated refresh token (`TokenSet.refresh_token`) and refreshes under the connection's row lock (ADR 0003 §3).
- **Atlassian facts (checked 15 Nov against developer.atlassian.com):** authorize at `auth.atlassian.com/authorize` with `audience=api.atlassian.com` and `prompt=consent`; JSON token endpoint; **every refresh returns a new refresh token and disables the old one** (10-minute reuse interval; it expires after 90 idle days); `GET api.atlassian.com/oauth/token/accessible-resources` lists the sites (`id` is the `cloudid`); the API is `api.atlassian.com/ex/jira/{cloudid}/rest/api/3/…`. Dynamic webhooks for OAuth apps must use **the app's base URL**, accept only a small JQL subset (`project`, `issuetype`, `status`… with `=`, `IN`), expire after 30 days, are signed with a JWT under our client secret, **run without a user context**, and may arrive twice.
- **Constraints:** the ten rules; the Layers contract puts `core.cr` above `core.integrations`, so the sync can't call `intake.submit` (ADR 0009 met the same wall: `on_synced`); `core/integrations/sync.py` is at 390 lines and `registry.py` at 404 (both split in the build: `sync_status.py`, and the registry at 316 lines plus `connect_flow.py`); the request loop owns `core/cr`, `core/risk`, LOGIQ routing and the CR screens.
- **Rule check:** no rule is broken. Reads only (GET); the vendor name stays in `plugins/` (§8); no model computes anything; the HTTP client is the SDK's.

## Decision

### 1. The `iq_jira` plugin: connect, scope, health

- **Manifest:** `category = "tickets"`, `capabilities = ["export_transactions"]`, `auth = "oauth2"`, `freshness = "scheduled"`, `data_classes = ["pii"]`, scopes required `read:jira-work`, `read:jira-user`, `offline_access` (**`read:jira-user` added 26 Nov**, by task 0's first live run: `GET /myself` is the one call that needs it, and without it Atlassian answers 401, so every connect ended `denied`. The app's permissions in Atlassian's developer console list the same three). **No `manage:jira-webhook` and no `write:jira-work` yet** (least privilege; adding either later is one Reconnect; decided 15 Nov). Env: `IQ_PLUGIN_JIRA_CLIENT_ID`, `IQ_PLUGIN_JIRA_CLIENT_SECRET`, as ADR 0003 §1.
- **Connect, through the existing generic flow, with no new step:** `begin_connect` builds the authorize URL; `finish_connect` exchanges the code, reads `accessible-resources`, keeps the sites whose `scopes` include `read:jira-work` (none: `AuthError`, "INCEPTIQ isn't granted on any Jira site"), and calls `GET /myself` on the first for `external_id` (the `accountId`, the same on every site) and `account` (the display name). `tenant` is the sites' URLs, so the account card shows where it signed in and an admin can check it isn't a client's. `connection_fields` stays empty: the site lives in each resource's ref.
- **Several sites need no site picker:** `resources()` lists every project on every granted site, ref `<cloudid>/<PROJECT_KEY>`, `attrs {site_name, site_url, project_name}`. The scope step's grouped checklist (Anaplan's, grouped by site instead of workspace) picks projects. A key can repeat across sites, so the ticket sync refuses a project whose issue keys another site's project already holds in this INCEPTIQ project (reason `key_clash`). `# Note:` two sites with the same project key in one project's scope is refused, not supported.
- **Refresh:** one call, JSON body; a 4xx but 429 is `AuthError` → "needs reconnect" (as Anaplan). The new refresh token is returned in `TokenSet` and core stores it; the row lock keeps two workers from spending the same one, and the 10-minute reuse interval covers a lost reply.
- **Health:** `accessible-resources` still lists a site and `GET /myself` answers there. A site that disappears drops its projects from `resources()`, and the existing `service.missing` reports them.
- **Reads are GET only, on an allow-list** in `source.py` (Anaplan's pattern): `oauth/token/accessible-resources`, and under `/ex/jira/{cloudid}/rest/api/3/`: `myself`, `project/search`, `project/{key}/components`, `search/jql` (GET, `nextPageToken`; never the old `/search`), `issue/{key}/comment`, `issue/{key}/changelog`. Nothing else reaches Atlassian.
- **429:** the SDK client already waits on `Retry-After` and retries; past its retries the plugin raises `RateLimited`, the status reads `rate_limited`, and the next tick (§3) tries again. Requests run one at a time within a project's sync; two projects of one connection may sync at once (the `tickets` queue runs 2), a deviation accepted for the MVP: the token refresh holds the row lock, and a 429 is retried as above.

### 2. What is read, where it lands, what is never stored

- **SDK:** `inceptiq_sdk/tickets.py`, vendor-neutral, beside `planning.py`: kinds `issue` and `component`; `IssueAttrs {summary, text, status, issue_type, components: [str], reporter: Who, links: [{key, type, direction}], comments: [{id, author: Who, at, text}], created, updated, url, text_hash}`, `ComponentAttrs {lead: Who | None}`, `Who {account, name}`; `TicketQuery {resource, updated_since: datetime | None, filter: str | None, keys: [str], editors: bool}` (`editors` with `keys`: a `last_text_editor` fact per issue; every read adds a `withheld` fact per issue it saw and withheld, whose stored row core deletes`; `check(node)` validates on read and in the testkit. A pure `Plugin.ticket_key(text) -> str | None` (like `line_url`: string work, no network) recognises a pasted key or issue URL.
- **`export_transactions(TicketQuery)`** returns a `Batch` of `issue` nodes for one project (plus its `component` nodes on a full read). The plugin converts Atlassian's document format to plain text in code (paragraphs, lists, headings, code; anything else is its text or nothing), caps `text` at 10,000 characters (the CR's own limit) and keeps the 50 newest comments, each capped at 4,000. Source: `jira:<KEY>`, so a citation reads `jira:CR-1042` (05 §3); a comment is `jira:CR-1042#c<id>`.
- **The graph:** ADR 0005's `node`, `system = plugin_id`, `object` = the project ref, `ref` = the issue key or `component:<KEY>/<name>` (the project key in it: two projects in one scope may share a component name). No edges: links and components stay in attrs, because a linked issue in another project would be a dangling edge. `# Note:` add a `links` edge kind when an impact query walks tickets.
- **Retrieval waits for its first caller:** links are stored in attrs now, so the follow-up that lets LOGIQ read a CR's linked issues (DISP-311, 09) needs no new read; it adds `core/knowledge/tickets.linked` itself, and a text search over issues (an in-memory FTS5 like `plan.search`) comes the same way.
- **Never stored or read:** emails, avatars, time zones, watchers, worklogs, attachments' content, the change history (the changelog is read only to name an edit's author, §5, and dropped), custom fields, the raw document payload; **issues with a security level and comments with a `visibility` restriction** (they reach fewer people than the project; 04 §3 "scopes can see more than the user"); anything outside the saved scope. No log line or status holds a summary, text, name or token.
- **Whose view it is:** every read uses the connecting admin's token, so INCEPTIQ shows what that admin can see in Jira, to the project's members (ADR 0003's one connection per project). A per-viewer check is a production item.

### 3. Freshness: poll every 30 seconds, in the one sync job

- **The ticket sync is a third kind in `sync.sync_resource`,** picked by category like planning's (`ticket_sync.sync_tickets`, a new module). Before adding the branch, `sync.py` (390 lines) moves its status helpers (`error_text`, `_kind`, `_failed*`) to `sync_status.py`.
- **A full read** on a saved scope and on Sync now: the project's issues, newest first, paged, at most 5,000 (`# Note:`), plus its components; it replaces the project's rows as ADR 0006's load does. **An incremental read** otherwise: `updated >= cursor − 60 s` (JQL dates have minute precision), upserted, never deleting. `sha` in the resource's status is the cursor (the newest `updated` held). A deleted issue stays until the next full read.
- **A cron on the worker, every 30 s** (`"* * * * * */30"`, which saq's croniter accepts: checked 15 Nov), queues `sync_resource` for every in-scope project of every enabled tickets connection. The job key (`sync:<connection>:<ref>`) refuses a tick while the last one is queued or running.
- **Its own queue, `tickets`** (concurrency 2): on `index`, a 30-minute repo index would hold ingest past 60 s. `core/queue.py`'s `QueueName` gains `"tickets"`, and the worker starts one more `queue.worker` with the cron.
- **An unchanged tick logs at debug,** not `plugin.sync` at info: 120 lines an hour per project would bury the log.
- **Why polling, locally and on GCP:** it needs no public URL (a local install has none), stays inside 60 s (a tick plus about 5 s), reads as the user, so the access check holds, and costs two searches a minute per project. A webhook would only say "read now": it can't carry data in, since it runs without a user context. **Webhooks after the GCP deploy** become `POST /api/integrations/{plugin}/events`: the plugin verifies the JWT (`Plugin.verify_event`), and core queues that project's `sync_resource` at once; `subscribe` plus a renewal cron for the 30-day expiry. Same path, lower latency.

### 4. Ingest: which issues become CRs, idempotently

- **The project's intake rule** sits on the scope, opaque to core: `IntegrationScope.intake: {filter: str, since: datetime} | None` (JSON on `connection.scope`, no migration). `filter` is the JQL; core never parses it. Saving it calls the plugin to validate it (a search with `maxResults=0`): a 422 carries Atlassian's message and the match count. No rule, no CRs: the projects are read for context only (DISP-311).
- **After the load, in the same job:** a second search, `project = X AND (<filter>) AND updated >= max(intake_through − 60 s, since)`, oldest first, gives the matching keys. For each, the sync builds a `TicketItem` against the rows it held before the load:
  - `opened`: a matching issue (submit is idempotent, so "seen before" needs no state);
  - `edited`: its `text_hash` differs from the held row; the author is the changelog's last editor of the summary or description (one call, only then);
  - `comment`: a comment id the held row didn't have.
- **`since` is the moment the rule was saved,** so saving it never turns a project's backlog into CRs; at most **10 new CRs per tick** (`# Note:`), the rest the next tick. `intake_through` in the status advances only past items core accepted, so a failed ingest is read again; the CR side is idempotent (§5).
- **Held issues:** an issue core holds (§5: the reporter maps to nobody) is listed in the status as `held: [{key, reason, held_since}]` (no names), retried from the stored rows each tick with no network call, and shown on the connection page (§6) through `GET /api/projects/{pid}/connections/{cid}/held`, which joins each issue's summary, link and reporter (name for everyone, account for admins) from its stored row.

### 5. The boundary with the request loop (the CR loop is theirs)

**This session builds** `plugins/jira/`, the SDK additions, `core/integrations/` (`ticket_sync`, `tickets` types, `sync_status`), `core/knowledge/tickets.py`, `core/db/repos/tickets.py`, the migration, the worker wiring, and the Integrations web. **The request loop builds, or approves,** everything in `core/cr` and `core/api/crs.py`, matching the constraint the request loop sent:

- **One entry point:** `intake.submit(session, org_id, project, owner, text, idempotency_key, *, from_suggestion=None, auto_route_roles=(), external: ExternalRef | None = None)`. `ExternalRef {system, key, url}` is pydantic with no vendor name. **External dedupe doesn't use `idempotency_key`**: a client could send `Idempotency-Key: jira:CR-7` and get someone else's CR. With `external` set, `submit` first looks up `(project_id, external_system, external_key)` through the partial unique index and returns that CR as not new, so a retried tick returns the same CR; a race on insert is the index's `ConflictError`, answered by the same lookup. `idempotency_key` stays for the client's header only. `auto_route_roles` is `()` for these CRs; a field mapping is later.
- **The owner is the issue's reporter:** the org person whose `identities[system]` equals the reporter's account. None: the issue is **held** (`unmapped_reporter`), never given to the admin. **With `auto_route_roles = []`, ADR 0010 proposes every rule question to that reporter inside INCEPTIQ**, so a Jira reporter needs an INCEPTIQ login (an env user, for the MVP) as well as a mapped Jira account.
- **A paste and an intake can meet:** someone pastes CR-7 into the composer, then the intake filter matches CR-7. The lookup above returns the pasted CR, owned by the person who pasted it, so the reporter's later edits and comments are not the owner's: they are stored nowhere on the CR, and `receive` returns `unchanged`, `reason: not_owner`.
- **An edit or a comment** goes through ADR 0008's owner-reply path, not a new intake: only the owner's text is posted, as a `message` event with `data.text`, so `reread.triggers` and `owner_replies` work unchanged. **Text by anyone else is posted nowhere** (`unchanged`, `not_owner`) and stays in the index only. **Past `awaiting_answers`,** an owner reply is stored but not read (ADR 0008); `receive` returns `updated`, `reason: stored_not_read`, and the UI says so (§6), so nobody thinks INCEPTIQ re-read it.
- **The type and the call:** `ExternalRef` and `TicketItem {connection_id, ref: ExternalRef, kind, text, author: Who | None, reporter: Who | None, dedupe}` live in `core/integrations/tickets.py`, which `core.cr` may import. The worker wires `ticket_sync.configure(on_tickets=external.receive)`, as `on_synced` is wired today. **`core/cr/external.receive(items) -> list[Received]`** (the request loop, about 80 lines) maps owners, calls `submit` or the reply path, one transaction per item, queues `understand` after each commit, and returns `{key, outcome: created | updated | unchanged | held, reason, cr_id}` per item, `reason` one of `unmapped_reporter`, `not_owner`, `stored_not_read`, `no_cr` or none. The sync hands over one issue's items per call and `receive` must answer them **in order, one per item, each with that issue's key**: anything else fails the tick (`intake_failed`) and the items come again. `receive`, not the sync, logs `ticket.ingested` and `ticket.held`. The sync keeps the latest `stored_not_read` per key in the resource's status (`stored: [{key, cr_id, at}]`) for the connection page.
- **Columns:** `cr.external_system`, `cr.external_key`, `cr.external_url`, all null or all set, unique on `(project_id, external_system, external_key)`. `CrOut.external` lets the CR page link to the issue.

**Problems found in the constraint, named for Review:**
1. **The reply path has no idempotency.** A tick that re-reads a window, or a webhook that arrives twice, would post an edit twice and spend a re-read (of the 10). `post_cr_message`'s body moves to `core/cr/replies.post(session, cr, author_id, text, *, dedupe: str | None = None)`; the route and `receive` both call it, and a `message` event whose `data.dedupe` matches is returned instead of inserted. `dedupe` is `jira:<KEY>@<text_hash>` for an edit and `jira:<KEY>#c<id>` for a comment.
2. **`ExternalRef` can't be defined in `core/cr`** if the sync is to build it: Layers put `core.integrations` below `core.cr`. Hence `core/integrations/tickets.py`.
3. **An edit restates the whole request, but it's posted as a reply,** so LOGIQ reads the old text and the new. Accepted for now: it re-reads without touching ADR 0008's edit lock. If LOGIQ misreads it, the upgrade is an `edited` event from Jira, which needs the request loop's lock rules.
4. **The paste in the composer** needs `create_cr` to try `tickets.resolve(registry, project, text)` (ours: when the whole text is one key or issue URL that an enabled tickets plugin recognises with `ticket_key`, it fetches the issue as the connecting user; out of scope is a 422, "CR-7 isn't in the project's Jira scope"), then `submit(..., text=<issue text>, external=ref)` with **the person who pasted** as the owner; a key already made into a CR returns that CR. About 6 lines in the request loop's route. Text that names no ticket is a plain request, as today.

**Review:** agreed as written: `replies.post(dedupe=)` with `post_cr_message` calling it, `ExternalRef` in `core/integrations/tickets.py`, the 6 lines in `create_cr`, `external.receive` built by the request loop, the all-or-none columns with a partial unique index, `CrOut.external`. Changed at the request loop's request: external dedupe by the index rather than `idempotency_key`; the paste-meets-intake case; `not_owner` and `stored_not_read`; linked issues in the Explorer moved to a follow-up.

### 6. The UI: a small delta, mostly the generic flow

The connect flow, account card, scope picker, Sync now, reconnect and disconnect already work for any plugin; Jira needs its `CATALOG` entry (`arrival: "available"`, `reads` for projects grouped by site, capabilities "Issues", webhooks and writeback "Later") and its done-facts ("142 issues · 3 components · read 20 s ago"). **New on the screens:**
1. **"Make CRs from"** on the scope step and the connection page: an optional filter box with its validation message and match count, and the words "only issues updated from now on".
2. **"Waiting for an owner"** on the connection page: the held issues, each with its reporter's name and a person picker ("This is…") that saves that person's Jira account to `identities` and releases the issue on the next tick.
3. **"Changed in Jira, not re-read":** an edit or comment stored after `awaiting_answers` (`stored_not_read`). The connection page lists it under the resource (from `stored`), and the request loop's Conversation marks that message "From Jira · stored, not re-read: Reopen to re-read", so nobody thinks INCEPTIQ read it.
4. **For the request loop's screens, optional:** "From CR-1042 in Jira ↗" on the CR header (`CrOut.external`).

### 7. Migration `0010_tickets`

`cr.external_system`, `cr.external_key`, `cr.external_url` (text, null) with the all-or-none check and the partial unique index; `node.kind` also takes `issue` and `component`. **Numbering:** ADR 0010 has `0009_cr_auto_route_roles`, so `0010_tickets` revises `0009`. If this branch were ever to merge first, the request loop renumbers theirs. The request loop reviews the `cr` half.

### 8. Rule 9: no vendor name in core

Core sees a category (`tickets`), the SDK's `tickets` kinds and attrs, `export_transactions`, `ticket_key`, and an opaque `filter`. `system` is the plugin's ID, a data value like `connection.plugin_id`. Prompts, core code and core tests never say Jira; the vendor's words live in `plugins/jira/` and the web catalog.

### 9. Writes later, not blocked

Week 3's attachments become `writeback.comment` and `writeback.attachment` in the manifest, `write:jira-work` in the scopes (one Reconnect), an allow-list of sandbox sites in `.env` that the plugin enforces before any write, and PACTIQ's call against `cr.external_*`. None of it changes a table, a type or a flow above.

### 10. The test site and the fixtures

- **A Jira Free site the team owns** (04: "a Jira Free site or an org sandbox project"; decided 15 Nov), with projects `REQ` (change requests) and `DISP` (disputes; keyed `REQ`, not `CR`, so a Jira key never looks like INCEPTIQ's own CR ID), components with real leads (the team's accounts), and up to 10 users, each mapped in Business profile.
- **The synthetic tickets** (07 §1: CR-1042, DISP-311 linked "relates to", CR-1043, CR-1050, CR-0991) are kept in `synthetic/jira_tickets.py` (standard library, like `cr1042.py`) and **created by hand** on the site: five issues need no write tool, and INCEPTIQ never writes there before §9.
- **Recorded payloads** in `plugins/jira/iq_jira/recorded/` (accessible resources, `myself`, projects, components, two search pages, a comment page, a changelog), made from Atlassian's documented examples shaped to the synthetic tickets, with made-up IDs. Contract tests replay them; CI makes no live call. A `fake.py` serves the same payloads over `httpx`'s mock transport for the live-mode unit tests (Anaplan's pattern).
- **`-m live`** (`plugins/jira/tests/test_site.py`): one search and one components read on the site must have the recorded payloads' keys. It needs `IQ_JIRA_LIVE_TOKEN` and `IQ_JIRA_LIVE_CLOUDID`; it is skipped without them, prints nothing it read, and uses GET only.

## Options rejected

| Option | Why not |
|---|---|
| Webhooks first | They need a stable public URL on the app's base URL (a local install has none), a JWT check, a renewal cron, and a re-read as the user anyway (they run without a user context). Polling meets 60 s now; the webhook is a trigger added after the deploy. |
| A site-picker step in the connect flow | A new screen for a case the scope picker already covers by grouping projects by site. |
| A separate ingest job beside `sync_resource` | Two readers of the same issues, two cursors. One job reads, loads, then hands over matches. |
| Ticket syncs on the `index` queue | A repo index can hold it for minutes: the 60 s fails. |
| Edges for links and components | A linked issue outside the scope would be a dangling edge, and no impact query walks tickets yet. |
| Creating CRs for every issue matching on save | One saved filter could start hundreds of LOGIQ runs. |
| Mapping the reporter by email | Atlassian hides most users' emails from apps; the account ID is the stable key, and `identities` already holds one per plugin. |
| A seeding script that writes to the site | It's a write path before the opt-in, for five issues. |

## Consequences

- CR-1042 can arrive from Jira within about 35 s, locally and on GCP, through the connect flow every plugin uses.
- The connection's token refreshes about hourly, as each tick uses it, so the 90-day idle expiry never bites while the worker runs.
- Issue text sits in `node.attrs` (not code bodies, so ADR 0005's "no bodies in Postgres" isn't touched); it's capped and holds no emails.
- An edit's author costs one changelog call per changed issue; a comment or edit by anyone but the reporter doesn't reach LOGIQ.
- `registry.py` was at 404 lines, over rule 4; the build split it (316 lines plus `connect_flow.py`), as it did `sync.py` (`sync_status.py`) and `repos/connections.py` (`repos/sync_state.py`).
- The 10-per-tick cap, the 5,000-issue full read and refusing a `key_clash` are ceilings, each marked `# Note:`.

**Contracts, schemas, migrations:** SDK `tickets.py`, `Plugin.ticket_key`, `TicketQuery` (an SDK minor); `IntegrationScope.intake`; `QueueName` + `tickets`; `intake.submit(external=)`, `replies.post(dedupe=)`, `CrOut.external`; the scope save's 422; migration `0010_tickets`; `make gen-api`.
