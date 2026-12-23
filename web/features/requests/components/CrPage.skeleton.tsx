// A request while it loads (approved states: the header and 3 skeleton cards), inside the same card
// band and frame as the real page, centred at the reading tabs' 52rem measure (the URL's tab isn't
// known at build time). Pure markup.
import { cn } from "@/ui/cn";
import { pageWidth } from "@/ui/page";
import { Skeleton } from "@/ui/skeleton";
import { CrHeaderSkeleton } from "./CrHeader.skeleton";
import { TabPanelsSkeleton } from "./TabPanels.skeleton";

export function CrPageSkeleton() {
  return (
    <div aria-hidden="true">
      <div className="bg-card border-hairline border-b">
        <div
          className={cn(
            "mx-auto grid grid-cols-[minmax(0,1fr)] gap-4 px-4 pt-6 sm:px-6 sm:pt-8",
            pageWidth("cr"),
          )}
        >
          <CrHeaderSkeleton />
          <Skeleton className="mb-3 h-6 w-3/4 rounded-sm" />
        </div>
      </div>
      <div className={cn("mx-auto px-4 pt-6 pb-12 sm:px-6 sm:pt-8", pageWidth("cr"))}>
        <TabPanelsSkeleton />
      </div>
    </div>
  );
}
