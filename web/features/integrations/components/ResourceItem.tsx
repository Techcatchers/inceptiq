// One repo or model the project uses (approved OAuth delta, screen 4): its name, where it lives (the
// branch, or the workspace), when it was last read, and whether that's up to date; a failed read says why.
// A Jira project adds its key and counts, reads as "20 s ago" (it's read every 30 s), and lists what
// changed there but wasn't re-read.
import { formatClock, formatTime } from "@/lib/dates";
import { Plug } from "@/ui/icons";
import { StatusLabel } from "@/ui/status-label";
import type { Connection } from "../api";
import { isCredentials, readCounts, schemaOf, tableName } from "../database-helpers";
import { pluginName, readStatus, readsOf, resourceLabel, type ResourceRow } from "../helpers";
import { reasonOf } from "../reads";
import { host, isTickets, projectKey, relativeRead, ticketCounts } from "../tickets-helpers";
import { ProjectKey } from "./ProjectKey";
import { StoredNotRead } from "./StoredNotRead";

/** The name: a repo's ref in code, a model's or project's name. Non-admins aren't sent the grant, so
 * a project is then its key alone, never its cloud ID. */
function nameOf(row: ResourceRow, { c, tickets }: { c: Connection; tickets: boolean }) {
  if (isCredentials(c.plugin_id)) {
    return (
      <code translate="no" className="[overflow-wrap:anywhere]">
        {tableName(row.ref)}
      </code>
    );
  }
  const { name } = resourceLabel(row, c.plugin_id);
  return (
    <span className="flex flex-wrap items-center gap-x-2">
      {!(tickets && !row.resource) &&
        (name ?? (
          <code translate="no" className="[overflow-wrap:anywhere]">
            {row.ref}
          </code>
        ))}
      {tickets && <ProjectKey>{projectKey(row.ref)}</ProjectKey>}
    </span>
  );
}

/** Where it lives and its counts: a branch or workspace; a Jira site with its issues; a table's
 * schema with its columns and rows (non-admins aren't sent the resource: the schema is the ref's). */
function partsOf(row: ResourceRow, { c, tickets }: { c: Connection; tickets: boolean }) {
  if (isCredentials(c.plugin_id)) {
    return [schemaOf(row.ref), readCounts(row.read, c.credentials?.config.engine === "sqlite")];
  }
  const { where } = resourceLabel(row, c.plugin_id);
  if (tickets) return [where && host(where), ticketCounts(row.read)];
  return [where];
}

/** "develop · read 10:52", "kestrel.atlassian.net · 142 issues · 3 components · read 20 s ago", or
 * "erp_demo · 14 columns · about 3,240 rows · read 10:41". */
function metaOf(row: ResourceRow, { c, tickets }: { c: Connection; tickets: boolean }) {
  const finished = row.read?.finished_at;
  const parts = partsOf(row, { c, tickets }).filter(Boolean);
  if (!finished) return [...parts, "not read yet"].join(" · ");
  return (
    <>
      {parts.map((part) => `${String(part)} · `)}
      {row.read?.status === "failed" ? "tried" : "read"}{" "}
      <time dateTime={finished} title={tickets ? formatTime(finished) : undefined}>
        {tickets ? relativeRead(finished) : formatClock(finished)}
      </time>
    </>
  );
}

export function ResourceItem({ row, connection: c }: { row: ResourceRow; connection: Connection }) {
  const status = readStatus(row, c);
  const Icon = readsOf(c.plugin_id)?.item.icon ?? Plug;
  const tickets = isTickets(c.plugin_id);
  const stored = tickets ? (row.read?.stored ?? []) : [];
  return (
    <li className="border-hairline grid grid-cols-[auto_minmax(0,1fr)_auto] items-start gap-3 py-3 not-first:border-t">
      <Icon aria-hidden="true" className="text-ink-muted mt-0.5 size-4" />
      <span className="grid min-w-0 gap-0.5">
        {nameOf(row, { c, tickets })}
        <span className="text-meta text-ink-muted tabular-nums">{metaOf(row, { c, tickets })}</span>
        {reasonOf(row, c.plugin_id) && <span>{reasonOf(row, c.plugin_id)}</span>}
      </span>
      <StatusLabel tone={status.tone}>{status.label}</StatusLabel>
      {stored.length > 0 && (
        <StoredNotRead
          id={row.ref}
          stored={stored}
          site={resourceLabel(row, c.plugin_id).where}
          system={pluginName(c.plugin_id)}
        />
      )}
    </li>
  );
}
