// How sure the simulation is, while the simulation loads: the tally row and three run rows. Pure
// markup.
import { Card, CardBody, CardHeader } from "@/ui/card";
import { Skeleton } from "@/ui/skeleton";

const RUNS = ["w-3/5", "w-1/4", "w-4/5"];

export function SimulationCardSkeleton() {
  return (
    <Card aria-hidden="true">
      <CardHeader>
        <Skeleton className="size-8 rounded-md" />
        <Skeleton className="h-5 w-56 rounded-sm" />
      </CardHeader>
      <CardBody>
        <Skeleton className="h-4 w-2/3 rounded-sm" />
        {RUNS.map((w) => (
          <Skeleton key={w} className={`h-5 ${w} rounded-sm`} />
        ))}
      </CardBody>
    </Card>
  );
}
