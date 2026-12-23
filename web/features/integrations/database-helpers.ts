// Pure logic for a database connection (ADR 0013 §9, the approved database-connect design):
// the credentials form's fields and rules, what each refusal and failure code
// says, and the words for tables, rows and files. The API sends codes, never the server's text; every
// sentence here is ours. No React; tested on its own.
import { formatCount } from "@/lib/numbers";
import type { Credentials, Mark } from "./api";
import { CATALOG } from "./catalog";

export type Engine = "postgres" | "mysql" | "sqlite" | "bigquery";
export type Tls = "verify" | "require" | "off";
export type Field =
  | "host"
  | "port"
  | "database"
  | "user"
  | "password"
  | "file"
  | "ca"
  | "project"
  | "dataset"
  | "location";

export const ENGINES: readonly { id: Engine; label: string }[] = [
  { id: "postgres", label: "Postgres" },
  { id: "mysql", label: "MySQL" },
  { id: "sqlite", label: "SQLite" },
  { id: "bigquery", label: "BigQuery" },
];
const DEFAULT_PORT: Record<Engine, string> = {
  postgres: "5432",
  mysql: "3306",
  sqlite: "",
  bigquery: "",
};
/** The upload's cap, as the API's (`credentials.MAX_FILE_BYTES`). */
export const MAX_FILE_BYTES = 20 * 1024 * 1024;

/** A plugin that connects by a form saving tests, not a sign-in on the vendor. */
export const isCredentials = (pluginId: string) =>
  CATALOG.some((e) => e.id === pluginId && e.connect === "credentials");

/** Text with code in it: plain strings, and `{ code }` for a host, a user or a statement. */
export type Words = (string | { code: string })[];

export interface DbForm {
  engine: Engine;
  host: string;
  port: string;
  database: string;
  user: string;
  /** Write-only: never filled from the API. */
  password: string;
  tls: Tls;
  ca: string;
  file: File | null;
  project: string;
  dataset: string;
  location: string;
}

export const EMPTY_FORM: DbForm = {
  engine: "postgres",
  host: "",
  port: DEFAULT_PORT.postgres,
  database: "",
  user: "",
  password: "",
  tls: "verify",
  ca: "",
  file: null,
  project: "",
  dataset: "",
  location: "US",
};

const text = (value: unknown) =>
  typeof value === "string" ? value : typeof value === "number" ? String(value) : "";
const asEngine = (value: unknown): Engine =>
  ENGINES.find((e) => e.id === value)?.id ?? EMPTY_FORM.engine;
const asTls = (value: unknown): Tls =>
  value === "require" || value === "off" ? value : EMPTY_FORM.tls;

/** The edit form, from what the API sends admins: never the password, the file or the CA. */
export function formFrom(credentials: Credentials): DbForm {
  const c = credentials.config;
  return {
    ...EMPTY_FORM,
    engine: asEngine(c.engine),
    host: text(c.host),
    port: text(c.port),
    database: text(c.database),
    user: text(c.user),
    tls: asTls(c.tls),
    project: text(c.project),
    dataset: text(c.dataset),
    location: text(c.location) || "US",
  };
}

/** The port follows the engine's default until someone types their own. */
export function withEngine(form: DbForm, engine: Engine): DbForm {
  const typed = form.port !== DEFAULT_PORT[form.engine];
  return { ...form, engine, port: typed ? form.port : DEFAULT_PORT[engine] };
}

/** On edit, the stored password is kept only while the host and port are the same:
 * pointed elsewhere, it must be typed again. A first connect always needs one. */
export function passwordRequired(form: DbForm, initial: DbForm | null): boolean {
  if (form.engine === "sqlite" || form.engine === "bigquery") return false;
  return !initial || form.host.trim() !== initial.host || form.port.trim() !== initial.port;
}

/** On edit, the stored CA certificate is kept while the host, port and encryption are the same (the
 * API's rule, ADR 0013 §2); pointed elsewhere, it must be pasted again. Null: none is stored. */
export function caKept(form: DbForm, initial: DbForm | null, stored: boolean): boolean | null {
  if (!stored || !initial) return null;
  return (
    form.host.trim() === initial.host &&
    form.port.trim() === initial.port &&
    form.tls === initial.tls
  );
}

