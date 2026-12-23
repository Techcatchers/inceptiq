"use client";

// How sure the simulation is (DESIGN.md, 15 Nov): the agreement tally, each run with its model, what
// it did and its code hash, and where the records came from. From the simulation this version pins
// (read by its ID); if the API can't find it, the card says so; any other failure offers Try again.
// A contract pinned to a two-run simulation shows how each system's figures were chosen instead.
import { messageOf } from "@/lib/api/client";
import { AgentMark } from "@/ui/agent-mark";
import { Card, CardBody, CardHeader, CardTitle } from "@/ui/card";
import { ErrorAlert } from "@/ui/error-alert";
import { useContractView } from "../context";
import { SimulationCardSkeleton } from "./SimulationCard.skeleton";
import { PicksCard } from "./PicksCard";
import { SimulationRuns } from "./SimulationRuns";

export function SimulationCard() {
  const { contract, sim, simPending, simMissing, simError, simRetry } = useContractView();
  // Two runs: how each system's figures were chosen, from the contract.
  if (contract.picks.length > 0) return <PicksCard contract={contract} />;
  if (simPending) return <SimulationCardSkeleton />;
  if (!sim && simError && !simMissing)
    return (
      <ErrorAlert
        title={`${contract.simulation_id}'s runs didn't load`}
        message={messageOf(simError)}
        onRetry={simRetry}
      />
    );
  return (
    <Card>
      <CardHeader>
        <AgentMark agent="PROTOLAB" />
        <CardTitle>How sure the simulation is</CardTitle>
      </CardHeader>
      <CardBody>
        {sim ? (
          <SimulationRuns sim={sim} contract={contract} />
        ) : (
          <p className="text-ink-muted max-w-[62ch]">
            This version is pinned to {contract.simulation_id}, run on code{" "}
            <code translate="no" className="font-mono">
              {contract.code_hash.slice(0, 7)}
            </code>
            . That simulation can&apos;t be found, so its runs aren&apos;t shown here.
          </p>
        )}
      </CardBody>
    </Card>
  );
}
