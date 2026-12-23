// Requests' list state, all of it in the URL:
// `?list=&q=&needs_you=1&waiting=&by=&sort=`, defaults left out, an unknown value read as the default.
// Search and sort carry across tabs; the toggle and the filters belong to their tab. Pure.

export type List = "mine" | "involved" | "completed" | "archived";
export type Sort = "updated" | "updated_asc" | "created" | "risk";

export const LISTS: { id: List; label: string }[] = [
  { id: "mine", label: "My requests" },
  { id: "involved", label: "Involved" },
  { id: "completed", label: "Completed" },
  { id: "archived", label: "Archived" },
];

export const SORTS: { id: Sort; label: string }[] = [
  { id: "updated", label: "Last update" },
  { id: "updated_asc", label: "Oldest update" },
  { id: "created", label: "Newest" },
  { id: "risk", label: "Highest risk" },
];

export interface ListState {
  list: List;
  q: string;
  needsYou: boolean;
  /** A waiting facet's id: `agent`, `department:<id>` or `person:<id>`. */
  waiting: string | null;
  /** Who raised it: a person's id. */
  by: string | null;
  sort: Sort;
}

/** The API's cap on `q`. */
const Q_MAX = 200;
const UUID = "[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}";
const WAITING = new RegExp(`^(agent|(department|person):${UUID})$`, "i");
const PERSON = new RegExp(`^${UUID}$`, "i");

/** The toggle and Waiting on: the open lists. */
export const isOpen = (list: List) => list === "mine" || list === "involved";
/** Raised by: never My requests, which is always you. */
const hasRaisedBy = (list: List) => list !== "mine";

/** The param when it's allowed here and well formed, else null. */
const valid = (value: string | null, allowed: boolean, shape: RegExp) =>
  allowed && value !== null && shape.test(value) ? value : null;

export function listStateFrom(params: URLSearchParams): ListState {
  const list = LISTS.find((l) => l.id === params.get("list"))?.id ?? "mine";
  return {
    list,
    // A NUL is the API's 422 (its no-NUL pattern): a pasted one is dropped here.
    q: (params.get("q") ?? "").replaceAll("\0", "").slice(0, Q_MAX),
    needsYou: isOpen(list) && params.get("needs_you") === "1",
    waiting: valid(params.get("waiting"), isOpen(list), WAITING),
    by: valid(params.get("by"), hasRaisedBy(list), PERSON),
    sort: SORTS.find((s) => s.id === params.get("sort"))?.id ?? "updated",
  };
}

export function listHref(s: ListState): string {
  const p = new URLSearchParams();
  if (s.list !== "mine") p.set("list", s.list);
  if (s.q.trim()) p.set("q", s.q.trim());
  if (s.needsYou) p.set("needs_you", "1");
  if (s.waiting) p.set("waiting", s.waiting);
  if (s.by) p.set("by", s.by);
  if (s.sort !== "updated") p.set("sort", s.sort);
  // The ids' colons read better as they are; URLSearchParams escapes them.
  const query = p.toString().replaceAll("%3A", ":");
  return query ? `/requests/?${query}` : "/requests/";
}

/** Another tab: the search and the sort carry; the toggle and the filters clear. */
export const onTab = (list: List): Partial<ListState> => ({
  list,
  needsYou: false,
  waiting: null,
  by: null,
});

/** Change the URL's state by `patch`, over the latest state asked for (RequestsIndex); a tab is a
 * push, the rest a replace. */
export type Go = (patch: Partial<ListState>, how?: "push") => void;

/** The API's query for a state. */
export function listQuery(s: ListState): Record<string, string> {
  const q: Record<string, string> = { scope: s.list, sort: s.sort };
  if (s.q.trim()) q.q = s.q.trim();
  if (s.needsYou) q.needs_you = "true";
  if (s.waiting) q.waiting = s.waiting;
  if (s.by) q.raised_by = s.by;
  return q;
}
