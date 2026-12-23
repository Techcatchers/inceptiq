"use client";

// Combined's Scenarios card: untitled, since its section names it. The
// union both runs wrote (kept records too), each row run through both programs; a footer line counts
// the coverage duplicates held out of Combined, linking to Evaluation's coverage. A signed contract's
// cases keep their own card.
import { Card, CardBody, CardFooter } from "@/ui/card";
import { EmptyState } from "@/ui/empty-state";
import { TextLink } from "@/ui/link";
import { Table, TBody, Th, THead } from "@/ui/table";
import { useSimulateView } from "../context";
import type { Scenario } from "../schemas";
import { afterLabel, afterWords, changes } from "../helpers";
import { sectionId } from "../two-runs";
import { useUrlState } from "../useUrlState";
import { ScenarioRow } from "./ScenarioRow";

/** Scenario, Record, Today, After, Runs: one fixed grid for every row, inside the 72rem card. Today
 * is wide enough for a seven-digit figure at 880 (CR-1063): it lists every output, as After does. */
const COLS = ["24%", "16%", "18%", "24%", "18%"] as const;

export function CombinedScenarios({ shown }: { shown: Scenario[] }) {
  const { sim } = useSimulateView();
  const url = useUrlState();
  const held = sim.scenarios.filter((s) => s.by !== "inherited" && !s.in_combined).length;
  const evaluation = new URLSearchParams(url.params);
  evaluation.set("view", "evaluation");
  if (!shown.length)
    return (
      <Card>
        <CardBody className="pt-card-y">
          <EmptyState title="No scenarios in this run">
            PROTOLAB writes or reads the records the change needs. None came back this time; run it
            again, or add your own record below.
          </EmptyState>
        </CardBody>
      </Card>
    );
  // What the change moves comes first, so nobody reads a list of unchanged cases as "no effect".
  const moved = (s: Scenario) => changes(sim, sim.cells, s.id);
  const ordered = [...shown].sort((a, b) => Number(moved(b)) - Number(moved(a)));
  const none = !ordered.some(moved);
  return (
    <Card>
      {none && (
        <CardBody className="pt-card-y">
          <p className="text-meta text-ink-muted">
            No scenario&apos;s figures change: {afterWords(sim)}, every case gives today&apos;s
            outputs.
          </p>
        </CardBody>
      )}
      <Table caption="Scenarios, with today and after and whether the runs agree" cols={COLS}>
        <THead>
          <Th>Scenario</Th>
          <Th>Record</Th>
          <Th num>Today</Th>
          <Th num>{afterLabel(sim)}</Th>
          <Th>Runs</Th>
        </THead>
        <TBody>
          {ordered.map((s) => (
            <ScenarioRow key={s.id} scenario={s} />
          ))}
        </TBody>
      </Table>
      {held > 0 && (
        <CardFooter>
          <span className="text-meta text-ink-muted">
            {held === 1 ? "One more case" : `${String(held)} more cases`} repeated another on every
            field, with the same results, so {held === 1 ? "it's" : "they're"} shown only in{" "}
            {/* Evaluation opens once the evaluator's results are in (§12.15). */}
            {sim.phase === "evaluating" ? (
              "Evaluation, once the evaluator finishes"
            ) : (
              <TextLink href={`?${evaluation.toString()}#${sectionId("coverage")}`}>
                Evaluation
              </TextLink>
            )}
            .
          </span>
        </CardFooter>
      )}
    </Card>
  );
}
