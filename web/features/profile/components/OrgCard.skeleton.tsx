// The organisation card while the org loads, at its real footprint (PRD 12 §2, Skeletons): the
// header, the name and logo fields, and the footer's Save. Pure markup.
import { Skeleton } from "@/ui/skeleton";

export function OrgCardSkeleton() {
  return (
    <div aria-hidden="true" className="bg-card shadow-raised grid gap-0 rounded-lg">
      <div className="px-card-x pt-card-y flex items-center justify-between">
        <Skeleton className="h-5 w-32 rounded-sm" />
        <Skeleton className="h-3 w-36 rounded-sm" />
      </div>
      <div className="px-card-x pb-card-y tablet:grid-cols-2 grid gap-6 pt-3">
        <div className="grid gap-2">
          <Skeleton className="h-4 w-12 rounded-sm" />
          <Skeleton className="h-9 rounded-md" />
        </div>
        <div className="flex items-center gap-3">
          <Skeleton className="size-12 rounded-md" />
          <Skeleton className="h-3 flex-1 rounded-sm" />
          <Skeleton className="h-9 w-24 rounded-md" />
        </div>
      </div>
      <div className="border-hairline px-card-x flex justify-end border-t py-3">
        <Skeleton className="h-9 w-16 rounded-md" />
      </div>
    </div>
  );
}
