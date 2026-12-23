// Pure logic for Integrations: which view the URL asks for, what each connect error means, and how a
// project's connection turns into statuses, rows and words. No React; tested on its own.
import { ApiError } from "@/lib/api/client";
import { formatClock, formatDay } from "@/lib/dates";
import type { StatusTone } from "@/ui/status-label";
import type { Capability } from "@/ui/store-tile";
import type { Step } from "@/ui/vertical-stepper";
import type { Person } from "@/features/profile/api";
import { adminNames } from "@/features/profile/helpers";
import type { Connection, Resource, ResourceRead } from "./api";
import { CATALOG, CATEGORIES, type Category, type Nouns, type Reads } from "./catalog";

/** The plugins that connect today: every catalog entry with a connect descriptor. */
const CONNECTABLE = CATALOG.filter((e) => e.reads).map((e) => e.id);
export type PluginId = string;

/** "GitHub", "GitHub and Anaplan", "A, B or C". */
export const listed = (items: string[], word = "and") =>
  items.length > 1
    ? `${items.slice(0, -1).join(", ")} ${word} ${items.at(-1) ?? ""}`
    : items.join("");

/** "GitHub or Anaplan": the names of what connects today, from the catalog. */
export const connectableNames = (word = "and") =>
  listed(
    CATALOG.filter((e) => e.reads).map((e) => e.name),
    word,
  );

/** Sign in on the vendor, pick what the project uses, connected: the same three for every plugin. */
export type ConnectStep = "signin" | "scope" | "done";
const STEPS: ConnectStep[] = ["signin", "scope", "done"];

export type View =
  | { kind: "overview"; filter: Category | "all" }
  | {
      kind: "connect";
      plugin: PluginId;
      step: ConnectStep;
      error: string | null;
      projectId: string | null;
      /** The sign-in step shows the token form (`&with=token`; ADR 0019 §11). */
      token: boolean;
    }
  | { kind: "connection"; id: string; updated: boolean }
  /** Back from changing repo access on GitHub (the callback's ?connect=github&updated=1). */
  | { kind: "updated" };

/** The URL holds the view: ?connect=<plugin>[&step=…], the callback's return (?connect=…&project=<id>,
 * plus &error=… when it failed), ?connection=<id>, ?filter=…. */
export function viewFrom(params: URLSearchParams): View {
  const plugin = CONNECTABLE.find((p) => p === params.get("connect"));
  const connection = params.get("connection");
  if (plugin && params.get("updated") === "1") return { kind: "updated" };
  if (plugin) {
    const error = params.get("error");
    const projectId = params.get("project");
    const asked = STEPS.find((s) => s === params.get("step"));
    // A return without an error picks the scope; anything else starts at the sign-in.
    const step = error ? "signin" : (asked ?? (projectId ? "scope" : "signin"));
    const token = params.get("with") === "token";
    return { kind: "connect", plugin, step, error, projectId, token };
  }
  if (connection)
    return { kind: "connection", id: connection, updated: params.get("updated") === "1" };
  const filter = CATEGORIES.find((c) => c.id === params.get("filter"))?.id ?? "all";
  return { kind: "overview", filter };
}

export const connectHref = (plugin: string, step?: ConnectStep) =>
  `/integrations/?connect=${encodeURIComponent(plugin)}${step ? `&step=${step}` : ""}`;

/** A connection's page; `updated` after a change of access on GitHub. */
export const connectionHref = (id: string, updated = false) =>
  `/integrations/?connection=${encodeURIComponent(id)}${updated ? "&updated=1" : ""}`;

function catalogEntry(pluginId: string) {
  return CATALOG.find((e) => e.id === pluginId);
}

export const pluginName = (pluginId: string) => catalogEntry(pluginId)?.name ?? pluginId;

/** Who "Sign in with …" names: the catalog's `signInWith` (an identity provider), else the plugin. */
export const signInName = (pluginId: string) =>
  catalogEntry(pluginId)?.signInWith ?? pluginName(pluginId);

const FALLBACK_NOUNS: Nouns = { one: "item", many: "items", what: "data" };

/** The words any connection is spoken of in; "items" for a plugin the catalog doesn't describe. */
export const nounsOf = (pluginId: string): Nouns => catalogEntry(pluginId)?.reads ?? FALLBACK_NOUNS;

/** A plugin's connect descriptor, if the catalog connects it. */
export const readsOf = (pluginId: string): Reads | undefined => catalogEntry(pluginId)?.reads;

