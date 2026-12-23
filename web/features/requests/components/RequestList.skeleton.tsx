// Requests' list while it loads: the strip, then five
// skeleton rows on the real tracks, the ID and time bars from 44rem, no group band. Pure markup.
import { RowList } from "@/ui/row-list";
import { Skeleton } from "@/ui/skeleton";
import { STRIP } from "./ListColumns";
import { COLUMN_GRID } from "./Recent.skeleton";

export const LIST_HEADING = "requests-list-h";

const BARS = ["w-4/5", "w-2/3", "w-3/4", "w-3/5", "w-1/2"];

export function RequestListSkeleton({ title }: { title: string }) {
  return (
    <div className="@container">
      <RowList
        title={title}
        headingId={LIST_HEADING}
        busy
        strip={{ status: "Loading requests", columns: null, grid: STRIP }}
      >
        {BARS.map((w) => (
          <li
            key={w}
            aria-hidden="true"
            className={`px-card-x grid grid-cols-[minmax(0,1fr)_6.75rem] gap-x-4 gap-y-2 py-3 ${COLUMN_GRID}`}
          >
            <Skeleton className={`col-span-full h-4 rounded-sm @min-[44rem]:col-span-1 ${w}`} />
            <Skeleton className="col-start-1 row-start-2 ml-5 h-3 w-1/3 rounded-sm" />
            <Skeleton className="hidden h-3 w-16 rounded-sm @min-[44rem]:col-start-2 @min-[44rem]:row-start-1 @min-[44rem]:block" />
            <Skeleton className="hidden h-3 w-20 rounded-sm @min-[44rem]:col-start-3 @min-[44rem]:row-start-1 @min-[44rem]:block" />
            <Skeleton className="col-start-2 row-start-2 h-3 w-20 rounded-sm @min-[44rem]:col-start-4 @min-[44rem]:row-start-1" />
          </li>
        ))}
      </RowList>
    </div>
  );
}
