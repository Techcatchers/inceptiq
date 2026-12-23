// Requests' status line (DESIGN.md, Requests: Status line), the strip's polite region: "18 requests";
// filtered, "9 of 18 need you", with what's hidden in ink at 500. "Searching" while a new search loads
// over the old rows. Its Clear is ListClear, beside the region.
import type { ListState } from "../list-state";
import { statusOf, type Names } from "../list-words";

export function ListStatus({
  s,
  total,
  all,
  names,
  searching,
}: {
  s: ListState;
  total: number;
  /** The tab's rows before the search; null while unknown. */
  all: number | null;
  names: Names;
  searching: boolean;
}) {
  if (searching) return "Searching";
  return statusOf(s, { total, all, names }).map((p, i) =>
    typeof p === "string" ? (
      p
    ) : (
      <b key={i} className="text-ink font-medium">
        {p.strong}
      </b>
    ),
  );
}
