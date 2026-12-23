// Impact while it loads (the approved impact-areas design): the areas card (title, line, 3
// rows with the state column), the ledger and the exploration card, at the real cards' footprint and
// on the same grid, so nothing moves when they fill. Pure markup.
import { Skeleton } from "@/ui/skeleton";
import { ROW_GRID, STATE_CELL, TEXT_CELL } from "../area-grid";
import { OverlapCardSkeleton } from "./OverlapCard.skeleton";

const ROWS = ["a", "b", "c"];

/** A skeleton card: title, line, then 3 rows on the areas' grid, with the state column or without. */
function card(key: string, state: boolean) {
  return (
    <div key={key} className="bg-card shadow-raised @container rounded-lg">
      <div className="px-card-x pt-card-y pb-card-y grid gap-3">
        <Skeleton className="h-5 w-56 max-w-full rounded-sm" />
        <Skeleton className="h-3 w-2/5 rounded-sm" />
      </div>
      <ul>
        {ROWS.map((row) => (
          <li key={row} className={`border-hairline border-t ${ROW_GRID}`}>
            <Skeleton className={`h-4 w-3/5 rounded-sm ${TEXT_CELL}`} />
            {state && <Skeleton className={`h-3 w-24 rounded-sm ${STATE_CELL}`} />}
            <Skeleton className={`h-3 w-4/5 rounded-sm ${TEXT_CELL}`} />
          </li>
        ))}
      </ul>
    </div>
  );
}

/** `overlaps`: the closed contracts the CR overlaps, each a "Changes what … signed" card. */
export function ImpactSkeleton({ overlaps = 0 }: { overlaps?: number }) {
  return (
    <div aria-hidden="true" className="gap-card-gap grid">
      {card("areas", true)}
      {Array.from({ length: overlaps }, (_, i) => (
        <OverlapCardSkeleton key={i} />
      ))}
      {card("size", false)}
      {card("exploration", false)}
    </div>
  );
}
