// Requests' words: the status line over the list ("9 of
// 18 need you", with Clear filters), and why a list is empty, with its one way out. Counts are the
// API's; nothing here counts rows. Pure.
import { LISTS, type List, type ListState } from "./list-state";

/** A run of the status line: plain, or in ink at 500 (what's hidden). */
export type Part = string | { strong: string };

export interface Names {
  /** The Waiting on option's label, and the Raised by person's name. */
  waiting: string | null;
  by: string | null;
}

const label = (list: List) => LISTS.find((l) => l.id === list)?.label ?? "";

/** "a", "a and b", "a, b and c", over runs. */
function and(items: Part[][]): Part[] {
  return items.flatMap((item, i) => [
    ...(i === 0 ? [] : [i === items.length - 1 ? " and " : ", "]),
    ...item,
  ]);
}

/** "an agent", or the department's or person's name. */
const waitingPhrase = (id: string, name: string | null) =>
  id === "agent" ? "an agent" : (name ?? (id.startsWith("person:") ? "a person" : "a department"));

/** What the toggle and filters keep, for the status line. */
function hidden(s: ListState, names: Names): Part[][] {
  const out: Part[][] = [];
  if (s.q.trim()) out.push(["match ", { strong: `“${s.q.trim()}”` }]);
  if (s.needsYou) out.push([{ strong: "need you" }]);
  if (s.waiting) out.push(["waiting on ", { strong: waitingPhrase(s.waiting, names.waiting) }]);
  if (s.by) out.push(["raised by ", { strong: names.by ?? "one person" }]);
  return out;
}

const filters = (s: ListState) =>
  Number(s.needsYou) + Number(Boolean(s.waiting)) + Number(Boolean(s.by));

/** The Clear button's words, or none when nothing is hidden. */
export function clearLabel(s: ListState): string | null {
  const q = Boolean(s.q.trim());
  const f = filters(s) > 0;
  if (q && f) return "Clear all";
  if (q) return "Clear search";
  return f ? "Clear filters" : null;
}

/** "18 requests"; filtered, "9 of 18 need you". `total` is the list's rows; `all` the tab's before
 * the search, while it's unknown "9 match “safety”". */
export function statusOf(
  s: ListState,
  { total, all, names }: { total: number; all: number | null; names: Names },
): Part[] {
  const what = hidden(s, names);
  if (what.length === 0) return [`${String(total)} ${total === 1 ? "request" : "requests"}`];
  return [all === null ? `${String(total)} ` : `${String(total)} of ${String(all)} `, ...and(what)];
}

/** Why the list is empty, and its one way out. */
export type EmptyAction =
  | { kind: "home" }
  | { kind: "tab"; list: List; label: string }
  | { kind: "clear_q" }
  | { kind: "needs_off" }
  | { kind: "remove"; filter: "waiting" | "by" };

export interface Empty {
  title: string;
  body: string;
  actions: EmptyAction[];
}

const TAB_EMPTY: Record<List, { title: string; body: string }> = {
  mine: {
    title: "No open requests of yours",
    body: "A request starts on Home: describe the change, and LOGIQ reads it.",
  },
  involved: {
    title: "Nothing involves you yet",
    body: "Requests others raise show here once one routes a question to you or your department, or someone tags you.",
  },
  completed: {
    title: "Nothing completed yet",
    body: "A request moves here once it's approved for development or closed: yours, and the ones that involved you.",
  },
  archived: {
    title: "Nothing archived",
    body: "A request you archive moves here, for you and everyone involved. Unarchive it any time from its page.",
  },
};

const AND = new Intl.ListFormat("en-GB", { type: "conjunction" });

/** Nothing on this tab matches the search: the tabs that do, or what search covers. */
function noMatch(
  { list, q }: { list: List; q: string },
  { counts, project }: { counts: Record<List, number>; project: string },
): Empty {
  const elsewhere = LISTS.filter((l) => l.id !== list && counts[l.id] > 0);
  if (elsewhere.length > 0)
    return {
      title: `No matches in ${label(list)}`,
      body: `“${q}” matches ${AND.format(elsewhere.map((l) => `${String(counts[l.id])} in ${l.label}`))}.`,
      actions: elsewhere.map((l) => ({
        kind: "tab",
        list: l.id,
        label: `Show ${counts[l.id] === 1 ? "it" : "them"} in ${l.label}`,
      })),
    };
  return {
    title: `Nothing matches “${q}”`,
    body: `Search looks at titles, CR IDs, Jira keys, who raised a request and the request's own words, in all four lists of ${project}. Try a shorter word, or the CR number alone.`,
    actions: [{ kind: "clear_q" }],
  };
}

/** The toggle or a filter hides every match: say which, and how many match without it. */
function filtered(
  s: ListState,
  { q, inTab, needsYou, names }: { q: string; inTab: number; needsYou: number; names: Names },
): Empty {
  const matching = q ? ` that matches “${q}”` : "";
  const are = (n: number, verb: [string, string]) => `${String(n)} ${n === 1 ? verb[0] : verb[1]}`;
  if (s.needsYou && !s.waiting && !s.by)
    return {
      title: `Nothing needs you${matching}`,
      body: `Your next steps show here. ${are(inTab, ["request is", "requests are"])} with someone else or an agent.`,
      actions: [{ kind: "needs_off" }],
    };
  const filter = s.waiting ? "waiting" : "by";
  // With the toggle on, what the filter hides is among the ones that need you.
  const without = s.needsYou ? needsYou : inTab;
  const who = s.waiting
    ? `waiting on ${waitingPhrase(s.waiting, names.waiting)}`
    : `raised by ${names.by ?? "this person"}`;
  return {
    title: `None ${who}${q ? ` match “${q}”` : ""}`,
    body: `${are(without, ["request matches", "requests match"])} without the ${filter === "waiting" ? "Waiting on" : "Raised by"} filter.`,
    actions: [{ kind: "remove", filter }],
  };
}

/** `counts` are each tab's rows under the search only, `needsYou` this tab's that need you (the
 * toggle's count); `project` names the project searched. */
export function emptyOf(
  s: ListState,
  {
    counts,
    needsYou,
    names,
    project,
  }: { counts: Record<List, number>; needsYou: number; names: Names; project: string },
): Empty {
  const q = s.q.trim();
  const inTab = counts[s.list];
  if (!q && filters(s) === 0) {
    const tab = TAB_EMPTY[s.list];
    return { ...tab, actions: s.list === "mine" ? [{ kind: "home" }] : [] };
  }
  if (q && inTab === 0) return noMatch({ list: s.list, q }, { counts, project });
  return filtered(s, { q, inTab, needsYou, names });
}
