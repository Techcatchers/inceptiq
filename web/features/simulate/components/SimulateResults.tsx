"use client";

// The results. A two-run row is sections under the sticky section bar: the
// shared Summary, then Combined (the default) or Evaluation, in the URL as &view=evaluation, each a
// tab panel of the bar's view switch; the bar hides while PROTOLAB runs again. An old k = 3 row
// renders as before, with no view switch: the run summary, how it works today and after (with the
// proposed structure), how the change flows with its trace, the scenarios, the cases a signed
// contract asserted (one card per baseline, ADR 0015 §4; not while PROTOLAB runs again), Try your
// own, then the approve slot (SimulateStates).
import type { ReactNode } from "react";
import { useSimulateView } from "../context";
import { baselinesOf } from "../inherited";
import { isTwoRun } from "../two-runs";
import { InheritedCard } from "./InheritedCard";
import { RunSummaryCard } from "./RunSummaryCard";
import { ScenariosCard } from "./ScenariosCard";
import { SimFlowCard } from "./SimFlowCard";
import { SystemsCard } from "./SystemsCard";
import { TryRecordCard } from "./TryRecordCard";
import { TwoRunResults } from "./TwoRunResults";

export function SimulateResults({ approve }: { approve: ReactNode }) {
  const { sim, running } = useSimulateView();
  if (isTwoRun(sim)) return <TwoRunResults approve={approve} />;
  return (
    <>
      <RunSummaryCard />
      <SystemsCard />
      <SimFlowCard />
      <ScenariosCard />
      {!running && baselinesOf(sim).map((b) => <InheritedCard key={b.anchor} baseline={b} />)}
      <TryRecordCard />
    </>
  );
}
