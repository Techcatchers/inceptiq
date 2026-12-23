"use client";

// Combined's Systems section: one card per system with a pick (SystemCard), then, in one card, the
// systems with no logic of their own (a data source) as rows and the proposed structure.
import { Card } from "@/ui/card";
import { useSimulateView } from "../context";
import { pickOf, sectionId } from "../two-runs";
import { ProposedStructure } from "./ProposedStructure";
import { SimSection } from "./SimSection";
import { SystemCard } from "./SystemCard";
import { SystemRow } from "./SystemRow";
import { afterWords } from "../helpers";

export function CombinedSystems() {
  const { sim } = useSimulateView();
  const unpicked = sim.systems.filter((s) => !pickOf(sim, s.id));
  const proposed = sim.proposed.filter((p) => p.objects.length > 0);
  return (
    <SimSection
      id={sectionId("systems")}
      title="Systems"
      count={sim.systems.length}
      purpose={`Each system today and ${afterWords(sim)}, from ${sim.phase === "evaluating" ? "the run code picked for now" : "the run the evaluator picked"}${sim.no_change ? "; a what-if proposes no change" : ", and the change it needs"}.`}
    >
      {sim.systems.map((s) => {
        const p = pickOf(sim, s.id);
        return p ? <SystemCard key={s.id} system={s} pick={p} /> : null;
      })}
      {(unpicked.length > 0 || proposed.length > 0) && (
        <Card>
          <ul className="divide-hairline divide-y">
            {unpicked.map((s) => (
              <SystemRow key={s.id} system={s} />
            ))}
            {proposed.length > 0 && <ProposedStructure proposed={proposed} />}
          </ul>
        </Card>
      )}
    </SimSection>
  );
}
