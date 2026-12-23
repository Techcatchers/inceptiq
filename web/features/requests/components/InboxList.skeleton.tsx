// The inbox while it loads: two question cards. Pure markup.
import { Skeleton } from "@/ui/skeleton";

const CARDS = ["a", "b"];

export function InboxListSkeleton() {
  return (
    <div aria-hidden="true" className="gap-card-gap grid">
      {CARDS.map((key) => (
        <div key={key} className="bg-card shadow-raised grid gap-3 rounded-lg px-5 py-4">
          <Skeleton className="h-5 w-1/2 rounded-sm" />
          <Skeleton className="h-4 w-4/5 rounded-sm" />
          <Skeleton className="h-3 w-1/3 rounded-sm" />
        </div>
      ))}
    </div>
  );
}