/** The connect flow's descriptor. The flow opens only for a plugin that has one (`viewFrom`), so a
 * miss is a bug, not a state to show. */
export function connectReads(pluginId: string): Reads {
  const reads = readsOf(pluginId);
  if (!reads) throw new Error(`No connect descriptor for plugin ${pluginId}`);
  return reads;
}

/** "1 repo", "2 models". */
export function count(n: number, reads: Nouns): string {
  return `${String(n)} ${n === 1 ? reads.one : reads.many}`;
}

/** "Repos", "Models". */
export const capitalised = (s: string) => `${s.charAt(0).toUpperCase()}${s.slice(1)}`;

/** The flow's stepper (approved screen 3), the same three steps for every plugin. */
export function flowSteps(
  plugin: PluginId,
  { step, failed, projectName }: { step: ConnectStep; failed: boolean; projectName: string },
): Step[] {
  // A database connects by a form saving tests (the database-connect design), not a sign-in.
  const form = catalogEntry(plugin)?.connect === "credentials";
  const copy = [
    form
      ? { title: "Connection details", hint: "Saving tests it" }
      : { title: `Sign in with ${signInName(plugin)}`, hint: "In this tab" },
    {
      title: `${capitalised(nounsOf(plugin).many)} for ${projectName}`,
      hint: form ? "Check the server first" : "Check the account first",
    },
    { title: "Connected", hint: `For everyone in ${projectName}` },
  ];
  const at = STEPS.indexOf(step);
  return copy.map((c, i) => {
    if (i < at) return { ...c, state: "done" };
    if (i === at) return { ...c, state: failed ? "error" : "current" };
    return { ...c, state: "todo" };
  });
}

export interface ConnectErrorCopy {
  title: string;
  body: string;
  /** The way forward: start the sign-in again, or (null) copy a note for an owner. */
  retry: string | null;
}

/** Every `error=` the callback sends (ADR 0003 §2), in the approved mock's words. */
export function connectError(plugin: string, code: string): ConnectErrorCopy {
  const name = signInName(plugin);
  switch (code) {
    case "denied":
      return {
        title: `You declined on ${name}`,
        body: "Nothing was connected and nothing was read. Try again whenever you're ready.",
        retry: `Try again on ${name}`,
      };
    case "pending":
      return {
        title: `Waiting for an owner on ${name}`,
        body: `The account asks an owner to approve new apps, so ${name} sent them your request. Nothing is connected yet and nothing was read. Once they approve it, connect again here to pick the ${nounsOf(plugin).many}.`,
        retry: null,
      };
    case "state":
    case "unverified":
      return {
        title: "The sign-in couldn't finish",
        body: `The link expired, came back to a different browser, or ${name} didn't confirm it. Nothing was stored. Start again in this browser.`,
        retry: "Start again",
      };
    case "not_installed":
      return {
        title: `INCEPTIQ isn't installed where you can reach it`,
        body: `${name} signed you in, but none of the accounts you can reach has INCEPTIQ installed. Nothing was stored. Start again, and install it when ${name} asks.`,
        retry: "Start again",
      };
    default:
      // An unknown code isn't echoed: it's text from the URL, and naming it helps nobody here.
      return {
        title: `Connecting ${name} failed`,
        body: `${name} returned an error INCEPTIQ doesn't recognise. Nothing was stored; try again.`,
        retry: `Try again on ${name}`,
      };
  }
}

/** A manifest's capabilities as the store's five slots (ADR 0001 §3's names). */
export function capsFromManifest(capabilities: string[]): Capability[] {
  const has = (verb: string) => (capabilities.includes(verb) ? "Yes" : null);
  const writeback = capabilities
    .filter((c) => c.startsWith("writeback."))
    .map((c) => c.slice("writeback.".length).replace(/_/g, " "));
  return [
    { name: "Config", value: has("export_config") },
    { name: "Transactions", value: has("export_transactions") },
    { name: "Probe", value: has("probe") },
    { name: "Webhooks", value: has("webhooks") },
    { name: "Writeback", value: writeback.length > 0 ? writeback.join(", ") : null },
  ];
}

export const needsReconnect = (c: Connection) => c.health === "needs_reconnect";

/** A 409 `reconnect_needed`: the sign-in couldn't refresh (ADR 0003 §3). */
export const isReconnectNeeded = (error: unknown) =>
  error instanceof ApiError && error.type === "reconnect_needed";

