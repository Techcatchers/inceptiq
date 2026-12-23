"use client";

// The selected tab's cards. Each tab reads its own data, by the CR's ID from the URL, so its query
// starts with the CR's own rather than after it. The page's frame sets the width (CrView). No panel
// padding, so the cards share the header's edges.
import type { ReactNode } from "react";
import { TabPanel } from "@/ui/tabs";
import type { TabId } from "../helpers";
import type { Cr } from "../schemas";
import type { RunControl } from "../useRunControl";
import { ContractTab } from "./ContractTab";
import { ConversationTab } from "./ConversationTab";
import { ForYouTab } from "./ForYouTab";
import { ImpactTab } from "./ImpactTab";
import { PeopleTab } from "./PeopleTab";
import { RiskTab } from "./RiskTab";
import { SimulateTab } from "./SimulateTab";
import { TimelineTab } from "./TimelineTab";

type Props = { tab: TabId; id: string; cr: Cr | undefined; ctl: RunControl };

export function TabPanels({ tab, id, cr, ctl }: Props) {
  const panels: Record<TabId, ReactNode> = {
    foryou: <ForYouTab id={id} cr={cr} ctl={ctl} />,
    conversation: <ConversationTab id={id} cr={cr} />,
    impact: <ImpactTab id={id} cr={cr} />,
    people: <PeopleTab id={id} cr={cr} />,
    risk: <RiskTab id={id} />,
    simulate: <SimulateTab id={id} cr={cr} />,
    contract: <ContractTab cr={cr} />,
    timeline: <TimelineTab id={id} owner={cr?.owner.display_name ?? null} />,
  };
  return (
    <TabPanel id={tab} className="gap-card-gap grid">
      {panels[tab]}
    </TabPanel>
  );
}
