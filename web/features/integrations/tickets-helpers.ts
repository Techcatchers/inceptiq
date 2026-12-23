// Pure logic for a tickets connection (ADR 0011 §6):
// projects grouped by site, the intake filter's words, relative read times and the
// store tile's "Later". No React; tested on its own. helpers.ts is near its cap, so these live here.
import { ApiError } from "@/lib/api/client";
import { formatClock, formatDayMonth } from "@/lib/dates";
import { formatCount } from "@/lib/numbers";
import type { Capability } from "@/ui/store-tile";
import type { Person } from "@/features/profile/api";
import type { Connection, Intake, Resource, ResourceRead } from "./api";
import { CATALOG } from "./catalog";
import { listed, personName, type ModelGroup } from "./helpers";

/** A tickets plugin (Jira): its projects are grouped by site, and it can make CRs from issues. */
export const isTickets = (pluginId: string) =>
  CATALOG.find((e) => e.id === pluginId)?.category === "tickets";

/** "kestrel.atlassian.net", from "https://kestrel.atlassian.net/". */
export const host = (url: string) => url.replace(/^https?:\/\//, "").replace(/\/+$/, "");

/** The project's key, from its ref "<cloudid>/REQ". */
export const projectKey = (ref: string) => ref.slice(ref.lastIndexOf("/") + 1);

/** "REQ and DISP": the scope's project keys. */
export const scopeKeys = (c: Connection) => listed(c.scope.resources.map(projectKey));

const NB = " "; // number and unit never wrap apart

/** "20 s ago" under two minutes, then the clock time: Jira is read every 30 s. */
export function relativeRead(iso: string, now: Date = new Date()): string {
  const seconds = Math.max(0, Math.round((now.getTime() - new Date(iso).getTime()) / 1000));
  return seconds < 120 ? `${String(seconds)}${NB}s ago` : formatClock(iso);
}

/** Jira's projects by site, in the order the sign-in listed them. One site is still a group, so the
 * admin sees which site it is. None is recommended: a site named "sandbox" is no safer to read. */
export function siteGroups(resources: Resource[]): ModelGroup[] {
  const groups = new Map<string, Resource[]>();
  for (const r of resources) {
    const url = r.attrs.site_url;
    const site = typeof url === "string" ? host(url) : "Other projects";
    groups.set(site, [...(groups.get(site) ?? []), r]);
  }
  return [...groups].map(([workspace, models]) => ({ workspace, recommended: false, models }));
}

const plural = (n: number, one: string, many: string) =>
  `${formatCount(n)}${NB}${n === 1 ? one : many}`;

/** "142 issues · 3 components", from a read that loaded them; null before. */
export function ticketCounts(read: ResourceRead | null): string | null {
  if (read?.issues == null) return null;
  const issues = plural(read.issues, "issue", "issues");
  return read.components == null
    ? issues
    : `${issues} · ${plural(read.components, "component", "components")}`;
}

/** "Saved by Sofia Lindqvist on 15 Nov at 10:41", or null before the server says when. */
export function savedLine(rule: Intake, people: Person[]): string | null {
  if (!rule.since) return null;
  const by = rule.saved_by ? ` by ${personName(people, rule.saved_by)}` : "";
  return `Saved${by} on ${formatDayMonth(rule.since)} at ${formatClock(rule.since)}`;
}

/** "12 issues match today." */
export const matchLine = (n: number) =>
  `${formatCount(n)} ${n === 1 ? "issue matches" : "issues match"} today.`;

/** The vendor's own words when it refused the filter (a 422 `filter_refused` from the scope save,
 * dry run or not), as it sent them; null for any other failure. */
export function refusal(error: unknown): string | null {
  return error instanceof ApiError && error.type === "filter_refused" ? error.message : null;
}

/** A person's meta line in the picker: their login, and whether they already have an account on
 * this system (saving replaces it). */
export function personMeta(person: Person, pluginId: string): string {
  const parts = [person.login];
  if (person.identities[pluginId]) parts.push(`linked to another ${pluginLabel(pluginId)} account`);
  return parts.join(" · ");
}

const pluginLabel = (pluginId: string) => CATALOG.find((e) => e.id === pluginId)?.name ?? pluginId;

/** An installed plugin's capabilities with the catalog's words: the manifest says whether a slot is
 * there ("Yes"), the catalog what it is ("Issues"); a slot the catalog marks "Later" stays "Later". */
export function withCatalogCaps(
  manifest: Capability[],
  catalog: Capability[] | null,
): Capability[] {
  return manifest.map((cap) => {
    const word = catalog?.find((c) => c.name === cap.name)?.value ?? null;
    if (cap.value === null) return word === "Later" ? { ...cap, value: word } : cap;
    return cap.value === "Yes" && word && word !== "Later" ? { ...cap, value: word } : cap;
  });
}

/** A held issue just linked with "This is…": releasing until a check takes it off the held list
 * ("left": released when the API lists it in `released`, else just no longer waiting); still held
 * 60 s after the save, stuck. Kept until the page reloads. */
export interface Release {
  key: string;
  reporter: string;
  person: string;
  /** When the person was saved: ms, and ISO for the row. */
  savedAt: number;
  state: "releasing" | "left" | "stuck";
  at: string;
}

/** An issue the last check made a CR from (the API keeps it 10 min). */
export interface Released {
  key: string;
  cr_id?: string | null;
  at: string;
}

const RELEASE_WAIT_MS = 60_000;

/** A person just saved for this issue's reporter: releasing from `now`. */
export function releaseOf(
  issue: { key: string; reporter_name: string | null },
  { person, now }: { person: string; now: number },
): Release {
  return {
    key: issue.key,
    reporter: issue.reporter_name ?? "",
    person,
    savedAt: now,
    state: "releasing",
    at: new Date(now).toISOString(),
  };
}

/** The API's record that `key` became a CR, from any of the connection's projects; null if none. */
export function releasedEntry(c: Connection, key: string): Released | null {
  for (const read of Object.values(c.sync.resources)) {
    const found = read.released?.find((r) => r.key === key);
    if (found) return found;
  }
  return null;
}

/** What to announce when a releasing issue leaves the held list. */
function leftLine(r: Release, entry: Released | null): string {
  if (!entry) return `${r.key} is no longer waiting.`;
  const cr = entry.cr_id ? `${entry.cr_id}, ` : "";
  return `${r.key} released: it's now ${cr}${r.person}'s request.`;
}

/** The releases after a fresh read of the held list at `now`, and what to announce. */
export function advance(
  releases: Record<string, Release>,
  {
    held,
    now,
    released = () => null,
  }: { held: string[]; now: number; released?: (key: string) => Released | null },
): { releases: Record<string, Release>; said: string | null } {
  const next = { ...releases };
  let said: string | null = null;
  for (const r of Object.values(releases)) {
    if (r.state !== "releasing") continue;
    if (!held.includes(r.key)) {
      next[r.key] = { ...r, state: "left" };
      said = leftLine(r, released(r.key));
    } else if (now - r.savedAt >= RELEASE_WAIT_MS) {
      next[r.key] = { ...r, state: "stuck" };
    }
  }
  return { releases: next, said };
}

/** Releasing issues 60 s past their save are stuck, whether or not the list could be read. */
export function expire(releases: Record<string, Release>, now: number): Record<string, Release> {
  const next = { ...releases };
  for (const r of Object.values(releases)) {
    if (r.state === "releasing" && now - r.savedAt >= RELEASE_WAIT_MS) {
      next[r.key] = { ...r, state: "stuck" };
    }
  }
  return next;
}

/** When the next releasing issue expires (ms), or null when none is releasing. */
export function nextExpiry(releases: Record<string, Release>): number | null {
  const due = Object.values(releases)
    .filter((r) => r.state === "releasing")
    .map((r) => r.savedAt + RELEASE_WAIT_MS);
  return due.length > 0 ? Math.min(...due) : null;
}

/** The rows to show: the last ones in their places, minus any that left the list without being
 * released here, then any new ones. A released issue keeps its row. */
export function heldRows<T extends { key: string }>(
  shown: T[],
  { held, released }: { held: T[]; released: string[] },
): T[] {
  const kept = shown.flatMap((row) => {
    const fresh = held.find((h) => h.key === row.key);
    if (fresh) return [fresh];
    return released.includes(row.key) ? [row] : [];
  });
  return [...kept, ...held.filter((h) => !kept.some((k) => k.key === h.key))];
}
