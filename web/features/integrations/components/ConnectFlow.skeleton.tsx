// A connect flow while projects load (a cold load, or the return from the vendor): the header, the
// stepper and the step's card, at their real footprint. Pure markup.
import { Skeleton } from "@/ui/skeleton";

const KEYS = ["a", "b", "c", "d"];

export function ConnectFlowSkeleton({ steps }: { steps: number }) {
  return (
    <div aria-hidden="true" className="gap-card-gap grid">
      <div className="grid gap-2">
        <Skeleton className="h-3 w-40 rounded-sm" />
        <Skeleton className="h-6 w-64 rounded-sm" />
      </div>
      <div className="tablet:grid-cols-[13rem_minmax(0,1fr)] grid items-start gap-x-8 gap-y-4">
        <div className="tablet:grid hidden gap-4">
          {KEYS.slice(0, steps).map((key) => (
            <Skeleton key={key} className="h-10 rounded-sm" />
          ))}
        </div>
        <Skeleton className="shadow-raised h-72 rounded-lg" />
      </div>
    </div>
  );
}
