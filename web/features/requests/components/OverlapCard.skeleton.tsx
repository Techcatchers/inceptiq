// "Changes what CR-1042 signed" while Impact loads: the
// title, a line, then 2 rows on the card's grid with the fixed column, at the real card's footprint.
// Impact's skeleton holds one per closed contract the CR overlaps (`CrOut.overlaps`). Pure markup.
import { Skeleton } from "@/ui/skeleton";
import { OVERLAP_CELL, OVERLAP_ROW } from "../area-grid";

const ROWS = ["a", "b"];

export function OverlapCardSkeleton() {
  return (
    <div aria-hidden="true" className="bg-card shadow-raised @container rounded-lg">
      <div className="px-card-x pt-card-y pb-card-y grid gap-3">
        <Skeleton className="h-5 w-64 max-w-full rounded-sm" />
        <Skeleton className="h-3 w-3/5 rounded-sm" />
      </div>
      <ul>
        {ROWS.map((row) => (
          <li key={row} className={`border-hairline border-t ${OVERLAP_ROW}`}>
            <Skeleton className="col-start-1 h-4 w-32 rounded-sm" />
            <Skeleton className={`h-3 w-36 rounded-sm ${OVERLAP_CELL}`} />
            <Skeleton className="col-start-1 h-3 w-4/5 rounded-sm" />
          </li>
        ))}
      </ul>
    </div>
  );
}
