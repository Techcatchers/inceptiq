// The code compare while it loads: one pane, a header bar and LINES code lines. Pure markup.
import { Skeleton } from "./skeleton";

const LINES = ["w-3/4", "w-2/3", "w-5/6", "w-1/2", "w-3/5"];

export function CodeCompareSkeleton() {
  return (
    <div aria-hidden="true" className="border-hairline grid gap-2 border-t pb-3">
      <Skeleton className="h-10 w-full rounded-none" />
      {LINES.map((w) => (
        <Skeleton key={w} className={`mx-3 h-4 ${w} rounded-sm`} />
      ))}
    </div>
  );
}
