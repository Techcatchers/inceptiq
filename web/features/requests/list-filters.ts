// Requests' filter options: Waiting on (Anyone, An agent
// working, then each department and person, each with its count, a zero disabled; "You" is the Needs
// you toggle) and Raised by (Anyone, then each requester). The counts are the API's facets; the
// chosen option shows even when nothing holds it now. Pure.
import type { FilterOption } from "@/ui/filter-popover";
import type { CrList } from "./list-schemas";
import type { ListState } from "./list-state";
import type { Names } from "./list-words";

/** Anyone: the filter's first option, which hides nothing. */
export const ANYONE = "";

type Facet = { id: string; label: string; count: number };

/** Every option's name seen, by id (useCrList's `labels`). */
type Labels = Record<string, string>;

/** The chosen filters' names; null when never seen. */
export const namesOf = (s: ListState, labels: Labels): Names => ({
  waiting: (s.waiting && labels[s.waiting]) ?? null,
  by: (s.by && labels[s.by]) ?? null,
});

const unknownLabel = (id: string) => (id.startsWith("person:") ? "A person" : "A department");

export function waitingOptions(
  s: ListState,
  first: CrList | undefined,
  labels: Labels,
): FilterOption[] {
  const facets: Facet[] = first?.facets.waiting ?? [];
  const agent = facets.find((f) => f.id === "agent")?.count ?? 0;
  const known = facets.filter((f) => f.id !== "agent");
  const lost =
    s.waiting && s.waiting !== "agent" && !known.some((f) => f.id === s.waiting)
      ? [{ id: s.waiting, label: labels[s.waiting] ?? unknownLabel(s.waiting), count: 0 }]
      : [];
  const option = (group: string) => (f: Facet) => ({
    id: f.id,
    label: f.label,
    count: String(f.count),
    disabled: f.count === 0 && f.id !== s.waiting,
    group,
  });
  const rest = [...known, ...lost];
  return [
    { id: ANYONE, label: "Anyone" },
    {
      id: "agent",
      label: "An agent working",
      description: "LOGIQ or PROTOLAB is running",
      count: String(agent),
      disabled: agent === 0 && s.waiting !== "agent",
    },
    ...rest.filter((f) => f.id.startsWith("department:")).map(option("Departments")),
    ...rest.filter((f) => f.id.startsWith("person:")).map(option("People")),
  ];
}

export function raisedByOptions(
  s: ListState,
  first: CrList | undefined,
  labels: Labels,
): FilterOption[] {
  const people = first?.facets.raised_by ?? [];
  const lost = s.by && !people.some((p) => p.id === s.by);
  return [
    { id: ANYONE, label: "Anyone" },
    ...people.map((p) => ({ id: p.id, label: p.name, count: String(p.count) })),
    ...(lost && s.by ? [{ id: s.by, label: labels[s.by] ?? "This person", count: "0" }] : []),
  ];
}

/** Raised by shows when the list holds two or more requesters, or one is chosen. */
export const showsRaisedBy = (s: ListState, first: CrList | undefined) =>
  s.list !== "mine" && ((first?.facets.raised_by.length ?? 0) >= 2 || s.by !== null);
