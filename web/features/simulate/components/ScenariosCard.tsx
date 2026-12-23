"use client";

// Scenarios (DESIGN.md, Scenarios table): edge to edge, one row per scenario with where its record
// came from, today and after, and how the runs agreed; Show runs opens its detail row (&scenario=S7).
// The request's own scenarios only: a signed contract's cases have their own card (InheritedCard).
import { mixLine } from "@/features/contract/helpers";
import { Card, CardBody, CardHeader, CardTitle } from "@/ui/card";
import { EmptyState } from "@/ui/empty-state";
import { Table, TBody, Th, THead } from "@/ui/table";
import { useSimulateView } from "../context";
import { afterLabel, afterWords, changes } from "../helpers";
import { ownScenarios } from "../inherited";
import { ScenarioRow } from "./ScenarioRow";

export function ScenariosCard() {
  const { sim: all } = useSimulateView();
  const sim = { ...all, scenarios: ownScenarios(all) };
  const n = sim.scenarios.length;
  const canonical = (sim.canonical ?? 0) + 1;
  const k = sim.runs.length;
  // What the change moves comes first; a run where nothing moves says so (CR-1062, 23 Nov).
  const moved = (id: string) => changes(sim, sim.cells, id);
  const ordered = [...sim.scenarios].sort((a, b) => Number(moved(b.id)) - Number(moved(a.id)));
  const none = n > 0 && !ordered.some((s) => moved(s.id));
  return (
    <Card>
      <CardHeader>
        <CardTitle>Scenarios</CardTitle>
        {n > 0 && (
          <span className="text-meta text-ink-muted ml-auto">
            {n} {n === 1 ? "record" : "records"} · {mixLine(sim)}
          </span>
        )}
      </CardHeader>
      <CardBody>
        {n ? (
          <p className="text-ink-muted max-w-[68ch]">
            Each scenario is one record run through every system&apos;s code. Today → after comes
            from run {canonical}; the last column says whether the {k} runs agree.
            {none &&
              ` No scenario's figures change: ${afterWords(all)}, every case gives today's outputs.`}
          </p>
        ) : (
          <EmptyState title="No scenarios in this run">
            PROTOLAB writes or reads the records the change needs. None came back this time; run it
            again, or add your own record below.
          </EmptyState>
        )}
      </CardBody>
      {n > 0 && (
        <Table
          caption="Scenarios, with today and after and how the runs agree"
          className="border-hairline border-t"
        >
          <THead>
            <Th>Scenario</Th>
            <Th>Record</Th>
            <Th num>Today</Th>
            <Th num>{afterLabel(all)}</Th>
            <Th>Runs</Th>
          </THead>
          <TBody>
            {ordered.map((s) => (
              <ScenarioRow key={s.id} scenario={s} />
            ))}
          </TBody>
        </Table>
      )}
    </Card>
  );
}
