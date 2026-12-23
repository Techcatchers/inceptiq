"use client";

// The selected tab's panel. Each tab reads the contract from the page's context. The page's frame
// sets the width (ContractView). No panel padding, so the cards share the header's edges.
import { TabPanel } from "@/ui/tabs";
import type { ContractTab } from "../helpers";
import { ConformanceTab } from "./ConformanceTab";
import { ContractScenariosTab } from "./ContractScenariosTab";
import { DecisionsTab } from "./DecisionsTab";
import { DraftsTab } from "./DraftsTab";
import { HistoryTab } from "./HistoryTab";
import { OverviewTab } from "./OverviewTab";

const PANELS: Record<ContractTab, () => React.JSX.Element> = {
  overview: OverviewTab,
  decisions: DecisionsTab,
  scenarios: ContractScenariosTab,
  conformance: ConformanceTab,
  drafts: DraftsTab,
  history: HistoryTab,
};

export function TabPanels({ tab }: { tab: ContractTab }) {
  const Panel = PANELS[tab];
  return (
    <TabPanel id={tab} className="gap-card-gap grid grid-cols-[minmax(0,1fr)]">
      <Panel />
    </TabPanel>
  );
}
