// How the change flows while it loads: the header with a two-segment switch, the lede, then Today and
// After as two columns of four text lines (no canvas), so nothing shifts when it fills. Pure markup.
import { Card, CardHeader } from "./card";
import { Skeleton } from "./skeleton";

const LINES = ["w-11/12", "w-4/5", "w-3/4", "w-2/3"];

export function FlowCardSkeleton() {
  return (
    <Card className="@container">
      <CardHeader className="pb-3">
        <Skeleton className="h-5 w-48 rounded-sm" />
        <Skeleton className="ml-auto h-9 w-56 rounded-md max-sm:ml-0 max-sm:w-full" />
      </CardHeader>
      <div className="px-card-x grid gap-2 pb-4">
        <Skeleton className="h-4 w-3/5 rounded-sm" />
        <Skeleton className="h-4 w-2/5 rounded-sm" />
      </div>
      <div className="border-hairline grid grid-cols-[minmax(0,1fr)] border-t @min-[44rem]:grid-cols-[minmax(0,5fr)_minmax(0,7fr)]">
        {["today", "after"].map((half) => (
          <div key={half} className="px-card-x grid content-start gap-3 pt-4 pb-6">
            <Skeleton className="h-4 w-24 rounded-sm" />
            {LINES.map((w) => (
              <Skeleton key={w} className={`h-4 ${w} rounded-sm`} />
            ))}
          </div>
        ))}
      </div>
    </Card>
  );
}
