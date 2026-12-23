// The Knowledge base's pure logic (ADR 0017 §9; DESIGN.md, Knowledge base): the URL, and the words
// for kinds, links and counts (health.ts, decisions.ts and neighbourhood.ts hold the rest). Every count is the
// API's; nothing here computes a figure. It says "entry", "source" and "link", never node or edge.
import { ApiError } from "@/lib/api/client";
import { formatCount } from "@/lib/numbers";
import { Code, Layers, Table2, Ticket, type LucideIcon } from "@/ui/icons";
import type { NodeFilter } from "./api";
import {
  EDGE_KINDS,
  NODE_KINDS,
  type Direction,
  type EdgeKind,
  type KbNode,
  type KbResource,
  type KbSource,
  type NodeKind,
} from "./schemas";

export const TABS = [
  { id: "sources", label: "Sources" },
  { id: "browse", label: "Browse" },
  { id: "decisions", label: "Decisions" },
  { id: "contracts", label: "Contracts" },
] as const;
export type Tab = (typeof TABS)[number]["id"];

export type View =
  | { kind: "tab"; tab: Tab }
  | { kind: "entry"; id: number }
  | { kind: "decision"; id: string }
  | { kind: "contract"; cr: string; version: number }
  | { kind: "source"; id: string };

const positive = (value: string | null) => {
  const n = Number(value);
  return Number.isInteger(n) && n > 0 ? n : null;
};

/** `?node=13835`, `?decision=D-0142`, `?contract=CR-1042:2`, `?source=con_github`, else the tab. */
export function viewFrom(params: URLSearchParams): View {
  const node = positive(params.get("node"));
  if (node) return { kind: "entry", id: node };
  const decision = params.get("decision");
  if (decision) return { kind: "decision", id: decision };
  const [cr, version] = (params.get("contract") ?? "").split(":");
  const v = positive(version ?? null);
  if (cr && v) return { kind: "contract", cr, version: v };
  const source = params.get("source");
  if (source) return { kind: "source", id: source };
  const tab = TABS.find((t) => t.id === params.get("tab"))?.id ?? "sources";
  return { kind: "tab", tab };
}

/** `/knowledge/?tab=browse&kind=symbol`: empty values are left out. */
export function kbHref(params: Record<string, string | number | null | undefined> = {}): string {
  const search = new URLSearchParams();
  for (const [key, value] of Object.entries(params)) {
    if (value !== null && value !== undefined && value !== "") search.set(key, String(value));
  }
  const text = search.toString();
  return text ? `/knowledge/?${text}` : "/knowledge/";
}

export const entryHref = (id: number) => kbHref({ node: id });
export const decisionHref = (id: string) => kbHref({ decision: id });
export const contractVersionHref = (cr: string, version: number) =>
  kbHref({ contract: `${cr}:${String(version)}` });
export const sourceHref = (id: string) => kbHref({ source: id });
export const crHref = (cr: string) => `/requests/?cr=${encodeURIComponent(cr)}`;

const isNodeKind = (v: string | null): v is NodeKind => NODE_KINDS.some((k) => k === v);
const isEdgeKind = (v: string | null): v is EdgeKind => EDGE_KINDS.some((k) => k === v);

/** Browse's filters from the URL: `q`, `kind`, `src` (a connection), `linked`, `edge`, `dir`. */
export function browseFrom(params: URLSearchParams): NodeFilter {
  const kind = params.get("kind");
  const edge = params.get("edge");
  const linked = positive(params.get("linked"));
  const dir = params.get("dir") === "out" ? "out" : "in";
  return {
    q: params.get("q") ?? "",
    kind: isNodeKind(kind) ? kind : null,
    connectionId: params.get("src"),
    linked: linked && isEdgeKind(edge) ? { id: linked, edge, direction: dir } : null,
  };
}

/** Search waits for 2 characters (the API refuses fewer). */
export const searchable = (q: string | null | undefined) => (q ?? "").trim().length >= 2;

export const browseHref = (filter: NodeFilter) =>
  kbHref({
    tab: "browse",
    q: filter.q?.trim(),
    kind: filter.kind,
    src: filter.connectionId,
    linked: filter.linked?.id,
    edge: filter.linked?.edge,
    dir: filter.linked?.direction,
  });

