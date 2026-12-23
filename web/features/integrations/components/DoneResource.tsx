// One repo or model on the Connected step, with its first read as it goes: Reading…, then Read and
// when, or Failed with the API's reason for it. Icon and label, never colour alone. A Jira project
// shows its key, its counts, and the read as "20 s ago" (it's read every 30 s).
import { formatClock, formatTime } from "@/lib/dates";
import { StatusLabel } from "@/ui/status-label";
import type { Connection } from "../api";
import { isCredentials, readCounts, tableName } from "../database-helpers";
import { readStatus, resourceLabel, type ResourceRow } from "../helpers";
import { reasonOf } from "../reads";
import { isTickets, projectKey, relativeRead, ticketCounts } from "../tickets-helpers";
import { ProjectKey } from "./ProjectKey";

/** "Read 10:52", or "Read 20 s ago" for a project read every 30 s; else the status's own words. */
function readLabel(row: ResourceRow, { c, tickets }: { c: Connection; tickets: boolean }) {
  const read = row.read;
  const finished = read?.status === "ok" || read?.status === "unchanged" ? read.finished_at : null;
  if (!finished) return readStatus(row, c).label;
  return (
    <>
      Read{" "}
      <time dateTime={finished} title={tickets ? formatTime(finished) : undefined}>
        {tickets ? relativeRead(finished) : formatClock(finished)}
      </time>
    </>
  );
}

export function DoneResource({ row, connection: c }: { row: ResourceRow; connection: Connection }) {
  const tickets = isTickets(c.plugin_id);
  const table = isCredentials(c.plugin_id);
  const label = resourceLabel(row, c.plugin_id).name ?? (
    <code translate="no">{table ? tableName(row.ref) : row.ref}</code>
  );
  const counts = tickets
    ? ticketCounts(row.read)
    : table
      ? readCounts(row.read, c.credentials?.config.engine === "sqlite")
      : null;
  return (
    <li className="grid gap-0.5">
      <span className="flex flex-wrap items-baseline justify-between gap-x-3">
        <span className="flex min-w-0 flex-wrap items-center gap-x-2">
          {label}
          {tickets && <ProjectKey>{projectKey(row.ref)}</ProjectKey>}
        </span>
        <StatusLabel tone={readStatus(row, c).tone} className="text-meta">
          {readLabel(row, { c, tickets: tickets || table })}
        </StatusLabel>
      </span>
      {counts && <span className="text-meta text-ink-muted tabular-nums">{counts}</span>}
      {reasonOf(row, c.plugin_id) && (
        <span className="text-meta text-ink-muted">{reasonOf(row, c.plugin_id)}</span>
      )}
    </li>
  );
}
