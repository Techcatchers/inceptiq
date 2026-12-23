"use client";

// Left out of the contract (DESIGN.md, 15 Nov): a scenario the runs split on, with its reason and each
// run's figure, from the pinned simulation. It never blocks signing, and conformance doesn't check it.
import { Card, CardBody, CardFooter, CardHeader, CardTitle } from "@/ui/card";
import { Split } from "@/ui/icons";
import { useContractView, useFocusTarget } from "../context";
import { apart } from "@/lib/numbers";
import { ExactValue } from "@/ui/exact-value";
import { outputFigure, outputNames, scenarioTitle } from "../helpers";
import type { CrSimulation } from "../schemas";

export const LEFT_OUT = "left-out";

/** Each run's to-be figures for a scenario: the run that breaks ties, then the dissent. */
function runFigures(sim: CrSimulation | undefined, scenario: string) {
  const cell = sim?.cells.find((c) => c.scenario === scenario && c.dissent?.length);
  if (!sim || !cell) return [];
  const first = { run: (sim.canonical ?? 0) + 1, to_be: cell.to_be };
  return [first, ...(cell.dissent ?? []).map((d) => ({ run: d.run, to_be: d.to_be }))];
}

/** Each run's figures, compared: an output two runs round alike while they differ reads exact. */
function runList(
  { contract, sim }: ReturnType<typeof useContractView>,
  scenario: string,
  names: string[],
) {
  const runs = runFigures(sim, scenario);
  const byOutput = names.map((name) =>
    apart(
      runs.map((r) =>
        r.to_be && name in r.to_be ? outputFigure(name, r.to_be, sim, contract) : { text: "–" },
      ),
    ),
  );
  return (
    <ul className="divide-hairline grid divide-y">
      {runs.map((r, i) => (
        <li key={r.run} className="flex flex-wrap justify-between gap-x-4 py-2">
          <strong className="font-semibold">Run {r.run}</strong>
          <span className="min-w-0 [overflow-wrap:anywhere] tabular-nums">
            {byOutput.map((figures, j) => (
              <span key={names[j]}>
                {j > 0 && " · "}
                <ExactValue {...(figures[i] ?? { text: "–" })} />
              </span>
            ))}
          </span>
        </li>
      ))}
    </ul>
  );
}

export function LeftOutCard() {
  const view = useContractView();
  const { contract, sim } = view;
  useFocusTarget(LEFT_OUT);
  const names = outputNames(contract, sim);
  const n = contract.excluded.length;
  return (
    <Card
      id={LEFT_OUT}
      tabIndex={-1}
      className="focus-visible:outline-accent outline-none focus-visible:outline-2 focus-visible:outline-offset-2"
    >
      <CardHeader>
        <Split aria-hidden="true" className="text-warning size-5 shrink-0" />
        <CardTitle>Left out of the contract</CardTitle>
        <span className="text-meta text-ink-muted ml-auto">
          {n} {n === 1 ? "scenario" : "scenarios"}
        </span>
      </CardHeader>
      <CardBody>
        {contract.excluded.map((x) => (
          <div key={x.scenario} className="grid gap-2">
            <p className="font-semibold">{scenarioTitle(x.scenario, sim)}</p>
            <p className="max-w-[72ch]">{x.reason}</p>
            {runList(view, x.scenario, names)}
          </div>
        ))}
      </CardBody>
      <CardFooter>
        <span className="text-meta text-ink-muted max-w-[72ch]">
          Left out with its reason. It doesn&apos;t block signing, and conformance doesn&apos;t
          check it. To settle it, raise a request for it, or ask LOGIQ in Conversation.
        </span>
      </CardFooter>
    </Card>
  );
}