type From = "Code" | "Planning" | "Tickets" | "Database";
const KINDS: Record<NodeKind, { plural: string; one: string; from: From }> = {
  file: { plural: "Files", one: "File", from: "Code" },
  symbol: { plural: "Functions and symbols", one: "Symbol", from: "Code" },
  model: { plural: "Planning models", one: "Planning model", from: "Planning" },
  module: { plural: "Modules", one: "Module", from: "Planning" },
  line_item: { plural: "Line items", one: "Line item", from: "Planning" },
  list: { plural: "Lists", one: "List", from: "Planning" },
  action: { plural: "Actions", one: "Action", from: "Planning" },
  issue: { plural: "Issues", one: "Issue", from: "Tickets" },
  component: { plural: "Components", one: "Component", from: "Tickets" },
  table: { plural: "Database tables", one: "Table", from: "Database" },
};

export const kindPlural = (kind: NodeKind) => KINDS[kind].plural;
/** "41 modules", "1 planning model": a count of one kind, lower case. */
export const kindCount = (kind: NodeKind, n: number) =>
  `${formatCount(n)} ${(n === 1 ? KINDS[kind].one : KINDS[kind].plural).toLowerCase()}`;
export const kindFrom = (kind: NodeKind) => KINDS[kind].from;
export const isCode = (kind: NodeKind) => KINDS[kind].from === "Code";
export const isNodeKindValue = isNodeKind;
/** "Kestrel Components' ", "Comp plan FY27's". */
export const possessive = (name: string) => (name.endsWith("s") ? `${name}'` : `${name}'s`);
export const capital = (s: string) => `${s.charAt(0).toUpperCase()}${s.slice(1)}`;

/** A row's kind in its meta: a symbol's own kind ("Method"), else the singular ("Line item"). */
export function kindOne(node: Pick<KbNode, "kind" | "symbol_kind">): string {
  if (node.kind === "symbol" && node.symbol_kind) return capital(node.symbol_kind);
  return KINDS[node.kind].one;
}

/** The icon for a resource's kind on a Sources row. */
export const resourceIcon = (kind: KbResource["kind"]): LucideIcon =>
  ({ repo: Code, model: Layers, tickets: Ticket, table: Table2 })[kind];

/** "L259–L291", "L3", or nothing. */
export function lines(start: number | null, end: number | null): string | null {
  if (start === null) return null;
  return end !== null && end !== start ? `L${String(start)}–L${String(end)}` : `L${String(start)}`;
}

const base = (path: string) => path.split("/").filter(Boolean).pop() ?? path;

/** Where an entry lives, short: "selling_controller.py L259", or its model. */
export function whereShort(node: KbNode): string {
  if (!node.path) return node.object;
  return [base(node.path), lines(node.start_line, null)].filter(Boolean).join(" ");
}

/** Browse's meta line: "Method · test file · erpnext/…/selling_controller.py L259–L291". */
export function rowMeta(node: KbNode): string {
  const where = node.path
    ? [node.path, lines(node.start_line, node.end_line)].filter(Boolean).join(" ")
    : node.object;
  return [kindOne(node), node.is_test ? "test file" : null, where].filter(Boolean).join(" · ");
}

const IN: Record<EdgeKind, string> = {
  calls: "Called by",
  contains: "Contained in",
  imports: "Imported by",
  implements: "Implemented by",
  reads: "Read by",
};
const OUT: Record<EdgeKind, string> = {
  calls: "Calls",
  contains: "Contains",
  imports: "Imports",
  implements: "Implements",
  reads: "Reads",
};
/** What a link in says, read from the neighbour: "calls", "contains". */
const VERB: Record<EdgeKind, string> = {
  calls: "calls",
  contains: "contains",
  imports: "imports",
  implements: "implements",
  reads: "reads",
};

const OUT_PASSIVE: Record<EdgeKind, string> = {
  calls: "called by",
  contains: "contained in",
  imports: "imported by",
  implements: "implemented by",
  reads: "read by",
};

/** A group's entries as a noun: its "callers", its "calls", what it "reads". */
const NOUN: Record<Direction, Record<EdgeKind, string>> = {
  in: {
    calls: "callers",
    contains: "containers",
    imports: "importers",
    implements: "implementers",
    reads: "readers",
  },
  out: {
    calls: "calls",
    contains: "contents",
    imports: "imports",
    implements: "implemented entries",
    reads: "references",
  },
};
export const linkNoun = (kind: EdgeKind, direction: Direction) => NOUN[direction][kind];

