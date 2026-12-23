// The top bar while the org loads: the brand, the nav and the account, at their real footprint.
import { Skeleton } from "@/ui/skeleton";

export function TopBarSkeleton() {
  return (
    <div aria-hidden="true" className="flex min-h-13 items-center gap-4 pr-3 pl-4">
      <Skeleton className="h-6 w-36 rounded-sm" />
      <Skeleton className="tablet:block hidden h-4 w-48 rounded-sm" />
      <Skeleton className="ml-auto h-7 w-18 rounded-md" />
    </div>
  );
}
