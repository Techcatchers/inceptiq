// The Sources tab while it loads: the Sources rows and the kind table, as drawn (PRD 12 §2). Pure markup.
import { Card } from "@/ui/card";
import { Skeleton } from "@/ui/skeleton";

const ROWS = ["a", "b", "c"];
const KINDS = ["a", "b", "c", "d", "e", "f"];

export function SourcesTabSkeleton() {
  return (
    <div aria-hidden="true" className="gap-card-gap grid">
      <Card>
        <div className="px-card-x py-card-y flex min-h-8 items-center">
          <Skeleton className="h-5 w-24 rounded-sm" />
        </div>
        <ul className="border-hairline divide-hairline divide-y border-t">
          {ROWS.map((k) => (
            <li
              key={k}
              className="px-card-x grid grid-cols-[1.25rem_minmax(0,1fr)_6.5rem_11.5rem] gap-x-3 gap-y-2 py-3"
            >
              <Skeleton className="size-4 rounded-sm" />
              <Skeleton className="h-4 w-1/3 rounded-sm" />
              <Skeleton className="h-3 w-full rounded-sm" />
              <Skeleton className="h-4 w-24 justify-self-end rounded-sm" />
              <Skeleton className="col-[2/-1] h-3 w-1/2 rounded-sm" />
            </li>
          ))}
        </ul>
      </Card>
      <Card>
        <div className="px-card-x py-card-y flex min-h-8 items-center">
          <Skeleton className="h-5 w-32 rounded-sm" />
        </div>
        <ul className="border-hairline divide-hairline divide-y border-t">
          {KINDS.map((k) => (
            <li key={k} className="px-card-x grid grid-cols-[2fr_1fr_1fr_1fr] gap-3 py-3">
              <Skeleton className="h-4 w-2/3 rounded-sm" />
              <Skeleton className="h-4 w-1/2 rounded-sm" />
              <Skeleton className="h-4 w-1/3 justify-self-end rounded-sm" />
              <Skeleton className="h-4 w-1/3 justify-self-end rounded-sm" />
            </li>
          ))}
        </ul>
      </Card>
    </div>
  );
}