function bigQueryMissing(form: DbForm): { field: Field; message: string } | null {
  for (const field of ["project", "dataset", "location"] as const) {
    if (!form[field].trim()) return { field, message: `Enter the ${field}.` };
  }
  return null;
}

function serverMissing(
  form: DbForm,
  initial: DbForm | null,
): { field: Field; message: string } | null {
  for (const field of ["host", "port", "database", "user"] as const) {
    if (!form[field].trim()) return { field, message: `Enter the ${field}.` };
  }
  const port = Number(form.port.trim());
  if (!Number.isInteger(port) || port < 1 || port > 65535) {
    return { field: "port", message: "Enter a port from 1 to 65535." };
  }
  if (!form.password && passwordRequired(form, initial)) {
    return {
      field: "password",
      message: initial
        ? "Type the password again: it isn't sent to a new host."
        : "Enter the password.",
    };
  }
  return null;
}

/** The first field the form can't send yet, and what to say under it; null when it can go. */
export function missingField(
  form: DbForm,
  initial: DbForm | null,
): { field: Field; message: string } | null {
  if (form.engine === "sqlite") {
    return form.file || initial ? null : { field: "file", message: "Choose a SQLite file first." };
  }
  if (form.engine === "bigquery") {
    return bigQueryMissing(form);
  }
  return serverMissing(form, initial);
}

/** The multipart form's parts. A blank password is left out: on edit, the stored one is kept. */
export function requestOf(form: DbForm): {
  config: Record<string, unknown>;
  secrets: Record<string, string>;
  file: File | null;
} {
  if (form.engine === "sqlite")
    return { config: { engine: "sqlite" }, secrets: {}, file: form.file };
  if (form.engine === "bigquery") {
    return {
      config: {
        engine: "bigquery",
        project: form.project.trim(),
        dataset: form.dataset.trim(),
        location: form.location.trim(),
      },
      secrets: {},
      file: null,
    };
  }
  const config: Record<string, unknown> = {
    engine: form.engine,
    host: form.host.trim(),
    port: Number(form.port.trim()),
    database: form.database.trim(),
    user: form.user.trim(),
    tls: form.tls,
  };
  if (form.tls === "verify" && form.ca.trim()) config.ca_pem = form.ca.trim();
  return { config, secrets: form.password ? { password: form.password } : {}, file: null };
}

/** The read-only user's script, filled with the form's database name. */
export function scriptText(engine: Engine, database: string): string {
  const db = database.trim() || "your_database";
  if (engine === "postgres") {
    return [
      "CREATE ROLE iq_reader LOGIN PASSWORD 'choose-a-password';",
      `GRANT CONNECT ON DATABASE ${db} TO iq_reader;`,
      "GRANT USAGE ON SCHEMA public TO iq_reader;",
      "GRANT SELECT ON ALL TABLES IN SCHEMA public TO iq_reader;",
      "ALTER DEFAULT PRIVILEGES IN SCHEMA public GRANT SELECT ON TABLES TO iq_reader;",
      "-- Repeat the last three lines for each schema INCEPTIQ should read.",
    ].join("\n");
  }
  if (engine === "bigquery") return "";
  return [
    "CREATE USER 'iq_reader'@'%' IDENTIFIED BY 'choose-a-password';",
    `GRANT SELECT, SHOW VIEW ON \`${db}\`.* TO 'iq_reader'@'%';`,
  ].join("\n");
}

