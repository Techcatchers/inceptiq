// Integrations while it loads (approved states table): the header, a namespace row, and three tiles,
// at their real footprint. Pure markup.
import { Skeleton } from "@/ui/skeleton";

const TILES = ["a", "b", "c"];

export function OverviewSkeleton() {
  return (
    <div aria-hidden="true" className="gap-card-gap grid">
      <div className="grid gap-2">
        <Skeleton className="h-6 w-40 rounded-sm" />
        <Skeleton className="h-3 w-1/2 rounded-sm" />
      </div>
      <Skeleton className="shadow-raised h-32 rounded-lg" />
      <Skeleton className="h-5 w-24 rounded-sm" />
      <ul className="gap-card-gap grid sm:grid-cols-2 xl:grid-cols-3">
        {TILES.map((key) => (
          <li key={key} className="bg-card shadow-raised grid gap-3 rounded-lg px-5 py-4">
            <Skeleton className="h-9 w-3/5 rounded-md" />
            <Skeleton className="h-3 rounded-sm" />
            <Skeleton className="h-12 rounded-sm" />
            <Skeleton className="h-9 w-1/2 rounded-md" />
          </li>
        ))}
      </ul>
    </div>
  );
}
