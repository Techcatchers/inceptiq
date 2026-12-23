"use client";

// What's now true once connected (approved OAuth delta, screens 2 and 3), as a ruled list: who it reads
// as and who connected it, what the project uses and how each first read is going, access, the
// sign-in, the first read, who uses it. A tickets connection also says what makes CRs (its filter, from
// when, and how many match today) and how often it's checked.
import type { ReactNode } from "react";
import { formatClock } from "@/lib/dates";
import { usePeople } from "@/features/profile/hooks";
import type { Connection } from "../api";
import {
  accessKind,
  capitalised,
  nounsOf,
  personName,
  placeLabel,
  pluginName,
  resourceRows,
  scopedReads,
} from "../helpers";
import { isTickets } from "../tickets-helpers";
import { DoneResource } from "./DoneResource";

/** "Make CRs from": the saved filter, from when it counts, and today's matches, which stay context. */
function intakeFact(c: Connection): ReactNode {
  const rule = c.scope.intake;
  if (!rule) return "None: read for context only";
  return (
    <span className="grid gap-0.5">
      <code translate="no" className="[overflow-wrap:anywhere]">
        {rule.filter}
      </code>
      <span className="text-meta text-ink-muted tabular-nums">
        {rule.since && (
          <>
            Issues created or updated from{" "}
            <time dateTime={rule.since}>{formatClock(rule.since)}</time> on.{" "}
          </>
        )}
        {rule.matches != null &&
          `${String(rule.matches)} match today and stay context until they change.`}
      </span>
    </span>
  );
}

function firstRead(c: Connection): string {
  const reads = scopedReads(c);
  if (reads.some((r) => r.status === "queued" || r.status === "running")) {
    return "Running in the background. Requests submitted now wait for it.";
  }
  if (reads.some((r) => r.status === "failed")) return "Finished, except what's marked Failed.";
  if (reads.length > 0) {
    return isTickets(c.plugin_id)
      ? `Done. ${pluginName(c.plugin_id)} is checked for changes every 30 s.`
      : "Done.";
  }
  return "When the first request needs it.";
}

export function DoneFacts({
  connection: c,
  projectName,
}: {
  connection: Connection;
  projectName: string;
}) {
  const people = usePeople().data ?? [];
  const name = pluginName(c.plugin_id);
  const where = placeLabel(c);
  const rows = [
    {
      term: "Connected as",
      value: (
        <>
          {c.account &&
            (isTickets(c.plugin_id) ? (
              <span translate="no">{c.account}</span>
            ) : (
              <code translate="no">{c.account}</code>
            ))}
          {c.account ? ", by " : "By "}
          {personName(people, c.created_by)}
        </>
      ),
    },
    ...(c.tenant ? [{ term: where, value: <span translate="no">{c.tenant}</span> }] : []),
    {
      term: capitalised(nounsOf(c.plugin_id).many),
      value: (
        <ul className="grid gap-2">
          {resourceRows(c).map((r) => (
            <DoneResource key={r.ref} row={r} connection={c} />
          ))}
        </ul>
      ),
    },
    ...(isTickets(c.plugin_id) ? [{ term: "Make CRs from", value: intakeFact(c) }] : []),
    { term: "Access", value: accessKind(c.scopes) === "read-only" ? "Read-only" : "Can write" },
    {
      term: "Sign-in",
      value: `Refreshes automatically. If ${name} ever ends it, admins are asked to reconnect.`,
    },
    { term: "First read", value: firstRead(c) },
    {
      term: "Who uses it",
      value: <>Everyone in {projectName}</>,
    },
  ];
  return (
    <dl className="grid grid-cols-1 sm:grid-cols-[9rem_minmax(0,1fr)]">
      {rows.map((row) => (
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
