// Requests' column labels (DESIGN.md, Row list: the column label strip), on the rows' own tracks from
// a 44rem list: ID, Updated (Raised under Newest) and Risk in meta at 500, ink-subtle; the sorted one
// in ink with ArrowDown, turned up for Oldest update. Hidden from screen readers (the strip's wrapper),
// and not a table header: nothing here sorts.
import { cn } from "@/ui/cn";
import { ArrowDown } from "@/ui/icons";
import type { Sort } from "../list-state";
import { COLUMN_GRID } from "./Recent.skeleton";

/** The strip's tracks: one column, then the rows' four from 44rem. */
export const STRIP = `grid-cols-[minmax(0,1fr)] gap-x-4 ${COLUMN_GRID}`;

const COL = "text-meta text-ink-subtle hidden font-medium whitespace-nowrap @min-[44rem]:block";

export function ListColumns({ sort }: { sort: Sort }) {
  const byTime = sort !== "risk";
  const arrow = (up: boolean) => (
    <ArrowDown className={cn("ml-0.5 inline size-3 align-[-0.125rem]", up && "rotate-180")} />
  );
  return (
    <>
      <span className={COL}>ID</span>
      <span className={cn(COL, byTime && "text-ink")}>
        {sort === "created" ? "Raised" : "Updated"}
        {byTime && arrow(sort === "updated_asc")}
      </span>
      <span className={cn(COL, !byTime && "text-ink")}>
        Risk
        {!byTime && arrow(false)}
      </span>
    </>
  );
}
