// The bell's feed while its project or inbox loads: one group's lines. Pure markup.
import { Skeleton } from "@/ui/skeleton";

export function BellSkeleton() {
  return (
    <div aria-hidden="true" className="grid gap-2 px-4 py-4">
      <Skeleton className="h-4 w-1/2 rounded-sm" />
      <Skeleton className="h-4 w-4/5 rounded-sm" />
      <Skeleton className="h-3 w-1/3 rounded-sm" />
    </div>
  );
}
