"use client";

// The simulation didn't hold: the tab's focus card at 52rem, in place of the
// results, the proposed structure, the trace and Approve. Why, by the API's reason; one row per run in
// words; what Run again does (or who may run it); for an admin, what the checks said; then the footer
// with Run again, the view's primary, confirmed in place, for whoever may run it (`can_rerun`). The API
// decides that it didn't hold (`held`); the web never derives it.
import { useCanEdit } from "@/lib/auth/can";
import { When } from "@/features/requests/components/When";
import { AgentMark } from "@/ui/agent-mark";
import { Card, CardBody, CardFooter, CardHeader, CardTitle } from "@/ui/card";
import { ChevronDown } from "@/ui/icons";
import { useSimulateView } from "../context";
import { footerLine } from "../helpers";
import { checkLines, heldWords, nextWords, runRow } from "../run-failed";
import { HeldRunRow } from "./HeldRunRow";
import { RerunAction } from "./RerunAction";

/** Where focus moves when a run this page started ends this way. */
export const HELD_ID = "simulate-held";

export function HeldCard() {
  const { id, cr, sim, focusDrafting } = useSimulateView();
  const admin = useCanEdit("Settings");
  const checks = admin ? checkLines(sim) : [];
  return (
    <Card variant="focus" id={HELD_ID} tabIndex={-1} className="outline-none">
      <CardHeader>
        <AgentMark agent="PROTOLAB" />
        <CardTitle>The simulation didn&apos;t hold</CardTitle>
      </CardHeader>
      <CardBody>
        <p className="max-w-[62ch]">{heldWords(sim)}</p>
        <ul aria-label="The runs" className="grid">
          {sim.runs.map((r, i) => (
            <HeldRunRow key={i} n={i + 1} model={r.model} row={runRow(sim, i)} />
          ))}
        </ul>
        <p className="bg-surface rounded-md p-3">{nextWords(sim, cr.owner.display_name)}</p>
        {checks.length > 0 && (
          <details className="group/checks">
            <summary className="text-meta text-ink-muted inline-flex min-h-6 cursor-pointer list-none items-center gap-1 font-medium [&::-webkit-details-marker]:hidden">
              <ChevronDown
                aria-hidden="true"
                className="size-3.5 group-open/checks:rotate-180 motion-reduce:transition-none"
              />
              What the checks said
            </summary>
            <ul className="mt-2 grid gap-1">
              {checks.map((line, i) => (
                // Lines may repeat, and the list never reorders.
                <li
                  key={i}
                  className="text-meta bg-surface rounded-md px-3 py-2 font-mono [overflow-wrap:anywhere]"
                >
                  {line}
                </li>
              ))}
            </ul>
          </details>
        )}
      </CardBody>
      <CardFooter>
        <span className="text-meta text-ink-muted">
          {footerLine(sim)} · <When at={sim.at} />
        </span>
        {sim.can_rerun && <RerunAction id={id} results={false} held onAccepted={focusDrafting} />}
      </CardFooter>
    </Card>
  );
}
