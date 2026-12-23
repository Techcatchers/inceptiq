"use client";

// A two-run row's results: the sticky section bar with the view switch, the
// shared Summary section, then Combined (the default) or Evaluation, each the switch's tab panel, in
// the URL as &view=evaluation. While PROTOLAB runs again the bar hides and Combined stays.
import type { ReactNode } from "react";
import { TabPanel, Tabs } from "@/ui/tabs";
import { useSimulateView } from "../context";
import { sectionId, sectionIndex } from "../two-runs";
import { useHashLanding } from "../useHashLanding";
import { useUrlState } from "../useUrlState";
import { CombinedView } from "./CombinedView";
import { EvaluationView } from "./EvaluationView";
import { RunSummaryCard } from "./RunSummaryCard";
import { SimSection } from "./SimSection";
import { SimulateSectionBar } from "./SimulateSectionBar";
import { viewFrom } from "./ViewSwitch";

export function TwoRunResults({ approve }: { approve: ReactNode }) {
  const { sim, running } = useSimulateView();
  const url = useUrlState();
  const view = viewFrom(url.params.get("view"));
  useHashLanding(!running);
  const summary = (
    <SimSection
      id={sectionId("summary")}
      title="Summary"
      purpose="What the two runs found, and how far they agree."
      deep={view === "evaluation"}
    >
      <RunSummaryCard />
    </SimSection>
  );
  if (running)
    return (
      <>
        {summary}
        <CombinedView approve={approve} />
      </>
    );
  // A grid item with min-w-0, so the section bar scrolls inside it and never widens the page.
  return (
    <div className="grid min-w-0 grid-cols-[minmax(0,1fr)]">
      <Tabs
        selected={view}
        onSelect={(next) => {
          url.set({ view: next === "evaluation" ? "evaluation" : null, run: null });
        }}
      >
        <div className="gap-card-gap grid grid-cols-[minmax(0,1fr)]">
          <SimulateSectionBar
            view={view}
            links={sectionIndex(sim, view, { approve: Boolean(approve) })}
          />
          {summary}
          <TabPanel id={view} className="gap-card-gap grid grid-cols-[minmax(0,1fr)]">
            {view === "evaluation" ? <EvaluationView /> : <CombinedView approve={approve} />}
          </TabPanel>
        </div>
      </Tabs>
    </div>
  );
}
