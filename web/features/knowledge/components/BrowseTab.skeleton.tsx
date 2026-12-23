// Browse's results while they load: the status line, then 6 rows as drawn (PRD 12 §2). Pure markup.
import { Skeleton } from "@/ui/skeleton";

const ROWS = [
  { k: "a", w: "w-1/4", m: "w-1/2" },
  { k: "b", w: "w-1/5", m: "w-2/5" },
  { k: "c", w: "w-1/3", m: "w-1/2" },
  { k: "d", w: "w-1/4", m: "w-1/3" },
  { k: "e", w: "w-1/5", m: "w-1/2" },
  { k: "f", w: "w-1/3", m: "w-2/5" },
];

export function BrowseRowsSkeleton() {
  return ROWS.map((r) => (
    <li
      key={r.k}
      aria-hidden="true"
      className="px-card-x grid grid-cols-[1.25rem_minmax(0,1fr)] gap-x-3 gap-y-2 py-3"
    >
      <Skeleton className="size-4 rounded-sm" />
      <Skeleton className={`h-4 rounded-sm ${r.w}`} />
      <Skeleton className={`col-start-2 h-3 rounded-sm ${r.m}`} />
    </li>
  ));
}
