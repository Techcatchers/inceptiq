"use client";

// One inherited case (the change-this design, screen 13): "I-07 · <title>" at 500 over
// "Was S7 in CR-1042 v2", what was signed, what this change gives (underlined when it changed), and
// code's result. A left-out case is a surface row: its signed ID and why it couldn't run, across the
// figure and result columns (InheritedLeftOutRow). Figures are the API's, formatted; the result is
// code's.
import { Td, Tr } from "@/ui/table";
import { useSimulateView } from "../context";
import { apartColumns, figures } from "../helpers";
import { signedFigures, wasIn, type InheritedScenario } from "../inherited";
import { FigureList } from "./FigureList";
import { InheritedResult } from "./InheritedResult";

export function InheritedRow({ scenario: s }: { scenario: InheritedScenario }) {
  const { sim } = useSimulateView();
  const { inherited: i } = s;
  const after = figures(sim, sim.cells, s.id);
  // Compared side by side: an output that moved by less than the rounding reads exact in both.
  const [signed = [], now = []] = apartColumns(signedFigures(sim, i.expected), after.after);
  const changed = i.result === "changed";
  return (
    <Tr>
      <Td wide className="min-w-56">
        <span className="block font-medium break-words">
          <span translate="no">{s.id}</span> · {s.title}
        </span>
        <span className="text-meta text-ink-muted block">
          {wasIn(i.signed_id, i.cr, i.version)}
        </span>
      </Td>
      <Td label={`Signed in v${String(i.version)}`} num>
        <FigureList shown={signed} className="" />
      </Td>
      <Td label="After this change" num>
        <FigureList
          shown={now}
          className={changed ? "font-medium underline underline-offset-2" : ""}
        />
        {after.unchanged && !changed && (
          <span className="text-meta text-ink-muted block">unchanged</span>
        )}
      </Td>
      <Td label="Result" wide>
        <InheritedResult inherited={i} />
      </Td>
    </Tr>
  );
}
