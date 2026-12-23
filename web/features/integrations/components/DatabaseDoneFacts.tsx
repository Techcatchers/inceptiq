"use client";

// What's now true once a database is connected (approved database-connect design): who it reads as
// and where, that it can only read, each table's first read (the first 4, then the rest one press
// away), the personal-data marks with the way back to check them, when rows are read, and who uses
// it. Rows aren't masked: a mark keeps a column's values from a model.
import type { ReactNode } from "react";
import { CircleCheck } from "@/ui/icons";
import { TextLink } from "@/ui/link";
import { ShowMore } from "@/ui/show-more";
import { usePeople } from "@/features/profile/hooks";
import type { Person } from "@/features/profile/api";
import type { Connection } from "../api";
import type { Table } from "../database-api";
import { engineOf, engineWords, sizeWords, tlsOf, type Tls } from "../database-helpers";
import { useTables } from "../database-hooks";
import { connectHref, personName, resourceRows } from "../helpers";
import { DoneResource } from "./DoneResource";

const FIRST = 4;
const SERVER_TLS: Record<Tls, string> = {
  verify: "encrypted, certificate verified",
  require: "encrypted, not verified",
  off: "not encrypted: an allow-listed network",
};

function marksFact(tables: Table[] | undefined): string {
  const read = (tables ?? []).flatMap((t) => (t.detail ? [t.detail] : []));
  if (read.length === 0) return "Counted once the tables are read.";
  const per = read.map((d) => d.columns.filter((c) => c.sensitive).length);
  const columns = per.reduce((a, b) => a + b, 0);
  const inTables = per.filter((n) => n > 0).length;
  return `${String(columns)} ${columns === 1 ? "column" : "columns"} in ${String(inTables)} ${inTables === 1 ? "table" : "tables"}, marked by their names or because they refer to a marked column. Their values never go to a model, and their codes aren't kept.`;
}

interface Props {
  connection: Connection;
  projectId: string;
  projectName: string;
}

function accessFact(file: boolean, bigquery: boolean, user: ReactNode) {
  if (file) return "Read-only. INCEPTIQ reads a copy in memory; your file isn't changed.";
  if (bigquery) {
    return "Read-only by construction. INCEPTIQ only builds SELECT queries; IAM must grant Data Viewer on the dataset and Job User on the project.";
  }
  return (
    <>
      Read-only. {user} can only read: checked now and at every health check. INCEPTIQ also opens
      every session read-only.
    </>
  );
}

function whoFacts({ connection: c }: Props, people: Person[]) {
  const credentials = c.credentials;
  const file = credentials?.file;
  const user = <code translate="no">{c.account ?? "–"}</code>;
  const engine = credentials && engineWords(credentials);
  const bigquery = credentials && engineOf(credentials) === "bigquery";
  return [
    {
      term: "Connected as",
      value: file ? (
        <>
          <code translate="no">{file.name}</code> · {sizeWords(file.size)}, by{" "}
          {personName(people, c.created_by)}
        </>
      ) : (
        <>
          {user}, by {personName(people, c.created_by)}
        </>
      ),
    },
    ...(!file && c.tenant
      ? [
          {
            term: "Server",
            value: (
              <span className="grid gap-0.5">
                <code translate="no">{c.tenant}</code>
                {credentials && engine && (
                  <span className="text-meta text-ink-muted">
                    {engine.name}
                    {!bigquery && ` · ${SERVER_TLS[tlsOf(credentials)]}`}
                  </span>
                )}
              </span>
            ),
          },
        ]
      : []),
    {
      term: "Access",
      value: (
        <span className="flex items-start gap-2">
          <CircleCheck aria-hidden="true" className="text-success mt-0.5 size-4 shrink-0" />
          <span>{accessFact(Boolean(file), Boolean(bigquery), user)}</span>
        </span>
      ),
    },
  ];
}

function tableFacts({ connection: c, projectName }: Props, tables: Table[] | undefined) {
  const rows = resourceRows(c);
  const list = (items: typeof rows) => (
    <ul className="grid gap-2">
      {items.map((r) => (
        <DoneResource key={r.ref} row={r} connection={c} />
      ))}
    </ul>
  );
  return [
    {
      term: "Tables",
      value: (
        <div className="grid gap-2">
          {list(rows.slice(0, FIRST))}
          {rows.length > FIRST && (
            <ShowMore label={`Show ${String(rows.length - FIRST)} more`}>
              {list(rows.slice(FIRST))}
            </ShowMore>
          )}
        </div>
      ),
    },
    {
      term: "Personal data",
      value: (
        <span className="grid justify-items-start gap-1">
          <span>{marksFact(tables)}</span>
          <TextLink href={connectHref(c.plugin_id, "scope")}>Check the marks</TextLink>
        </span>
      ),
    },
    {
      term: "Rows",
      value:
        "Read fresh when PROTOLAB simulates a change, at most 200 a read. Rows and sample rows never reach a model.",
    },
    {
      term: "Who uses it",
      value: <>Everyone in {projectName}</>,
    },
  ];
}

export function DatabaseDoneFacts(props: Props) {
  const people = usePeople().data ?? [];
  const tables = useTables(props.projectId, props.connection);
  const facts = [...whoFacts(props, people), ...tableFacts(props, tables.data)];
  return (
    <dl className="grid grid-cols-1 sm:grid-cols-[9rem_minmax(0,1fr)]">
      {facts.map((row) => (
        <div
          key={row.term}
          className="border-hairline grid gap-1 py-3 not-first:border-t sm:col-span-2 sm:grid-cols-subgrid"
        >
          <dt className="text-ink-muted">{row.term}</dt>
          <dd className="min-w-0 [overflow-wrap:anywhere]">{row.value}</dd>
        </div>
      ))}
    </dl>
  );
}
