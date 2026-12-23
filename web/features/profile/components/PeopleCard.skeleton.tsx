// The people table while a project's business users load, at its real footprint (PRD 12 §2,
// Skeletons): five rows of avatar, name, chip, role, sign-in and Edit. The card keeps its real header
// and intro around it. Pure markup.
import { Skeleton } from "@/ui/skeleton";

const ROWS = ["a", "b", "c", "d", "e"];

export function PeopleCardSkeleton() {
  return (
    <div aria-hidden="true" className="border-hairline border-t">
      <Skeleton className="bg-surface h-8 rounded-none" />
      {ROWS.map((row) => (
        <div
          key={row}
          className="border-hairline grid grid-cols-[minmax(0,2fr)_minmax(0,2fr)_minmax(0,1fr)_minmax(0,1.5fr)_auto] items-center gap-3 border-t p-3 max-sm:grid-cols-2"
        >
          <span className="flex items-center gap-3">
            <Skeleton className="size-7 shrink-0 rounded-full" />
            <span className="grid flex-1 gap-1.5">
              <Skeleton className="h-3.5 w-3/4 rounded-sm" />
              <Skeleton className="h-3 w-1/2 rounded-sm" />
            </span>
          </span>
          <Skeleton className="h-5 w-32 rounded-full" />
          <Skeleton className="h-3.5 w-14 rounded-sm max-sm:hidden" />
          <Skeleton className="h-3.5 w-28 rounded-sm max-sm:hidden" />
          <Skeleton className="h-8 w-14 rounded-md max-sm:hidden" />
        </div>
      ))}
    </div>
  );
}
