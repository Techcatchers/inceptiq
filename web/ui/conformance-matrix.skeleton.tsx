// The conformance matrix while it loads: a header row, then ROWS rows of a scenario and COLUMNS cell
// pills. Pure markup.
import { Skeleton } from "./skeleton";

const ROWS = 5;
const COLUMNS = 2;

export function ConformanceMatrixSkeleton() {
  return (
    <div aria-hidden="true" className="grid">
      <Skeleton className="h-12 w-full rounded-none" />
      {Array.from({ length: ROWS }, (_, r) => (
        <div key={r} className="border-hairline grid grid-cols-3 items-center gap-3 border-b p-3">
          <Skeleton className="h-8 w-4/5 rounded-sm" />
          {Array.from({ length: COLUMNS }, (_, c) => (
            <Skeleton key={c} className="h-7 w-24 rounded-md" />
          ))}
        </div>
      ))}
    </div>
  );
}
