// Recent while it loads, in the real row grid (ROW_GRID): the title, then line 2 (the status on the
// left, the risk mark in its fixed column). Pure markup. The grid lives here so the skeleton and the
// rows can't drift apart.
import { Card } from "@/ui/card";
import { cn } from "@/ui/cn";
import { Skeleton } from "@/ui/skeleton";

/** A request row's columns, keyed to the card's width (the wrapper is the container): the left zone,
 * then the risk mark's fixed track, so its bars sit at one x down a list. Under a 30rem card the track
 * and gap narrow. Each row has its own grid. */
export const ROW_GRID =
  "grid grid-cols-[minmax(0,1fr)_6.75rem] items-start gap-x-4 @max-[30rem]:grid-cols-[minmax(0,1fr)_6.25rem] @max-[30rem]:gap-x-3";

/** Requests' columns, from a 44rem list: the title's column,
 * then the ID, the time and the risk on fixed tracks, so each starts at one x down the list. The
 * header strip takes the same tracks (`COLUMN_GRID` on a one-column grid). */
export const COLUMN_GRID =
  "@min-[44rem]:grid-cols-[minmax(0,1fr)_5rem_6.5rem_6.75rem] @min-[44rem]:items-baseline @min-[44rem]:gap-x-4";

const ROWS = [
  { key: "a", text: "w-4/5", line: "w-1/3" },
  { key: "b", text: "w-2/3", line: "w-1/2" },
  { key: "c", text: "w-3/4", line: "w-2/5" },
];

export function RecentSkeleton() {
  return (
    <div className="@container">
      <Card aria-hidden="true">
        <div className="px-card-x py-card-y flex min-h-8 items-center">
          <Skeleton className="h-5 w-24 rounded-sm" />
        </div>
        <ul className="border-hairline divide-hairline divide-y border-t">
          {ROWS.map((row) => (
            <li key={row.key} className={cn("px-card-x gap-y-2 py-3", ROW_GRID)}>
              <Skeleton className={`col-span-full h-4 rounded-sm ${row.text}`} />
              <Skeleton className={`ml-5 h-3 rounded-sm ${row.line}`} />
              <Skeleton className="h-3 w-20 rounded-sm" />
            </li>
          ))}
        </ul>
      </Card>
    </div>
  );
}
