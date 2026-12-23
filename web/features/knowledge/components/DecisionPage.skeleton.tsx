// A decision while it loads: the headline, then the focus card, as drawn (PRD 12 §2). Pure markup.
import { Card } from "@/ui/card";
import { Skeleton } from "@/ui/skeleton";

export function DecisionPageSkeleton() {
  return (
    <div aria-hidden="true" className="gap-card-gap grid">
      <div className="grid gap-2">
        <Skeleton className="h-3 w-40 rounded-sm" />
        <Skeleton className="h-6 w-80 rounded-sm" />
        <Skeleton className="h-3 w-56 rounded-sm" />
      </div>
      <Card variant="focus" className="px-card-x py-card-y grid gap-3">
        <Skeleton className="h-6 w-40 rounded-sm" />
        {["a", "b", "c", "d", "e"].map((k) => (
          <Skeleton key={k} className="h-4 w-3/4 rounded-sm" />
        ))}
      </Card>
    </div>
  );
}
