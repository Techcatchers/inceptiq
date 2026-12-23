// A database connection's facts, as rows (approved database-connect design): the account card's (who
// it reads as, where, the engine, encryption, read-only) or the connection details card's (the same,
// with the stored password in place of read-only). A file reads as its name, size and upload. Require
// and Postgres's CREATE on `public` are warning lines. Only from what the API sends admins.
import type { ReactNode } from "react";
import { formatDate, formatWhen } from "@/lib/dates";
import { CircleCheck } from "@/ui/icons";
import type { Person } from "@/features/profile/api";
import type { Connection, Credentials } from "../api";
import {
  REQUIRE_WARNING,
  TLS_WORDS,
  engineOf,
  engineWords,
  sizeWords,
  tlsOf,
} from "../database-helpers";
import { personName } from "../helpers";
import { WarningLine } from "./WarningLine";

const code = (text: string) => <code translate="no">{text}</code>;

function encryption(credentials: Credentials): ReactNode {
  if (tlsOf(credentials) !== "require") return TLS_WORDS[tlsOf(credentials)];
  return <WarningLine lead="Encrypted, not verified.">{REQUIRE_WARNING}</WarningLine>;
}

function readOnly(user: string, credentials: Credentials): ReactNode {
  if (credentials.warnings.includes("create_on_schema")) {
    return (
      <WarningLine lead="Reads only, with one exception:">
        {code(user)} can create tables in schema {code("public")}, as everyone can before Postgres
        15. INCEPTIQ never does; to remove it, run{" "}
        {code("REVOKE CREATE ON SCHEMA public FROM PUBLIC;")}
      </WarningLine>
    );
  }
  return (
    <span className="flex items-start gap-2">
      <CircleCheck aria-hidden="true" className="text-success mt-0.5 size-4 shrink-0" />
      <span>Checked: {code(user)} can only read.</span>
    </span>
  );
}

function engineFact(credentials: Credentials): ReactNode {
  const { name, note } = engineWords(credentials);
  return (
    <>
      {name}
      {note && <span className="text-meta text-ink-muted"> ({note})</span>}
    </>
  );
}

function fileRows(file: NonNullable<Credentials["file"]>, people: Person[]) {
  return [
    { term: "File", value: code(file.name) },
    { term: "Size", value: sizeWords(file.size) },
    {
      term: "Uploaded",
      value: `by ${personName(people, file.uploaded_by)}, ${formatWhen(file.uploaded_at)}`,
    },
  ];
}

interface Props {
  connection: Connection;
  credentials: Credentials;
  people: Person[];
  /** "account": the connect flow's card; "details": the connection page's. */
  variant: "account" | "details";
}

function rows({ connection: c, credentials, people, variant }: Props) {
  const user = c.account ?? "";
  if (credentials.file || engineOf(credentials) === "sqlite") {
    const file = credentials.file ? fileRows(credentials.file, people) : [];
    return [
      ...file,
      { term: "Read-only", value: "INCEPTIQ reads a copy in memory; your file isn't changed." },
    ];
  }
  if (engineOf(credentials) === "bigquery") {
    const config = credentials.config;
    return [
      { term: "Engine", value: engineFact(credentials) },
      { term: "Google identity", value: code(user) },
      { term: "Dataset", value: code(`${String(config.project)}/${String(config.dataset)}`) },
      { term: "Location", value: code(String(config.location)) },
      {
        term: "Read-only",
        value:
          "INCEPTIQ only builds SELECT queries. Grant this identity BigQuery Data Viewer on the dataset and BigQuery Job User on the project.",
      },
    ];
  }
  const set = credentials.secrets_set;
  const facts = {
    user: { term: "Database user", value: code(user) },
    server: { term: "Server", value: c.tenant ? code(c.tenant) : "–" },
    engine: { term: "Engine", value: engineFact(credentials) },
    tls: { term: "Encryption", value: encryption(credentials) },
  };
  if (variant === "account") {
    return [
      facts.user,
      facts.server,
      facts.engine,
      facts.tls,
      { term: "Read-only", value: readOnly(user, credentials) },
    ];
  }
  const password = (
    <>
      Stored
      <span className="text-meta text-ink-muted">
        {" "}
        · never shown again
        {set && ` · set by ${personName(people, set.by)} on ${formatDate(set.at)}`}
      </span>
    </>
  );
  return [facts.engine, facts.server, facts.user, { term: "Password", value: password }, facts.tls];
}

export function DatabaseFacts(props: Props) {
  return (
    <dl className="grid gap-x-6 gap-y-2 sm:grid-cols-[10rem_minmax(0,1fr)]">
      {rows(props).map((row) => (
        <div key={row.term} className="grid gap-0.5 sm:col-span-2 sm:grid-cols-subgrid">
          <dt className="text-ink-muted">{row.term}</dt>
          <dd className="min-w-0 [overflow-wrap:anywhere]">{row.value}</dd>
        </div>
      ))}
    </dl>
  );
}
