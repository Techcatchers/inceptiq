// The Contract page while it loads: the header band (the crumbs, title, chips, signatures and the
// PROTOLAB line) and the tab bar at the 52rem measure, then the Overview's first cards at its data
// width, all centred. Pure markup.
import { Skeleton } from "@/ui/skeleton";
import { BAND, main } from "./layout";
import { ContractHeaderSkeleton } from "./ContractHeader.skeleton";
import { TabPanelSkeleton } from "./TabPanel.skeleton";

export function ContractPageSkeleton() {
  return (
    <div aria-hidden="true">
      <div className="bg-card border-hairline border-b">
        <div className={BAND}>
          <ContractHeaderSkeleton />
          <Skeleton className="h-12 w-full rounded-none" />
        </div>
      </div>
      <div className={main(true)}>
        <TabPanelSkeleton tab="overview" />
      </div>
    </div>
  );
}
