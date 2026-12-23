"use client";

// The Knowledge base page (ADR 0017 §9; DESIGN.md, Knowledge base): the shell width, the headline,
// the project line with Change on Home, a one-sentence lede, then Sources · Browse · Decisions ·
// Contracts, the tab in the URL. Decisions counts the org's; Contracts the project's signed ones.
import { useRouter } from "next/navigation";
import type { ReactNode } from "react";
import { formatCount } from "@/lib/numbers";
import { Page, PageHeader } from "@/ui/page";
import { TabBar, TabPanel, Tabs, type TabItem } from "@/ui/tabs";
import { kbHref, type Tab, TABS } from "../helpers";
import { useDecisionTotal, useKbSources } from "../hooks";

export function KbTabs({
  tab,
  project,
  children,
}: {
  tab: Tab;
  project: { id: string; name: string };
  children: ReactNode;
}) {
  const router = useRouter();
  const contracts = useKbSources(project.id).data?.totals.contracts;
  const decisions = useDecisionTotal();
  const counts: Partial<Record<Tab, number | undefined>> = { decisions, contracts };
  const items: TabItem[] = TABS.map((t) => {
    const n = counts[t.id];
    return n === undefined ? { ...t } : { ...t, meta: formatCount(n) };
  });
  return (
    // One shrinkable column: on a phone the tab bar scrolls inside itself, never the page.
    <Page width="wide" className="grid-cols-[minmax(0,1fr)]">
      <PageHeader
        title="Knowledge base"
        project={project}
        meta={
          <p className="text-body text-ink max-w-[64ch]">
            What INCEPTIQ has stored from {project.name}&apos;s systems and requests: the index
            LOGIQ and PROTOLAB read, the signed contracts, and the org&apos;s decisions they reuse.
            Admins only.
          </p>
        }
      />
      <Tabs
        selected={tab}
        onSelect={(id) => {
          router.push(kbHref({ tab: id === "sources" ? null : id }));
        }}
      >
        <TabBar label="Knowledge base" items={items} />
        <TabPanel id={tab} className="gap-card-gap grid pt-6">
          {children}
        </TabPanel>
      </Tabs>
    </Page>
  );
}