/** A group of links: "Called by", "Calls". */
export const linkLabel = (kind: EdgeKind, direction: Direction) =>
  (direction === "in" ? IN : OUT)[kind];

/** The sentence a neighbour's link says after its name. */
export function linkSentence(
  { kind, direction, heuristic }: { kind: EdgeKind; direction: Direction; heuristic: boolean },
  entry: string,
): string {
  const said = direction === "in" ? `${VERB[kind]} ${entry}` : `${OUT_PASSIVE[kind]} ${entry}`;
  return heuristic ? `${said}, matched by name only` : said;
}

const sum = (counts: Record<string, number>) => Object.values(counts).reduce((a, b) => a + b, 0);
export const entriesOf = (r: Pick<KbResource, "nodes">) => sum(r.nodes);
export const sourceEntries = (s: KbSource) => s.resources.reduce((a, r) => a + entriesOf(r), 0);
export const totalOf = sum;

/** "a3f9c21": a commit's first 7; a revision time or anything else as it is. */
export const shortVersion = (v: string) => (/^[0-9a-f]{40}$/.test(v) ? v.slice(0, 7) : v);
/** The short name a repo goes by in a line: "erpnext" for "kestrel-co/erpnext". */
export const shortRef = (ref: string) => ref.split("/").pop() ?? ref;
/** A planning revision is a time ("2026-11-14T09:39:00+0000"). */
export const isTime = (v: string) => /^\d{4}-\d{2}-\d{2}T/.test(v);

/** "Called by 4 · Calls 4": the links in one line, by kind. */
export function countsLine(counts: Record<string, number>, words: (k: string) => string): string {
  return Object.entries(counts)
    .filter(([, n]) => n > 0)
    .sort(([, a], [, b]) => b - a)
    .map(([k, n]) => `${formatCount(n)} ${words(k)}`)
    .join(" · ");
}

/** "All 4 of its calls were matched by name only", "3 of its 3,412 callers land in another
 * language": code-made, neutral. */
export function findingText(f: {
  kind: "name_only" | "cross_language";
  direction: Direction;
  count: number;
  of: number;
}): string {
  const many = f.direction === "in" ? "callers" : "calls";
  const one = f.direction === "in" ? "caller" : "call";
  let lead = `${formatCount(f.count)} of its ${formatCount(f.of)} ${many}`;
  if (f.of === 1) lead = `Its only ${one}`;
  else if (f.count === f.of) lead = `All ${formatCount(f.of)} of its ${many}`;
  const plural = f.count !== 1;
  if (f.kind === "name_only") return `${lead} ${plural ? "were" : "was"} matched by name only.`;
  return `${lead} ${plural ? "go" : "goes"} to another language.`;
}

/** A failed query's HTTP status is `status`. */
export const isStatus = (error: unknown, status: number) =>
  error instanceof ApiError && error.status === status;

/** Browse's polite status line: "214 matches for “commission” · showing 12", or "Searching…". */
export function browseStatus({
  filter,
  total,
  shown,
  searching,
}: {
  filter: NodeFilter;
  total: number;
  shown: number;
  searching: boolean;
}): string {
  if (searching) return "Searching…";
  const q = searchable(filter.q) ? filter.q?.trim() : null;
  const what = q
    ? `${formatCount(total)} ${total === 1 ? "match" : "matches"} for “${q}”`
    : `${formatCount(total)} ${total === 1 ? "entry" : "entries"}`;
  return total > shown ? `${what} · showing ${formatCount(shown)}` : what;
}

/** A system's role on a contract in words: "change_target" -> "Change target". */
export const roleWords = (role: string) => capital(role.replaceAll("_", " "));

/** "5 decisions", "1 scenario". */
export const plural = (n: number, one: string, many = `${one}s`) =>
  `${formatCount(n)} ${n === 1 ? one : many}`;

/** A paged list's own state: a next page that failed keeps the rows (its footer says it). */
export function listState(query: {
  isPending: boolean;
  isError: boolean;
  isFetchNextPageError: boolean;
}): "pending" | "error" | "success" {
  if (query.isPending) return "pending";
  return query.isError && !query.isFetchNextPageError ? "error" : "success";
}
