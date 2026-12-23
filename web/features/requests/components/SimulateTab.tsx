"use client";

// Simulate. A project with a normal example (the seeded engine path, CR-1042) shows what each
// reading pays (the simulate-contract design, screen 1); any other gets the generic tab
// (ADR 0012 §9, the generic-simulate design), with the approve card last. The examples
// decide which, so a generic CR never waits on, or even asks for, the engine's `/behaviour`.
import { GenericSimulate } from "@/features/simulate/components/GenericSimulate";
import { MEASURE } from "@/ui/page";
import { useExamples } from "../hooks";
import type { Cr } from "../schemas";
import { ApproveGenericCard } from "./ApproveGenericCard";
import { SeededSimulate } from "./SeededSimulate";
import { SimulateTabSkeleton } from "./SimulateTab.skeleton";
import { TabError } from "./TabError";

export function SimulateTab({ id, cr }: { id: string; cr: Cr | undefined }) {
  const examples = useExamples(cr?.project_id);
  if (!cr || examples.isPending) return <SimulateTabSkeleton />;
  if (examples.isError) {
    return (
      <div className={MEASURE}>
        <TabError
          what="The readings"
          error={examples.error}
          onRetry={() => void examples.refetch()}
        />
      </div>
    );
  }
  // core/cr/simulate.py `hero`: the engine prices a CR on the project's first normal example; with
  // none it's a simulated CR (ADR 0012 §8.7), approved on PROTOLAB's run.
  if (!examples.data.some((e) => e.kind === "normal")) {
    return (
      <GenericSimulate
        id={id}
        cr={cr}
        // Keyed by the simulation and fingerprint: a Keep's or Re-run's new run starts a fresh card.
        approve={(state) => (
          <ApproveGenericCard key={`${state.sim.id}:${cr.fingerprint ?? ""}`} cr={cr} {...state} />
        )}
      />
    );
  }
  return <SeededSimulate id={id} cr={cr} examples={examples.data} />;
}
