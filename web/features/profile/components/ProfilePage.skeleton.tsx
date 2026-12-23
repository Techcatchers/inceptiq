// The business profile while the route loads (PRD 12 §2, Skeletons): the header, the organisation
// card and the people card, at their real footprint. Pure markup.
import { Skeleton } from "@/ui/skeleton";
import { OrgCardSkeleton } from "./OrgCard.skeleton";
import { PeopleCardSkeleton } from "./PeopleCard.skeleton";

export function ProfilePageSkeleton() {
  return (
    <div aria-hidden="true" className="gap-card-gap grid">
      <div className="grid gap-2">
        <Skeleton className="h-6 w-56 rounded-sm" />
        <Skeleton className="h-3 w-3/5 rounded-sm" />
      </div>
      <OrgCardSkeleton />
      <div className="bg-card shadow-lifted-strong rounded-lg">
        <div className="px-card-x pt-card-y pb-card-y grid gap-3">
          <Skeleton className="h-6 w-64 rounded-sm" />
          <Skeleton className="h-3.5 w-4/5 rounded-sm" />
        </div>
        <PeopleCardSkeleton />
      </div>
    </div>
  );
}
