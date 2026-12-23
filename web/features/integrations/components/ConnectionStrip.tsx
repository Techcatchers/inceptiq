// The connection's strip (approved OAuth delta, screen 4): health, access, last read and what the
// project uses, in one ledger row. Access says "Refreshes automatically" or "Ended": never a token time.
// A tickets connection's last read is relative, "20 s ago · checks every 30 s" (jira-intake delta).
import { formatClock, formatTime } from "@/lib/dates";
import { StatusLabel } from "@/ui/status-label";
import { StatusStrip } from "@/ui/status-strip";
import type { Connection } from "../api";
import { isCredentials } from "../database-helpers";
import { access, health, lastRead, needsReconnect, uses } from "../helpers";
import { isTickets, relativeRead } from "../tickets-helpers";
import { isTokenRow, tokenCopy } from "../token-helpers";

/** A server is read by a read-only user; an uploaded file, as a copy. Non-admins aren't sent the
 * file: the plugin's tenant says it's one. */
const databaseAccess = (c: Connection) =>
  c.credentials?.file || c.tenant === "an uploaded file"
    ? { label: "Access", value: "Read-only copy", sub: "your file isn't changed" }
    : { label: "Access", value: "Read-only user", sub: "checked at every health check" };

/** A pasted token (ADR 0019 §1) never refreshes: an admin pastes a new one. */
const accessOf = (c: Connection) => {
  if (isCredentials(c.plugin_id)) return databaseAccess(c);
  if (isTokenRow(c)) {
    return { label: "Access", value: tokenCopy(c.plugin_id)?.secret.label, sub: "renewed by hand" };
  }
  const line = access(c);
  return { label: "Access", value: line.value, sub: line.sub };
};

const at = (iso: string) => <time dateTime={iso}>{formatClock(iso)}</time>;

export function ConnectionStrip({ connection: c }: { connection: Connection }) {
  const state = health(c);
  const read = lastRead(c);
  const failing = needsReconnect(c) || c.health === "failed";
  const tickets = isTickets(c.plugin_id);
  // A database is read when its tables are saved or read again, never on a timer (ADR 0013 §6).
  const database = isCredentials(c.plugin_id);
  const readSub = failing
    ? "out of date"
    : tickets
      ? "checks every 30 s"
      : database
        ? "when tables are saved"
        : undefined;
  return (
    <StatusStrip
      items={[
        {
          label: "Health",
          value: <StatusLabel tone={state.tone}>{state.label}</StatusLabel>,
          sub: c.checked_at && (
            <>
              {failing ? "since" : "checked"} {at(c.checked_at)}
            </>
          ),
        },
        accessOf(c),
        {
          label: "Last read",
          value: !read ? (
            "Not yet"
          ) : tickets ? (
            <time dateTime={read} title={formatTime(read)}>
              {relativeRead(read)}
            </time>
          ) : (
            at(read)
          ),
          sub: read ? readSub : undefined,
        },
        { label: "Uses", value: uses(c) },
      ]}
    />
  );
}
