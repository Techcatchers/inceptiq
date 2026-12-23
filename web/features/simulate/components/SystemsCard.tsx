"use client";

// How it works today, and after the change (DESIGN.md, System row): one hairline row per system,
// never a card in a card, then the proposed structure as the last row, on surface.
import { Card, CardBody, CardHeader, CardTitle } from "@/ui/card";
import { EmptyState } from "@/ui/empty-state";
import { useSimulateView } from "../context";
import { ProposedStructure } from "./ProposedStructure";
import { SystemRow } from "./SystemRow";
import { afterWords } from "../helpers";

export function SystemsCard() {
  const { sim } = useSimulateView();
  const n = sim.systems.length;
  const proposed = sim.proposed.filter((p) => p.objects.length > 0);
  const canonical = (sim.canonical ?? 0) + 1;
  return (
    <Card>
      <CardHeader>
        <CardTitle>How it works today, and {afterWords(sim)}</CardTitle>
        <span className="text-meta text-ink-muted ml-auto">
          {n} {n === 1 ? "system" : "systems"}
        </span>
      </CardHeader>
      <CardBody>
        {n ? (
          <p className="text-ink-muted max-w-[68ch]">
            From run {canonical}, the run that sets the figures. Each line is tied to the decision
            it rests on.
          </p>
        ) : (
          <EmptyState title="No systems were read">
            PROTOLAB reads the systems the change lands in. Connect one in Integrations, then run
            again.
          </EmptyState>
        )}
      </CardBody>
      {n > 0 && (
        <ul className="divide-hairline border-hairline divide-y border-t">
          {sim.systems.map((s) => (
            <SystemRow key={s.id} system={s} />
          ))}
          {proposed.length > 0 && <ProposedStructure proposed={proposed} />}
        </ul>
      )}
    </Card>
  );
}
