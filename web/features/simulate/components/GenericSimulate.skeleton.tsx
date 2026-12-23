// The generic Simulate tab while it loads: the run summary (the focus card), then the systems, how
// the change flows and the scenarios. `results` is the two cards under the drafting card while PROTOLAB runs (the design's
// drafting state). Pure markup.
import { Card, CardBody, CardHeader } from "@/ui/card";
import { Skeleton } from "@/ui/skeleton";
import { FlowCardSkeleton } from "@/ui/flow-card.skeleton";

const CHIPS = ["w-40", "w-28", "w-36"];
const ROWS = ["a", "b", "c", "d"];

export function GenericSimulateSkeleton({ results = false }: { results?: boolean }) {
  return (
    <div aria-hidden="true" className="gap-card-gap grid">
      {!results && (
        <Card variant="focus">
          <CardHeader>
            <Skeleton className="size-8 rounded-md" />
            <Skeleton className="h-6 w-3/5 rounded-sm" />
          </CardHeader>
          <CardBody>
            <div className="flex flex-wrap gap-2">
              {CHIPS.map((w) => (
                <Skeleton key={w} className={`h-8 ${w} rounded-md`} />
              ))}
            </div>
            <Skeleton className="h-4 w-1/2 rounded-sm" />
            <Skeleton className="h-4 w-4/5 rounded-sm" />
          </CardBody>
        </Card>
      )}
      <Card>
        <CardHeader>
          <Skeleton className="h-5 w-2/5 rounded-sm" />
        </CardHeader>
        <CardBody>
          <Skeleton className="h-3 w-3/4 rounded-sm" />
          <Skeleton className="h-9 rounded-sm" />
          <Skeleton className="h-3 w-3/5 rounded-sm" />
          <Skeleton className="h-9 rounded-sm" />
        </CardBody>
      </Card>
      <FlowCardSkeleton />
      <Card>
        <CardHeader>
          <Skeleton className="h-5 w-1/4 rounded-sm" />
        </CardHeader>
        <CardBody>
          {ROWS.map((key) => (
            <Skeleton key={key} className="h-10 rounded-sm" />
          ))}
        </CardBody>
      </Card>
    </div>
  );
}