/** The connection's health, as the list, the tile and the strip say it. */
export function health(c: Connection): { tone: StatusTone; label: string } {
  if (needsReconnect(c)) return { tone: "warn", label: "Needs reconnecting" };
  if (c.health === "failed") return { tone: "bad", label: "Can't read" };
  if (c.missing.length > 0) return { tone: "warn", label: "Needs attention" };
  if (!c.enabled) return { tone: "idle", label: "Not enabled" };
  if (c.health === "ok") return { tone: "ok", label: "Healthy" };
  return { tone: "idle", label: "Not checked yet" };
}

/** "read-only" unless a scope that names an access level writes. Identity scopes (Anaplan's
 * `openid profile email offline_access`) name none, and grant no data; Atlassian's put the level
 * first (`read:jira-work`). */
export function accessKind(scopes: string[]): string {
  const writes = (s: string) => s.includes(":") && !s.endsWith(":read") && !s.startsWith("read:");
  return scopes.some(writes) ? "can write" : "read-only";
}

/** The strip's Access cell: never a token time (approved delta). */
export function access(c: Connection): { value: string; sub: string } {
  if (needsReconnect(c)) return { value: "Ended", sub: "couldn't refresh" };
  return { value: "Refreshes automatically", sub: accessKind(c.scopes) };
}

/** Where the sign-in reads, in the plugin's word: "on kestrel-co, kestrel-labs" (the accounts
 * GitHub's app is installed on), "tenant Kestrel Components". The API's `tenant` is the only source,
 * sent to admins only; null until the vendor says. */
export function placeOf(c: Connection): string | null {
  if (!c.tenant) return null;
  const prefix = readsOf(c.plugin_id)?.account.where.prefix;
  return prefix ? `${prefix} ${c.tenant}` : c.tenant;
}

/** The row label for where the sign-in reads: "Installed on", "Site", or "Sites" when the tenant
 * lists several ("kestrel.atlassian.net, kestrel-sandbox.atlassian.net"). */
export function placeLabel(c: Connection): string {
  const where = readsOf(c.plugin_id)?.account.where;
  if (!where) return "Where";
  return c.tenant?.includes(", ") && where.plural ? where.plural : where.label;
}

/** Who the connection reads as: "sofia-kestrel · on kestrel-co". Null for non-admins, who aren't
 * sent the account. */
export function readsAs(c: Connection): string | null {
  if (!c.account) return null;
  const place = placeOf(c);
  return place ? `${c.account} · ${place}` : c.account;
}

/** What the project uses: "2 repos", or "All granted repos" when the scope follows the grant. */
export function uses(c: Connection): string {
  const reads = nounsOf(c.plugin_id);
  if (c.scope.all) {
    return c.resources ? count(c.resources.length, reads) : `All granted ${reads.many}`;
  }
  return c.scope.resources.length > 0 ? count(c.scope.resources.length, reads) : "None yet";
}

export interface ResourceRow {
  ref: string;
  resource: Resource | null;
  /** In the scope, but the sign-in can no longer read it. */
  missing: boolean;
  read: ResourceRead | null;
}

/** What the project uses. Admins see the grant, so "all" expands; others see the scope's refs. */
export function resourceRows(c: Connection): ResourceRow[] {
  const granted = c.resources ?? [];
  const refs = c.scope.all ? granted.map((r) => r.ref) : c.scope.resources;
  return [...new Set([...refs, ...c.missing])].map((ref) => ({
    ref,
    resource: granted.find((r) => r.ref === ref) ?? null,
    missing: c.missing.includes(ref),
    read: c.sync.resources[ref] ?? null,
  }));
}

/** A resource as listed, by the catalog's `item`: by its ref (name null) or a named attribute,
 * under where it lives (the branch, the workspace). Unknown plugins: by the resource's name. */
export function resourceLabel(
  row: ResourceRow,
  pluginId: string,
): { name: string | null; where: string | null } {
  const attrs = row.resource?.attrs ?? {};
  const text = (key: string) => {
    const value = attrs[key];
    return typeof value === "string" ? value : null;
  };
  const item = readsOf(pluginId)?.item;
  const where = item ? text(item.where) : null;
  if (item?.name === null) return { name: null, where };
  const named = item?.name ? text(item.name) : null;
  return { name: named ?? row.resource?.name ?? row.ref, where };
}

