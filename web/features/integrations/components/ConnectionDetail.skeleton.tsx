// The connection page while it loads (approved states table): the header, the strip and one card.
import { Skeleton } from "@/ui/skeleton";

export function ConnectionDetailSkeleton() {
  return (
    <div aria-hidden="true" className="gap-card-gap grid">
      <div className="grid gap-2">
        <Skeleton className="h-3 w-40 rounded-sm" />
        <Skeleton className="h-6 w-32 rounded-sm" />
        <Skeleton className="h-3 w-1/2 rounded-sm" />
      </div>
      <Skeleton className="shadow-raised h-18 rounded-lg" />
      <Skeleton className="shadow-raised h-48 rounded-lg" />
    </div>
  );
}
