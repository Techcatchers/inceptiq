"use client";

// Combined: sections in
// order, each a heading, a purpose line and its cards: Systems (one card per system, from its picked
// run), Close calls (only while one is open), How the change flows (the 21 Nov rule, code path and
// trace, with whose trace each system's is), Scenarios (the union), a signed contract's cases, Try
// your own, then Approve (the approve slot, untitled, since its section names it).
import type { ReactNode } from "react";
import { useSimulateView } from "../context";
import { KEEP_CAP, keptCount } from "../helpers";
import { baselinesOf } from "../inherited";
import { isEvaluating } from "../evaluating";
import { combinedScenarios, openCalls, sectionId, traceLine, unionLine } from "../two-runs";
import { CloseCallCard } from "./CloseCallCard";
import { CombinedSystems } from "./CombinedSystems";
import { CombinedScenarios } from "./CombinedScenarios";
import { InheritedCard } from "./InheritedCard";
import { ProvisionalNote } from "./ProvisionalNote";
import { SimFlowCard } from "./SimFlowCard";
import { SimSection } from "./SimSection";
import { TryRecordCard } from "./TryRecordCard";

export function CombinedView({ approve }: { approve: ReactNode }) {
  const { sim, running } = useSimulateView();
  // While the evaluator scores (§12.15): no close calls, Try your own or Approve, and the flow is
  // provisional; the scenarios mark their own cells.
  const evaluating = isEvaluating(sim);
  const calls = evaluating ? [] : openCalls(sim);
  const entity = sim.record_schema?.entity ?? "record";
  const scenarios = combinedScenarios(sim);
  return (
    <>
      <CombinedSystems />
      {calls.length > 0 && (
        <SimSection
          id={sectionId("close-calls")}
          title="Close calls"
          count={calls.length}
          purpose="Where the two runs read the request differently and no score settles it. You decide; nothing is picked until then."
        >
          {calls.map((p) => {
            const system = sim.systems.find((s) => s.id === p.system);
            return system ? <CloseCallCard key={p.system} system={system} pick={p} /> : null;
          })}
        </SimSection>
      )}
      <SimSection
        id={sectionId("flow")}
        title="How the change flows"
        meta={traceLine(sim)}
        purpose="From the request through each system, to what changes. Trace a scenario step by step under it."
      >
        {evaluating && <ProvisionalNote />}
        <SimFlowCard untitled />
      </SimSection>
      <SimSection
        id={sectionId("scenarios")}
        title="Scenarios"
        count={scenarios.length}
        meta={unionLine(sim)}
        purpose="Every case both runs wrote, run through both programs. The last column says whether the runs agree."
      >
        <CombinedScenarios shown={scenarios} />
        {!running && baselinesOf(sim).map((b) => <InheritedCard key={b.anchor} baseline={b} />)}
      </SimSection>
      {!evaluating && (
        <SimSection
          id={sectionId("try")}
          title="Try your own"
          meta={`${String(keptCount(sim))} of ${String(KEEP_CAP)} kept`}
          purpose={`Run ${/^[aeiou]/i.test(entity) ? "an" : "a"} ${entity} of your own through both runs' code.`}
        >
          <TryRecordCard untitled />
        </SimSection>
      )}
      {approve && !evaluating && (
        <SimSection
          id={sectionId("approve")}
          title="Approve the behaviour"
          purpose="What you're approving, and what it still waits for."
        >
          {approve}
        </SimSection>
      )}
    </>
  );
}
