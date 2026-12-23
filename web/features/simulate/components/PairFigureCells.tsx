"use client";

// A scenario's (or a tried record's) Today, After and Runs cells on a two-run row:
// After is the picked run's figure, one for every system unless they
// differ; a close-call cell adds both runs' figures for each output the API says differs ("Run 1 OCI
// −$468,300.00 · Run 2 OCI −$420,000.00").
// Runs is the scenario's worst mark: agree, "Runs differ · Run 2 picked" with Show Run 1's figure
// (aria-expanded), "Close call" with what it's about, or one run. While the evaluator scores (§12.15)
// a cell the runs differ on shows both runs' figures and no single After, "The evaluator is
// choosing"; figures both runs agree on stay final. Every figure is the API's.
import { ExactValue } from "@/ui/exact-value";
import { Td } from "@/ui/table";
import { useSimulateView } from "../context";
import { choosing, provisionalAgree } from "../evaluating";
import { cellsOf, figures } from "../helpers";
import type { Cell } from "../schemas";
import { labelOf, runFigures, worstMark } from "../two-runs";
import { FigureList } from "./FigureList";
import { ProvisionalNote } from "./ProvisionalNote";
import { RunsMark } from "./RunsMark";

export function PairFigureCells({ cells, scenario }: { cells: Cell[]; scenario: string }) {
  const { sim } = useSimulateView();
  const f = figures(sim, cells, scenario);
  const mine = cellsOf(sim, cells, scenario);
  const open = mine.filter((c) => choosing(sim, c));
  // While the evaluator scores, After is only what both runs agree on.
  const after = open.length
    ? figures(
        sim,
        cells.filter((c) => !open.includes(c)),
        scenario,
      )
    : f;
  const calls = open.length ? open : mine.filter((c) => c.two === "close_call");
  // A near-agreement (§12.15) marks the row whatever its worst cell is: agree ranks lowest, so in a
  // scenario with another system an exact agree or a single cell could win the Runs cell.
  const near = mine.filter((c) => provisionalAgree(sim, c));
  const worst = worstMark(mine);
  const runs = !open.length && near[0] ? near[0] : worst;
  return (
    <>
      <Td label="Today" num>
        <FigureList shown={f.today} className="font-medium" />
      </Td>
      <Td label="After" num>
        <FigureList shown={after.after} />
        {after.unchanged && !open.length && (
          <span className="text-meta text-ink-muted block">unchanged</span>
        )}
        {near.map((c) => (
          // Its figure is the shown run's; the other run's is within tolerance, so it may change.
          <span key={c.system} className="text-meta text-ink-muted mt-1 flex justify-end gap-1.5">
            {mine.length > 1 && labelOf(sim, c.system)}
            <ProvisionalNote short />
          </span>
        ))}
        {calls.map((c) => (
          // Its own line, wrapping inside the cell: never one long line past the card.
          <span
            key={c.system}
            className="text-meta text-ink-muted mt-1 block wrap-anywhere whitespace-normal"
          >
            {mine.length > 1 && <span className="block">{labelOf(sim, c.system)}</span>}
            {/* One line per output the API says differs; "Run 1" stays with its figure. */}
            {runFigures(sim, c, 1).map((one, i) => {
              const two = runFigures(sim, c, 2)[i];
              return (
                <span key={one.output} className="block">
                  {one.label}: Run&nbsp;1&nbsp;
                  <ExactValue text={one.text} exact={one.exact} /> · Run&nbsp;2&nbsp;
                  <ExactValue text={two?.text ?? ""} exact={two?.exact} />
                </span>
              );
            })}
          </span>
        ))}
      </Td>
      <Td label="Runs">{runs && <RunsMark sim={sim} cell={runs} />}</Td>
    </>
  );
}
