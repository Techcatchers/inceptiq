# 0013 · Database records: connect a read-only SQL database or BigQuery dataset, index its schema, read rows fresh at simulation

**Status:** accepted, 15 Nov 2026
**PRD:** 01 FR-1 AC2, FR-7, FR-8 (made possible, not built) · 04 §1, §2.1, §2.3, §3, §5, §6 · 05 §2, §3, §6 · 06 §4, §6, §7 · 07 · 11 §4 · 13 §5 · 16 §3 · **Builds on** ADR 0001 (SDK), 0003 (one connection per project, secrets on the row, sealing parked), 0005 and 0006 (the one `sync_resource` job, `node`), 0011 (the newest plugin's shape) · **Seam with** ADR 0012 §3a and §7 · **Migration:** `0015_database`.

## Context

- **The user:** "We can allow Postgres, MySQL and SQLite for now. These can come from any instance local or RDS or any other stack doesn't matter. Businesses will provide DB creds for a read only role and we get tables and their schemas indexed with data stored as examples if required. Rest of the data will be taken during simulation fresh data generation time."
- **Amendment:** BigQuery is a fourth engine. It uses the deployment's
  application default credentials, exposes one configured dataset, caps each query at
  100 MB billed bytes and never accepts a service-account key. Because BigQuery has no
  read-only session, the connector emits only generated `SELECT` statements and the
  operator grants Data Viewer on the dataset plus Job User on the billing project.
- **Why now:** ADR 0012 reads a connected database's rows as simulation records (§3a, "Connected"), and its cut order drops that source if this plugin isn't on main by day 7.
- **What exists:**
  - `plugins/database/` is an empty skeleton.
  - The SDK already has `Category.DATABASE` and `Auth.DB_CREDENTIALS`, but every connection today is OAuth: `ConnectResult.tokens` is required, and `NewConnection` needs a refresh token.
  - psycopg and SQLAlchemy are locked (used in `core.db` only); `sqlite3` is in the standard library; no MySQL driver is installed.
  - PRD 04 plans **MCP Toolbox for Databases** (predefined YAML tools) and an **Oracle Free** UAT database behind an Oracle Fusion emulator; compose runs `oracle-free` and `mcp-toolbox`, and nothing reads either.
- **Constraints:**
  - `sync.py` is at 400 lines, `core/api/integrations.py` at 398 and the SDK's `plugin.py` at 385, so each is split before it grows.
  - The worker holds INCEPTIQ's own Postgres, Redis and tokens, and a host the admin types is attacker-chosen input.
  - Sample rows are real business data.
- **Rule check:** no rule is broken.
  - Reads only, enforced twice (§3).
  - No model writes SQL: code builds every statement from a validated query.
  - No model call in this ADR.
  - Engine names live in `plugins/database/` and the web catalog only (§11).
  - The drivers sit behind the SDK's SQL facade, `inceptiq_sdk.sql` (§1), so plugins still import only `inceptiq_sdk`.

## Decision

### 1. One plugin, four engines

- **`iq_database`, one manifest:**
  - `category = "database"`, `auth = "db_credentials"`, `capabilities = ["export_config"]` (the schema), `freshness = "per_cr"`, `data_classes = ["pii", "financial"]`.
  - **Its `export_config` is sync-only:** core never wraps it as an agent tool (PRD 04 §2.1), because its nodes carry sample rows. Only `table_sync` calls it, and the frame gets tables through `table_list` (§8), never through a tool.
  - **`engine` is a config value** (`postgres`, `mysql`, `sqlite`), so the admin picks it in one form, and a project has one database connection (ADR 0003's one connection per project and plugin).
  - **MySQL covers MariaDB** (same protocol): the statement timeout uses `max_statement_time` when `VERSION()` says MariaDB.
- **The drivers sit behind an SDK facade, `inceptiq_sdk.sql`,** as HTTP sits behind `inceptiq_sdk.http` (ADR 0002 §5), so the rule "plugins import only `inceptiq_sdk`" holds with no exception:
  - **SQLAlchemy Core (already locked)** gives reflection (tables, views, columns, keys, foreign keys, comments, enum values) and dialect-correct quoting for all three engines, so the plugin writes no catalog SQL beyond row estimates and the privilege check.
  - **The facade names no engine.** It takes a SQLAlchemy URL and `connect_args` that the plugin builds, and offers `open`, `tables`, `reflect`, `select` (a `RowQuery` compiled to Core), `rows` and `scalar` (the plugin's own grants and estimate SQL, as text), plus a distinct-values helper for `values`. SQLAlchemy loads the driver from the URL, so engine and driver names stay in `plugins/database/` (rule 9), although the SDK lives under `core/`.
  - Its sync engine runs under `asyncio.to_thread` with `NullPool`: a fresh connection per operation. `# Note:` reads are few and capped; add a pool if a simulation's reads outgrow it.
  - **Drivers,** declared in the plugin's `pyproject.toml` and never imported by it:
    - psycopg (already locked);
    - **PyMySQL (new: MIT, pure Python, 1.2.4 on 9 Nov 2026)**;
    - `sqlite3` (standard library).
  - **Import contracts:** `sqlalchemy` inside the SDK only in `inceptiq_sdk.sql`; `sqlalchemy`, `psycopg` and `pymysql` in no plugin (beside the HTTP contract).

### 2. Connecting by credentials, beside OAuth

- **SDK:**
  - `Plugin.verify_credentials(config, credentials, *, upload=None) -> ConnectResult` is the credentials flow's one call. It opens, runs the privilege check (§3), reads the user and server version, and returns:
    - `external_id` = `<user>@<host>:<port>/<database>`;
    - `account` = the user;
    - `tenant` = `<host>:<port>/<database>` (SQLite: the file's name and size);
    - `tokens = None`.
  - **`ConnectResult.tokens` becomes `Grant | None`.** Core refuses `None` from `finish_connect` and anything else from `verify_credentials`.
  - **`Plugin.connection_secrets: ClassVar[frozenset[str]]`** is `connection_fields`' twin: `credentials_model` fields that only a stored connection supplies (`password`). Each must be optional, so boot's env parse still validates.
  - **Contract checks:** a `db_credentials` plugin writes `verify_credentials` and none of the OAuth three, and an `oauth2` plugin the reverse.
  - **The split:** `plugin.py` (385 lines) moves `validate_plugin` and its helpers to `inceptiq_sdk/validate.py` first.
- **Storage:**
  - `connection.secrets` (text, a JSON object of the secret fields) holds the password, plaintext like ADR 0003's tokens. **Sealing at rest stays in the parked production layer.**
  - Secrets are `SecretStr` in code, absent from `ConnectionRow` and every response model, and read by one function, `repos/connections.read_secrets`, called only by `service.open_connection`.
  - `NewConnection`'s tokens become optional, and it gains `secrets`.
- **Opening:**
  - `service.open_connection` passes `tokens=None`, the secrets, the pinned `address` (§4) and, for a file, an `upload` source (§5).
  - `registry.connection` merges the secrets over the deployment's credentials, and its cache compares a digest of the secrets and the file's sha256 as well as the config, so a changed password reopens in every process.
- **The API:** `POST /api/projects/{pid}/connections/{plugin_id}/credentials`, admins only.
  - **The request is multipart:**
    - `config` (JSON: the plugin's connection fields);
    - `secrets` (JSON: the secret fields);
    - `file`, optional.
  - **The checks, in order:**
    1. the plugin's auth is `db_credentials`;
    2. the fields are only `connection_fields` and `connection_secrets`, and `address` is never accepted from a client;
    3. the guard (§4);
    4. `verify_credentials`;
    5. store, health and resources as after an OAuth callback.
  - **Saving is the test.** Nothing is stored on a failure.
  - **The 422 reasons** each have fixed words, and none quotes the server: `invalid_field`, `address_refused` (with its code), `auth_refused`, `role_can_write` (with the privilege kinds), `tls_failed`, `unreachable`, `bad_file`. A file over the cap is a 413.
  - **Edit** is the same route: a blank password keeps the stored one only while `host` and `port` are unchanged, so an admin can't send a stored password to a new host; no file keeps the stored file.
  - The route goes in `core/api/connect.py` (255 lines); the credentials logic in a new `core/integrations/credentials.py`.

### 3. Read-only, enforced by the role and by us

- **The role, checked at connect and at every health check.** A role that can write is **refused** (`role_can_write`). The health check stores `failed` if write grants appear later. The UI shows a copyable read-only-role script per engine.
  - **Postgres:** refused for any of:
    - superuser, `createrole`, `createdb`, `replication` or `bypassrls`;
    - membership of `pg_write_server_files`, `pg_execute_server_program` or `pg_write_all_data`;
    - `has_table_privilege(…, 'INSERT,UPDATE,DELETE,TRUNCATE')` on any visible table;
    - a column-level `INSERT` or `UPDATE` grant on any visible column;
    - any of the above held by a role it is a member of (`pg_has_role(…, 'MEMBER')`), so a writer one `SET ROLE` away is refused too.

    `CREATE` on a schema is shown as a warning, not refused: PUBLIC holds it on `public` before Postgres 15.
  - **MySQL: an allow-list.** The effective grants, roles included (`SHOW GRANTS`), may hold only `USAGE`, `SELECT`, `SHOW VIEW` and `SHOW DATABASES`. Anything else (`ALL`, a write, `FILE`, `SUPER`, `GRANT OPTION`, `EXECUTE`, `TRIGGER`, a privilege a newer server adds) is refused, with the privileges found. A list of what's forbidden would miss what it didn't name.
  - **SQLite:** no role. It's an in-memory copy (§5).
- **The session, set by the plugin on every connection:**

  | Engine | Read-only | Limits |
  |---|---|---|
  | Postgres | `options=-c default_transaction_read_only=on`, and every read inside `BEGIN READ ONLY` | `statement_timeout` 5 s, `lock_timeout` 1 s, `idle_in_transaction_session_timeout` 10 s, `connect_timeout` 5 s |
  | MySQL | `SET SESSION TRANSACTION READ ONLY`, then `START TRANSACTION READ ONLY` | `MAX_EXECUTION_TIME` 5,000 ms (MariaDB: `max_statement_time` 5); connect, read and write timeouts 5, 10 and 10 s; **`local_infile` off** (a hostile server can otherwise ask for a local file) |
  | SQLite | `PRAGMA query_only = ON`, `trusted_schema = OFF`, no extensions | A progress handler aborts after 5 s |

- **The statements:** code builds each one from a `RowQuery` (§8) with SQLAlchemy Core, against the table as **reflected live**. An identifier that the live catalog doesn't list is refused before any SQL is sent. Every value is a bound parameter, and every read has a `LIMIT`. No caller passes SQL text, and no model ever writes it.
- **What comes back:** at most 200 rows a read, fetched as `limit + 1` to set `truncated`. Text values are cut at 1,000 characters (`# Note:`), and `other`-typed columns (binary, JSON, arrays, intervals) are never selected.

### 4. Any host, safely: core's guard

`core/integrations/netguard.py` uses the standard library only (`ipaddress`, `asyncio.getaddrinfo`).

- **When it runs:** on every open of a credentials connection with a host (not SQLite). It resolves the host once (with a 5 s limit), and **every** address must pass. Core passes the first as `address`, a config field only core sets, and the plugin connects to that IP. That defeats DNS rebinding. TLS still verifies the name the admin typed:
  - **Postgres:** `host` plus `hostaddr`;
  - **MySQL:** an `SSLContext` that checks the typed name, since PyMySQL hands the IP to `wrap_socket`.
- **Always refused:**
  - loopback, unspecified, multicast, reserved and link-local addresses, which include 169.254.169.254, the metadata server;
  - `fd00:ec2::254`;
  - the IPv4-mapped, 6to4 and NAT64 forms of any of these (normalised first);
  - **INCEPTIQ's own services by address and port:** `DATABASE_URL`, `REDIS_URL` and `IQ_SANDBOX_URL` when set, re-resolved at each check.
- **Refused unless allow-listed:** any other address that isn't globally routable (`not ip.is_global`): the private ranges, `fc00::/7` and CGNAT. On GCP these ranges are our own VPC (Cloud SQL, Memorystore).
- **The allow-list:** `IQ_DB_ALLOWED_NETWORKS` (CIDRs, empty by default).
  - **Boot fails** when it's malformed, when it overlaps link-local or the metadata addresses, or when it lists loopback outside `ENVIRONMENT=development` (rule 7).
  - **Own services stay refused** inside an allow-listed network.
- **Local development:**
  - **Compose's worker reaching a database on the Mac:** list `192.168.65.0/24` (Docker Desktop's `host.docker.internal`).
  - **Compose's own `demo-erpdb` (§12):** compose pins its network to `172.30.0.0/24`, and `.env.example` lists that range. Compose's Postgres and Redis on the same subnet stay refused by address and port.
  - **A worker on the host:** list `127.0.0.1/32`. Our Postgres on `localhost:5432` stays refused.
- **TLS (`tls`):**
  - **`verify`** (the default): full verification against the system CAs, or a `ca_pem` the admin pastes (config, not secret).
  - **`require`:** encrypted but unverified. The account card shows a warning.
  - **`off`:** only when `address` is inside an allow-listed network.
  - **There is no `prefer`.** A silent downgrade is a silent fallback (rule 7).
- **Logging:** a refusal logs `plugin.address_refused` with its reason code only. The 422 carries the same code; neither ever holds the host.

### 5. SQLite: an uploaded file, never a path

- **The upload:** stored per connection in `db_file` (§10), at most **20 MB** (`# Note:` a bigger database belongs on a server engine). Before storing, the upload must:
  - start with the SQLite header;
  - pass `PRAGMA quick_check`;
  - not be in WAL mode (the message says how to checkpoint it);
  - hold at least one table.
- **Opening:** `Connection.upload` is an `UploadSource` (`async () -> bytes`), set by core the way `tokens` is. The plugin loads the bytes with `sqlite3.Connection.deserialize` into memory, with the pragmas of §3. No path from a client is ever opened, and the file is never kept on the server's disk: the stored copy is `db_file`'s, and parsing the multipart upload may spool it to an unlinked temporary file (Starlette, over 1 MB), which the user accepted.

### 6. The schema index

- **`resources()`:**
  - lists every table and view in non-system schemas, at most 2,000 (`# Note:`);
  - the ref is `<schema>.<table>` (MySQL's schema is the database; SQLite's is `main`);
  - `attrs {schema, view, rows_estimate}`.

  The existing grouped checklist groups them by schema, as Jira's groups by site. A scope holds at most 200 tables (a 422 beyond that).
- **`export_config(scope)`** returns one `table` node for one in-scope ref. **Columns live in its attrs, not as nodes:** no query walks them, and a foreign key into a table outside the scope would be a dangling edge.

  The SDK's new `inceptiq_sdk/tables.py` defines:
  - **`TableAttrs`:**
    - `schema`, `name`, `view`, `comment` (at most 300 characters);
    - `rows_estimate` (`pg_class.reltuples`, `TABLE_ROWS`, or `count(*)` on SQLite);
    - `primary_key`;
    - `columns: [{name, type, db_type, nullable, comment, references: {table, column} | None, enum: [str] | None, values: [str] | None}]`, at most 200;
    - `sample: [row]`, at most 5.
  - **`ColumnType`:** `int`, `decimal`, `str`, `date`, `datetime`, `bool` or `other`.
  - **`check(node)`**, which the testkit runs too.
- **`values` is a code list:** a `str` column's distinct values, taken from the first 1,000 rows by primary key. They're kept only when there are at most 20 distinct values among at least 50 non-null rows, each at most 64 characters. They let the frame write a valid filter (`status = 'on_account'`). `enum` comes from the catalog, not from data.
- **The load:** `sync_resource` gains a fourth kind, `table` (`core/integrations/table_sync.py`). The steps:
  1. check the node;
  2. apply the personal-data marks (§7);
  3. drop the marked columns' `values`;
  4. upsert the one node (`system = plugin_id`, `object = ref = <schema>.<table>`);
  5. store the status `{status, columns, rows_estimate, synced_at}`.

  A table that leaves the scope goes through the existing `purge`.
- **When it runs:**
  - on scope save, Sync now and reconnect;
  - no cron, and no sync per CR: rows are read fresh at simulation (§8), and a read naming a column that has since gone fails as `schema_changed`, whose status asks for Sync now;
  - on the `tickets` queue: short jobs, since a 30-minute repo index can hold `index`. `# Note:` rename it `light` when a third kind uses it.
- **The splits:**
  - `sync.py` moves the repo path (`_attempt`) into `repo_sync.py` before the branch goes in;
  - `sync_queue.SYNCED` gains `database`, and `queue_for` routes it.

### 7. Personal data

- **Marks:** `core/integrations/sensitive.py` marks columns by name, using parts split on `_` and case:
  - contact details: email, phone, mobile, address, street, postcode or zip, IP;
  - government and financial IDs: ssn, national ID, tax ID, passport, licence, IBAN, card, CVV;
  - birth: dob, birth;
  - special categories: gender, sex, race, ethnicity, religion, health, medical;
  - names: `first`, `last`, `full`, `middle`, `given`, `family` or `surname` with `name`, and a bare `name` in a table whose name says person, user, employee, rep, contact, member or staff.

  **Primary keys aren't auto-marked** (review): the heuristic, and the foreign-key suggestion that follows it, leave a primary-key column alone, so the sample's rep IDs (`tabSales Person.name`, `R-017`) stay readable. An admin can still mark one.

  An admin marks or unmarks any column in the scope picker (`IntegrationScope.marks: [{table, column, sensitive}]`, JSON on `connection.scope`, no migration). Saving the marks re-syncs those tables.
- **A mark keeps a column's values from the model, and does nothing else:** a marked column has no `values`, so none of its data reaches the frame (the table below). Its name and type still go, so it can be mapped and filtered like any other.
- **Rows aren't masked or pseudonymised**. Samples and reads are stored and shown as read. The reasoning:
  - the business chooses the database and the read-only user, so a business that wants personal data out connects a masked copy;
  - deployed on the business's own platform, rows don't leave their system;
  - the only outbound path is the model prompt, and the marks guard it.

  Masking rows in the app can come back if a customer needs it.
- **Sample rows:** 5 per table, as read, on the table node, replaced on each sync, shown to admins only (the scope picker's table preview, to choose tables and check marks). **Column details are admin-only too:** for a non-admin, `GET …/tables` returns each table's ref, name and row estimate only, with its status line. **They are never `example` rows** (`current_fingerprint` never sees them) and never reach a model.
- **Retention:**
  - nodes go when their table leaves the scope or the connection goes;
  - `db_file` and `secrets` go with the connection (cascade);
  - rows stored on a simulation stay as that contract's evidence (ADR 0012 §7).
- **Logs:** no host, user, database, table or column name, value, SQL or password, ever. `plugin.read_rows` logs the connection, the counts (tables, columns, rows, `truncated`) and `duration_ms`.
- **What reaches a model, plainly:**

  | Data | PROTOLAB's frame (0012) | Any other model | Stored |
  |---|---|---|---|
  | Table and column names, types, keys, foreign keys, comments, row estimates | Yes, at most 40 tables (§8) | No | Node attrs |
  | Catalog `enum` values; `values` of unmarked columns | Yes | No | Node attrs |
  | Sample rows | **Never** | **Never** | Node attrs, as read (admins only) |
  | Rows read at simulation | **Never** (the sandbox runs on them) | **Never** | The simulation, as read |
  | Host, user, database, password, file | **Never** | **Never** | The connection row |

### 8. The read capability, for simulation

- **`Connection.read_rows(query: RowQuery) -> Rows`** is a method, **not a verb**, so it never becomes an agent tool (like `matches` and `checkout`).
  - **`RowQuery`:**
    - `table`: the base table's ref;
    - `columns: [{table, column}]`, 1–50;
    - `joins: [{column: {table, column}, to: {table, column}}]`, at most 3, many-to-one;
    - `where: [{column, op, value}]`, at most 10, combined with AND. `op` is one of `eq`, `ne`, `lt`, `le`, `gt`, `ge`, `in` (at most 50 values), `is_null` or `not_null`;
    - `limit`, 1–200.

    It is ordered by the base table's primary key, so a read repeats.
  - **`Rows`:** `{columns: [{table, column, type}], rows: [[Value]], truncated, provenance}`. Values carry no floats:
    - `int` as int;
    - `decimal`, and any float column, as exact decimal text;
    - `date` and `datetime` as ISO 8601;
    - `bool` as bool;
    - `str` as str.

    Provenance: `source_system` is the plugin, `source_ref` the base table, `source_version` the sha256 of its reflected columns.
- **Core's wrapper, `core/integrations/table_read.py`:**
  - **`table_list(session, project_id, *, text, limit=40)`** gives the frame its tables: the in-scope nodes without `sample`. When more than 40 are in scope, it keeps the 40 whose names and comments share the most words with `text`, ranked by code.
  - **`check_query(query, tables) -> list[str]`** checks that:
    - every table is in scope;
    - every column exists and isn't `other`;
    - every join follows an indexed foreign key, many-to-one;
    - every value suits its column's type (`in` and `eq` on a `str` column with `values` must use one of them).
  - **`read_rows(session, registry, project_id, query) -> Rows`** checks the connection is enabled and healthy, runs `check_query`, reads (10 s), and logs `plugin.read_rows`.

    Failures raise `ReadRefused` with one of `not_in_scope`, `schema_changed`, `invalid_query`, `auth_refused`, `timeout` or `unreachable`, and are never retried.

### 9. The UI: a design delta first

1. **The connect form** for a `db_credentials` plugin:
   - **Engine:** Postgres, MySQL, SQLite or BigQuery.
   - **For Postgres and MySQL:** host, port (the engine's default filled in), database, user, password (write-only; on edit, "leave blank to keep", unless the host or port changed), TLS (Verify, Require or Off, with what each means; Off only for allow-listed networks) and an optional CA certificate.
   - **For SQLite:** a file drop instead (up to 20 MB).
   - **For BigQuery:** billing project, one dataset and its location; the deployment identity is stated and no key field exists.
   - **Saving tests the connection.** Each 422 reason has plain words; `role_can_write` shows the privileges found and a copyable read-only-role script.
2. **The scope picker:** tables grouped by schema with row estimates. A table expands to its columns (type, key, foreign key, and a "personal data" toggle, pre-set by the heuristic) and its 5 sample rows, as read (admins).
3. **The status per table:** "14 columns · about 48,000 rows · read 20 s ago". `schema_changed` and the refusals get their own texts.
4. **The account card:** the user and `host:port/database`, with a TLS warning on Require.

The form is built for this plugin from its catalog entry, and the server validates against the plugin's models. A generic schema-driven form waits for a second credentials plugin.

**The database-connect design (15 Nov),** with these answers:
- Personal-data marks are checked after the first read, where the name heuristic has already marked columns. There's no pre-index preview route.
- The heuristic also suggests any column whose foreign key points at a marked column (e.g. `tabSales Team.sales_person` → `tabSales Person.name`, once an admin marks that key: §14 leaves primary keys unmarked). There's no "Mark it too" button.
- TLS Off outside `IQ_DB_ALLOWED_NETWORKS` is refused with 422 `address_refused`, code `tls_off`.
- `bad_file` carries a code: `not_sqlite`, `wal`, `damaged` or `no_tables`.
- `unreachable` says "ask your INCEPTIQ operator". Our egress IP is shown once the Cloud NAT address exists.
- Editors and viewers see each table's status line only; columns, marks and samples stay in the admin picker.

### 10. Migration `0015_database`

- `node.kind` also takes `table`.
- `connection.secrets` (text, null).
- `connection.details` (jsonb, null): the admin-only, non-secret connect details (server version, warnings, who set the password and when, the SQLite file's name and size), never a secret.
- **`db_file`:**
  - `connection_id`: the primary key, referencing `connection` with `ON DELETE CASCADE`;
  - `org_id`, `name`, `size`, `sha256`, `content bytea`, `uploaded_by`, `uploaded_at`.

  It's kept off `connection` so a 20 MB file never rides along on a connection read.
- **Numbering:** `0015`, after ADR 0012's `0011_simulation` to `0014_simulation_basis` (renumbered once those were on main). The downgrade drops `db_file`, `connection.secrets` and `connection.details`, deletes the `table` nodes, then narrows the kinds back.

### 11. Rule 9

Core sees a category (`database`), an auth kind (`db_credentials`), the SDK's `table` kind, `RowQuery`, `Rows`, `verify_credentials`, `read_rows`, and generic `host`, `port` and `address` fields. Engine names, drivers and dialect SQL live in `plugins/database/` and the web catalog. Core's tests use engine names only as opaque config values. The grep test from ADR 0011 extends to them.

### 12. Test databases and fixtures

- **Postgres:**
  - the plugin's integration tests use compose's Postgres, with a throwaway database `iq_dbtest` and roles `iq_reader` and `iq_writer` that the fixture creates;
  - they call the plugin directly, so the guard isn't in the way;
  - core's guard tests prove that same server is refused.
- **MySQL and MariaDB:** compose profile `dbs`.
  - **`test-mysql`:** `mysql:8.4`, port 3307.
  - **`demo-erpdb`:** `mariadb:11.4`, port 3308, the demo's "business database".

    Its tables are shaped like the ERPNext fork's (`tabSales Invoice`, `tabSales Invoice Item`, `tabCustomer`, `tabSales Person`, `tabSales Team`, `tabPayment Entry`), so the frame maps to the same names the fork's code reads. They're generated by `synthetic/erp_db.py` (standard library, writes SQL), with a read-only role `iq_reader`.
- **SQLite:** a temp file built by the test.
- **Recorded:**
  - `iq_database/recorded/catalog_<engine>.json` (reflection results) replays through the type mapping in the contract tests;
  - **`iq_database/recorded/demo_schema.json`, the stored `table` nodes of `demo-erpdb`** (marked, with `values`), is **the fixture for ADR 0012's 6 mapping cases**.
- **Removed from compose:** `oracle-free`, `mcp-toolbox`, `MCP_TOOLBOX_URL` and `config/toolbox/` (§13, on approval).

### 13. PRD 04's MCP Toolbox and Oracle plan: superseded and narrowed

- **MCP Toolbox for Databases is superseded.** Its tools are predefined per query in YAML, so it can't follow a live requirement's mapping, and it adds a service. The guarantees it gave (read-only, parameterised, no model-written SQL) are §3's.
- **The Oracle Database Free "UAT database" and the Oracle Fusion REST emulator** (04 §5, 07) are narrowed. Oracle isn't an engine "for now". The demo's business data comes from `demo-erpdb`, and the emulator is parked (decision 2).

## 14. Amended in code review (before merge)

| Change | Where |
|---|---|
| The database's `export_config` is sync-only, never an agent tool | §1 |
| Refusing a writer is an allow-list on MySQL (`USAGE`, `SELECT`, `SHOW VIEW`, `SHOW DATABASES`); Postgres also checks column-level grants and role memberships | §3 |
| Column details are admin-only: non-admins on `/tables` get ref, name and estimate | §7 |
| Primary keys aren't auto-marked, so rep IDs stay readable; an admin can still mark one. Confirmed | §7 |
| **Rows aren't masked or pseudonymised**: marks only keep a column's values from the model; samples are admin-only, shown as read. The business chooses the database and the read-only user (a masked copy if it wants personal data out); on the business's own platform rows don't leave their system; the only outbound path is the model prompt, which the marks guard. In-app masking can come back if a customer needs it | §6, §7, §8 |

## Options rejected

| Option | Why not |
|---|---|
| MCP Toolbox for Databases (PRD 04) | Queries are predefined per customer in YAML, so it can't serve a live requirement; it's one more service; we'd still need the host guard and the role check. |
| A plugin per engine | Three manifests, three connect flows, three connections per project, for what is one form with an engine field. |
| The drivers in the plugin, behind its own `engines/` facade | An exception to "plugins import only `inceptiq_sdk`". The user kept the rule. |
| asyncmy or aiomysql | A C extension, or slower maintenance, for throughput a few capped reads don't need. PyMySQL in a thread is enough. |
| Rows as `export_transactions` | Verbs become agent tools (PRD 04 §2.1), so rows could reach a model. |
| Model-written SQL, even checked | Rule: never run LLM-written SQL (06 §7). Code builds it from a validated `RowQuery`. |
| Warn on a writable role | A stored credential that can write is a bigger loss if leaked, with sealing parked. Refused, with the script to make a read-only role. |
| TLS `prefer` | A silent downgrade (rule 7). |
| SQLite by server path | It would read the server's own files. Uploads only. |
| Columns as nodes with `contains` and FK edges | No query walks them, and foreign keys out of scope would dangle. |
| A schema sync cron, or one per CR | Rows are read fresh at simulation; a stale column fails as `schema_changed` with Sync now. |
| Sample rows as `example` rows | They'd move `current_fingerprint` (0012 §4). |

## Consequences

- A business connects Postgres, MySQL, MariaDB or SQLite from any reachable host, or an uploaded file. On GCP, public hosts need our egress IP: a static Cloud NAT address, added to the Terraform runtime TODOs. Private connectivity (VPN, peering) is a production item.
- One more new dependency (PyMySQL). SQLAlchemy becomes an SDK dependency as well as core's; psycopg and PyMySQL are the plugin's declared drivers.
- A business's table and column names, comments and code values reach the frame's model provider (decision 3).
- Rows are stored and shown as read, personal data included: a business that wants it out connects a masked copy (§7).
- Ceilings, each `# Note:`: 20 MB files, 2,000 listed tables, 200 in scope, 40 sent to the frame, 200 rows a read, 1,000-character text, no connection pool, one database per project.

**Contracts, schemas, migrations:**
- **The SDK (a minor version):** `tables.py` (`TableAttrs`, `ColumnType`, `RowQuery`, `Rows`, `check`); `Plugin.verify_credentials` and `connection_secrets`; `Connection.read_rows` and `upload` (`UploadSource`); `ConnectResult.tokens` optional; `validate.py` split out.
- **Core:** `NewConnection.secrets`, with its tokens optional; `IntegrationScope.marks`; `IQ_DB_ALLOWED_NETWORKS`; the credentials route; `GET /api/projects/{pid}/connections/{cid}/tables` (for admins, columns, marks and `sample`; for everyone else, ref, name and row estimate; in a new `core/api/tables.py`); `make gen-api`.
- **The SQL facade's import contracts,** and **migration `0015_database`.**

- **04:** §2.1 (the `db_credentials` flow, `verify_credentials`, `read_rows` isn't a verb); §2.3 ("or a database's credentials"); §3 (the intro: OAuth, except the database; the `database` row: engines, a read-only role checked at connect, credentials on the row with sealing parked, schema on save and Sync now, rows fresh per simulation; MVP accounts: `demo-erpdb`, no Oracle Free); §5 (parked); §6 (the read-only database user is in now).
- **01:** FR-1 AC2, and §"Built and live" ("Database through MCP Toolbox", "Oracle Fusion emulator").
- **05:** §2 (the `table` kind, `db_file`, `connection.secrets`); §6 (Databases: schema on save and Sync now, rows per simulation).
- **06:** §4 (no MCP Toolbox); §6 (compose: the `dbs` profile, no `oracle-free` or `mcp-toolbox`); §7 (the guard and the read-only enforcement).
- **07** (the UAT database row) · **10** (Oracle Free in week 1) · **11** §4 (the form, the table scope) · **13** §5 (the driver contract) · **16** §3 (`plugin.read_rows`, `plugin.address_refused`) · **the decision log.**

## Decisions

| # | Question | Decided |
|---|---|---|
| 1 | **A role that can write:** refuse it at connect, or connect with a warning? | **Refuse,** with a copyable read-only-role script. We enforce read-only anyway, but a stored writable credential is a bigger loss while sealing is parked. |
| 2 | **The Oracle plan:** drop Oracle Free and MCP Toolbox from the stack and park the Oracle Fusion emulator, with the demo's business data in a MariaDB `demo-erpdb` shaped like the ERPNext fork's tables? | **Yes.** It matches your three engines and the fork PROTOLAB reads, and it frees about 2 GB of RAM locally. The emulator's credit memos become ERPNext credit notes (returns against a Sales Invoice). |
| 3 | **What the frame's model sees:** table and column names, comments, and code values of unmarked columns (at most 20 per column), sent to the frame's provider. Rows and samples never. Accept? | **Accept.** Without the code values, filters guess at real values. Marked columns never send values. |
| 4 | **Sample rows ("stored as examples if required"):** 5 masked rows per table, shown to admins in the scope picker only, never to a model? | **Yes, 5, admins only** (shown as read since 16 Nov, §14). They help an admin choose tables and check the personal-data marks; simulation reads fresh rows anyway. |
| 5 | **One database per project** for the MVP (ADR 0003's one connection per plugin)? | **Yes.** A second database in one project is a later change to the unique key. |
| 6 | **Adding PyMySQL** (MIT, pure Python) as the plugin's MySQL and MariaDB driver? | **Yes.** It's the smallest well-maintained option; asyncmy needs a C extension for speed we don't need. |
| 7 | **Where the drivers sit:** in the plugin, as an exception to "plugins import only `inceptiq_sdk`", or behind an SDK facade? | **The SDK** (`inceptiq_sdk.sql`, §1), keeping the rule. |
