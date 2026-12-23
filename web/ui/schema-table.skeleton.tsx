// The schema table while it loads: its header row and ROWS hairline rows. Pure markup.
import { Skeleton } from "./skeleton";

const ROWS = 3;

export function SchemaTableSkeleton() {
  return (
    <div aria-hidden="true" className="grid">
      <Skeleton className="h-8 w-full rounded-none" />
      {Array.from({ length: ROWS }, (_, i) => (
        <div key={i} className="border-hairline grid grid-cols-3 gap-3 border-b p-3">
          <Skeleton className="h-4 w-3/4 rounded-sm" />
          <Skeleton className="h-4 w-2/3 rounded-sm" />
          <Skeleton className="h-4 w-1/2 rounded-sm" />
        </div>
      ))}
    </div>
  );
}
