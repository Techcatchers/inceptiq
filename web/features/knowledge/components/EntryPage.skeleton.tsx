// An entry while it loads: the headline, then two cards, as drawn (PRD 12 §2). Pure markup.
import { Card } from "@/ui/card";
import { Skeleton } from "@/ui/skeleton";

export function EntryPageSkeleton() {
  return (
    <div aria-hidden="true" className="gap-card-gap grid">
      <div className="grid gap-2">
        <Skeleton className="h-3 w-40 rounded-sm" />
        <Skeleton className="h-6 w-64 rounded-sm" />
        <Skeleton className="h-3 w-48 rounded-sm" />
      </div>
      {["a", "b"].map((k) => (
        <Card key={k} className="px-card-x py-card-y grid gap-3">
          <Skeleton className="h-5 w-32 rounded-sm" />
          <Skeleton className="h-12 w-full rounded-md" />
          <Skeleton className="h-3 w-2/3 rounded-sm" />
        </Card>
      ))}
    </div>
  );
}