/** One resource's last read, in words. Out of date while the connection can't read. */
export function readStatus(row: ResourceRow, c: Connection): { tone: StatusTone; label: string } {
  if (row.missing) return { tone: "blocked", label: "Not granted" };
  switch (row.read?.status) {
    case undefined:
      return { tone: "idle", label: "Not read yet" };
    case "queued":
    case "running":
      return { tone: "running", label: "Reading…" };
    case "failed":
      return { tone: "bad", label: "Failed" };
    default:
      if (needsReconnect(c) || c.health === "failed") return { tone: "warn", label: "Out of date" };
      // A database table a simulation found changed (ADR 0013 §8): its read is still the last one.
      if (row.read?.error_code === "schema_changed")
        return { tone: "warn", label: "Schema changed" };
      return { tone: "ok", label: "Up to date" };
  }
}

/** The reads of what's in the scope now. A status can outlive its resource's place in the scope,
 * so never count `sync.resources` itself. */
export const scopedReads = (c: Connection): ResourceRead[] =>
  resourceRows(c).flatMap((r) => (r.read ? [r.read] : []));

/** When anything in the scope was last read, or null. A failed read was tried, not read. */
export function lastRead(c: Connection): string | null {
  const times = scopedReads(c)
    .filter((r) => r.status === "ok" || r.status === "unchanged")
    .map((r) => r.finished_at)
    .filter((t): t is string => Boolean(t))
    .sort();
  return times.at(-1) ?? null;
}

/** "Sofia Lindqvist" for a login; the login itself when the person isn't listed. */
export function personName(people: Person[], login: string): string {
  return people.find((p) => p.login === login)?.display_name ?? login;
}

/** "08:20" today, "12 Nov, 08:20" before. */
function when(iso: string): string {
  const day = formatDay(iso);
  return day === "Today" ? formatClock(iso) : `${day}, ${formatClock(iso)}`;
}

/** The reconnect request, in words, only from what the API recorded. Admins read who asked; the
 * person who asked reads "You asked …"; everyone else reads who did. Null when nobody has. */
export function requestLine(
  c: Connection,
  { people, me, isAdmin }: { people: Person[]; me: string | null; isAdmin: boolean },
): string | null {
  const request = c.reconnect_request;
  if (!request) return null;
  const at = when(request.at);
  if (isAdmin) return `${personName(people, request.by)} asked for a reconnect at ${at}.`;
  if (request.by === me) return `You asked ${adminNames(people) ?? "an admin"} at ${at}.`;
  return `${personName(people, request.by)} asked at ${at}.`;
}

export interface ModelGroup {
  workspace: string;
  /** The sandbox: preselected and labelled "recommended" (approved screen 3). */
  recommended: boolean;
  models: Resource[];
}

/** Resources grouped by an attribute (a code host's repos by project), in the order listed. */
export function groupsBy(resources: Resource[], key: string, other: string): ModelGroup[] {
  const groups = new Map<string, Resource[]>();
  for (const r of resources) {
    const name = r.attrs[key];
    const workspace = typeof name === "string" ? name : other;
    groups.set(workspace, [...(groups.get(workspace) ?? []), r]);
  }
  return [...groups].map(([workspace, models]) => ({ workspace, recommended: false, models }));
}

/** Anaplan's models by workspace, the sandbox first. Note: "sandbox" in the workspace's name
 * marks it; a tenant flag replaces this if Anaplan's API ever exposes one. */
export const modelGroups = (resources: Resource[]): ModelGroup[] =>
  groupsBy(resources, "workspace_name", "Other models")
    .map((g) => ({ ...g, recommended: /sandbox/i.test(g.workspace) }))
    .sort((a, b) => Number(b.recommended) - Number(a.recommended));

/** The first pick when a project has none: the one resource, or the sandbox's models. */
export function defaultPick(plugin: string, resources: Resource[]): string[] {
  if (readsOf(plugin)?.checklist === "grouped") {
    return modelGroups(resources)
      .filter((g) => g.recommended)
      .flatMap((g) => g.models.map((m) => m.ref));
  }
  return resources.length === 1 && resources[0] ? [resources[0].ref] : [];
}

/** Back from changing repo access on GitHub: the project's GitHub page, which shows the new grant. */
export function updatedTarget(connections: Connection[]): string {
  const github = connections.find((c) => c.plugin_id === "github");
  return github ? connectionHref(github.id, true) : "/integrations/";
}
