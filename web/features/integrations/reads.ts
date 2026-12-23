// The background reads of a connection's repos or models (ADR 0002 §7), as the pages say them: still
// reading, what failed and why, and the API's word that a read was queued again. Pure; tested alone.
import type { Connection, ResourceRead } from "./api";
import { isCredentials, readReason, tableName } from "./database-helpers";
import {
  capitalised,
  needsReconnect,
  nounsOf,
  resourceLabel,
  resourceRows,
  type ResourceRow,
  scopedReads,
} from "./helpers";
import type { Connections } from "./hooks";

const isReading = (read: ResourceRead | null | undefined) =>
  read?.status === "queued" || read?.status === "running";

/** Anything in these connections still being read: the pages re-read them until nothing is. */
export const reading = (rows: Connection[] | undefined) =>
  rows?.some((c) => scopedReads(c).some(isReading)) ?? false;

/** Whether reading again can work: the connection is on and its sign-in still reads (the API answers
 * 409 otherwise, and the reconnect banner says what to do). */
export const canRead = (c: Connection) => c.enabled && !needsReconnect(c) && c.health !== "failed";

/** A failed read's text as a sentence: "Timed out." The texts are the API's fixed ones. */
export function sentence(text: string): string {
  const s = capitalised(text.trim());
  return /[.!?]$/.test(s) ? s : `${s}.`;
}

export interface Failures {
  /** "2 of 2 models couldn't be read". */
  title: string;
  /** The failed rows, in the project's order. */
  rows: ResourceRow[];
  /** Each distinct reason, with the names it applies to. */
  reasons: { text: string; names: string[] }[];
  /** When the last of them was tried. */
  at: string | null;
}

/** Why a read needs attention, as a sentence, or null when it doesn't: a failure (the API's fixed
 * text, or for a database table our words for its code), or a table a simulation found changed. */
export function reasonOf(row: ResourceRow, pluginId: string): string | null {
  const read = row.read;
  if (!isCredentials(pluginId)) {
    return read?.status === "failed" ? sentence(read.error ?? "The read failed.") : null;
  }
  if (read?.status === "failed") return readReason(read.error_code ?? "failed");
  return read?.error_code === "schema_changed" &&
    read.status !== "queued" &&
    read.status !== "running"
    ? readReason("schema_changed")
    : null;
}

/** The banner's retry: a database's tables are "read again", on demand (ADR 0013 §6). */
export const retryLabel = (pluginId: string) =>
  isCredentials(pluginId) ? "Read them again" : "Try again";

/** What the last reads couldn't do, or null when none failed. */
export function failures(c: Connection): Failures | null {
  const all = resourceRows(c).filter((r) => !r.missing);
  const rows = all.filter((r) => reasonOf(r, c.plugin_id));
  if (rows.length === 0) return null;
  const reads = nounsOf(c.plugin_id);
  const reasons = new Map<string, string[]>();
  for (const row of rows) {
    const text = reasonOf(row, c.plugin_id) ?? "The read failed.";
    const name =
      resourceLabel(row, c.plugin_id).name ??
      (isCredentials(c.plugin_id) ? tableName(row.ref) : row.ref);
    reasons.set(text, [...(reasons.get(text) ?? []), name]);
  }
  const at = rows
    .map((r) => r.read?.finished_at)
    .filter((t): t is string => Boolean(t))
    .sort()
    .at(-1);
  const noun = all.length === 1 ? reads.one : reads.many;
  const of = `${String(rows.length)} of ${String(all.length)} ${noun}`;
  return {
    // A database's list also holds tables a simulation found changed: they were read, and need it again.
    title: isCredentials(c.plugin_id) ? `${of} need reading again` : `${of} couldn't be read`,
    rows,
    reasons: [...reasons].map(([text, names]) => ({ text, names })),
    at: at ?? null,
  };
}

/** The API queued these refs again: show them as reading now; the poll reads what happens next. */
export function markQueued(data: Connections, connectionId: string, refs: string[]): Connections {
  return {
    ...data,
    rows: data.rows.map((c) => {
      if (c.id !== connectionId) return c;
      const resources = { ...c.sync.resources };
      for (const ref of refs) {
        resources[ref] = { ...resources[ref], status: "queued", error: null, error_code: null };
      }
      return { ...c, sync: { ...c.sync, resources } };
    }),
  };
}
