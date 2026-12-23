// The CR's header while it loads: the meta line, the title, then the stage bar's box at its real
// height (a 4-segment track and one line). Pure markup.
import { Skeleton } from "@/ui/skeleton";

export function CrHeaderSkeleton() {
  return (
    <div aria-hidden="true" className="grid gap-3">
      <div className="grid gap-2">
        <Skeleton className="h-3 w-2/5 rounded-sm" />
        <Skeleton className="h-6 w-4/5 rounded-sm" />
      </div>
      <div className="bg-card shadow-raised rounded-lg">
        <div className="border-hairline grid grid-cols-4 gap-3 border-b px-4 py-3">
          {[0, 1, 2, 3].map((i) => (
            <Skeleton key={i} className="h-4 rounded-sm" />
          ))}
        </div>
        <div className="flex min-h-15 items-center gap-3 px-4 py-3">
          <Skeleton className="size-8 shrink-0 rounded-md" />
          <Skeleton className="h-4 w-1/2 rounded-sm" />
        </div>
      </div>
    </div>
  );
}
