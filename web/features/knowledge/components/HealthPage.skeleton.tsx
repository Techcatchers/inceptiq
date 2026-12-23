// A source's health page while it loads: the headline, the fact strip and the resource rows, as drawn
// (PRD 12 §2). Pure markup.
import { Card } from "@/ui/card";
import { RowListSkeleton } from "@/ui/row-list.skeleton";
import { Skeleton } from "@/ui/skeleton";

export function HealthPageSkeleton() {
  return (
    <div aria-hidden="true" className="gap-card-gap grid">
      <div className="grid gap-2">
        <Skeleton className="h-3 w-40 rounded-sm" />
        <Skeleton className="h-6 w-48 rounded-sm" />
        <Skeleton className="h-3 w-2/3 rounded-sm" />
      </div>
      <Card className="tablet:grid-cols-4 grid grid-cols-1 overflow-hidden sm:grid-cols-2">
        {["a", "b", "c", "d"].map((k) => (
          <div key={k} className="grid gap-2 px-4 py-3">
            <Skeleton className="h-3 w-16 rounded-sm" />
            <Skeleton className="h-4 w-24 rounded-sm" />
          </div>
        ))}
      </Card>
      <RowListSkeleton />
    </div>
  );
}
