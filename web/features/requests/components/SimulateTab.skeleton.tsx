// Simulate while it loads (the design's states: the table, the person's card, the cases). Pure markup.
import { Skeleton } from "@/ui/skeleton";

const ROWS = ["a", "b", "c", "d"];

export function SimulateTabSkeleton() {
  return (
    <div aria-hidden="true" className="gap-card-gap grid">
      <div className="bg-card shadow-raised grid gap-3 rounded-lg px-5 py-4">
        <Skeleton className="h-6 w-2/5 rounded-sm" />
        <Skeleton className="h-3 w-4/5 rounded-sm" />
        {ROWS.map((key) => (
          <Skeleton key={key} className="h-8 rounded-sm" />
        ))}
      </div>
      <div className="bg-card shadow-raised grid gap-3 rounded-lg px-5 py-4">
        <Skeleton className="h-5 w-1/3 rounded-sm" />
        <Skeleton className="h-4 w-4/5 rounded-sm" />
        <Skeleton className="h-9 w-2/5 justify-self-end rounded-md" />
      </div>
      <div className="bg-card shadow-raised grid gap-3 rounded-lg px-5 py-4">
        <Skeleton className="h-5 w-1/3 rounded-sm" />
        <Skeleton className="h-24 rounded-sm" />
      </div>
    </div>
  );
}