/** "4.2 MB", "380 KB". */
export function sizeWords(bytes: number): string {
  if (bytes < 1024 * 1024) return `${String(Math.max(1, Math.round(bytes / 1024)))} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
}

/** Over the cap, in the browser or as the API's 413. */
export const tooBig = (bytes: number): Words => [
  `This file is ${sizeWords(bytes)}; the limit is 20 MB. A database this size belongs on a Postgres or MySQL server. Nothing was saved.`,
];

/** "about 3,240 rows" (an estimate), "5 rows" (exact, on SQLite), "rows not estimated". */
export function rowsWords(n: number | null | undefined, exact = false): string {
  if (n == null) return "rows not estimated";
  const rows = `${formatCount(n)} ${n === 1 ? "row" : "rows"}`;
  return exact ? rows : `about ${rows}`;
}

/** A table's name from its ref ("erp_demo.tabSales Invoice"), and its schema. */
export const tableName = (ref: string) => ref.slice(ref.indexOf(".") + 1);
export const schemaOf = (ref: string) => ref.slice(0, Math.max(0, ref.indexOf(".")));

const ENGINE_LABEL: Record<Engine, string> = {
  postgres: "Postgres",
  mysql: "MySQL",
  sqlite: "SQLite",
  bigquery: "BigQuery",
};

/** "MariaDB 11.4 (connects as MySQL)", "Postgres 14.12", or the engine alone before a version. */
export function engineWords(credentials: Credentials): { name: string; note: string | null } {
  const engine = asEngine(credentials.config.engine);
  const version = credentials.server_version;
  if (!version) return { name: ENGINE_LABEL[engine], note: null };
  const maria = engine === "mysql" && /mariadb/i.test(version);
  return { name: version, note: maria ? "connects as MySQL" : null };
}

export const engineOf = (credentials: Credentials) => asEngine(credentials.config.engine);
export const tlsOf = (credentials: Credentials) => asTls(credentials.config.tls);

/** The encryption, in words; Require is the warning line instead. */
export const TLS_WORDS: Record<Tls, string> = {
  verify: "TLS, certificate verified",
  require: "Encrypted, not verified",
  off: "Not encrypted: an allow-listed network",
};

export const REQUIRE_WARNING =
  "The server's certificate isn't checked, so a server pretending to be this one wouldn't be noticed. Switch to Verify once it has a trusted certificate, or add its CA.";

/** A table read's failure, or a simulation's finding, by its code; null when there's none. */
export function readReason(code: string | null | undefined): string | null {
  switch (code) {
    case null:
    case undefined:
      return null;
    case "schema_changed":
      return "A simulation asked for a column that's no longer there. Read the table again so simulations use the columns it has now.";
    case "timeout":
      return "The read took too long and was stopped. A busy server can do this; read it again in a few minutes.";
    case "not_found":
      return "The table is no longer in the database, or the user can no longer see it.";
    case "auth_refused":
      return "The database refused the stored user or password. An admin can change the connection details.";
    case "unreachable":
      return "The database didn't answer. Read it again in a few minutes.";
    case "out_of_scope":
      return "The table isn't one this project uses any more.";
    default:
      return "The read failed. Read it again in a few minutes.";
  }
}

/** The admin's overrides after a checkbox: a mark equal to the suggestion isn't an override. */
export function setMark(
  marks: Mark[],
  { table, column, sensitive, suggested }: Mark & { suggested: boolean },
): Mark[] {
  const rest = marks.filter((m) => !(m.table === table && m.column === column));
  return sensitive === suggested ? rest : [...rest, { table, column, sensitive }];
}

/** A column's mark as the picker holds it: the override, else the suggestion. */
export function markOf(marks: Mark[], table: string, column: { name: string; suggested: boolean }) {
  return (
    marks.find((m) => m.table === table && m.column === column.name)?.sensitive ?? column.suggested
  );
}

/** The marks that differ from what was last read, by table: saving reads those tables again. */
export function changedMarks(
  marks: Mark[],
  tables: { ref: string; columns: { name: string; sensitive: boolean; suggested: boolean }[] }[],
): { count: number; tables: string[] } {
  let count = 0;
  const changed: string[] = [];
  for (const t of tables) {
    const n = t.columns.filter((c) => markOf(marks, t.ref, c) !== c.sensitive).length;
    count += n;
    if (n > 0) changed.push(tableName(t.ref));
  }
  return { count, tables: changed };
}

/** At most this many tables in a scope (the API's 422 says the same). */
export const MAX_TABLES = 200;

/** "14 columns · about 3,240 rows", from a table's read; null before it's read. */
export function readCounts(
  read: { columns?: number | null; rows_estimate?: number | null } | null | undefined,
  exact = false,
): string | null {
  if (read?.columns == null) return null;
  return `${String(read.columns)} ${read.columns === 1 ? "column" : "columns"} · ${rowsWords(read.rows_estimate, exact)}`;
}
