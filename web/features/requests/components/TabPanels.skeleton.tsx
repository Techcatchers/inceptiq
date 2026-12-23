// A CR tab while it loads (approved states: 3 skeleton cards), at the cards' footprint. Pure markup.
import { Skeleton } from "@/ui/skeleton";

const CARDS = ["a", "b", "c"];

export function TabPanelsSkeleton() {
  return (
    <div aria-hidden="true" className="gap-card-gap grid">
      {CARDS.map((key, i) => (
        <div key={key} className="bg-card shadow-raised grid gap-3 rounded-lg px-5 py-4">
          <Skeleton className="h-6 w-2/5 rounded-sm" />
          <Skeleton className="h-3 w-4/5 rounded-sm" />
          <Skeleton className="h-3 w-3/5 rounded-sm" />
          {i === 0 && <Skeleton className="mt-2 h-24 rounded-md" />}
        </div>
      ))}
    </div>
  );
}
