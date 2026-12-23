"use client";

// Simulate on a project whose examples carry readings (the seeded engine path, CR-1042; the
// simulate-contract design, screen 1). Only this path reads `/behaviour`: 404 until every
// blocking decision is in, when there are no readings yet (PROTOLAB doesn't simulate a guess).
import { ApiError } from "@/lib/api/client";
import type { Example } from "../engine-schemas";
import { useBehaviour } from "../hooks";
import type { Cr } from "../schemas";
import { NoReadings } from "./NoReadings";
import { SimulateTabSkeleton } from "./SimulateTab.skeleton";
import { Simulation } from "./Simulation";
import { TabError } from "./TabError";

export function SeededSimulate({ id, cr, examples }: { id: string; cr: Cr; examples: Example[] }) {
  const behaviour = useBehaviour(id);
  if (behaviour.isPending) return <SimulateTabSkeleton />;
  if (behaviour.isError) {
    if (behaviour.error instanceof ApiError && behaviour.error.status === 404)
      return <NoReadings cr={cr} />;
    return (
      <TabError
        what="The behaviour"
        error={behaviour.error}
        onRetry={() => void behaviour.refetch()}
      />
    );
  }
  return <Simulation cr={cr} examples={examples} behaviour={behaviour.data} />;
}
