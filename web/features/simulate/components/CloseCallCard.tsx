"use client";

// One open close call, in the Close calls section: the system
// (h4) and "Close call · asked as D3"; the question LOGIQ asked, in 500, with how far apart the runs
// are; the two readings; then what follows the provisional run until it's answered, and Answer D3,
// which goes to the CR's For you question. No run is picked here.
import { AgreementMark } from "@/ui/agreement-mark";
import { ButtonLink } from "@/ui/button";
import { Card, CardFooter } from "@/ui/card";
import { Code, Database, Layers, type LucideIcon } from "@/ui/icons";
import { useSimulateView } from "../context";
import type { Pick } from "../pick-schemas";
import type { System } from "../schemas";
import { answerHref, cellsFor, closeCallId, scoreLine, shownRun } from "../two-runs";
import { Readings } from "./Readings";

const ICONS: Record<System["kind"], LucideIcon> = {
  code: Code,
  planning: Layers,
  database: Database,
};

export function CloseCallCard({ system, pick }: { system: System; pick: Pick }) {
  const { id, sim } = useSimulateView();
  const Icon = ICONS[system.kind];
  const label = pick.question?.label;
  const n = cellsFor(sim, system.id).filter((c) => c.two === "close_call").length;
  const cases = `${String(n)} ${n === 1 ? "case" : "cases"}`;
  const score = scoreLine(pick);
  const apart = score
    ? `The runs differ on ${cases} and scored ${score}: too close to choose.`
    : `The runs differ on ${cases}, and there are no scores to choose by.`;
  const heading = closeCallId(system.id);
  return (
    <article aria-labelledby={heading}>
      <Card>
        <div className="px-card-x pt-card-y grid gap-3 pb-4">
          <div className="flex flex-wrap items-center gap-x-3 gap-y-2">
            <Icon aria-hidden="true" className="text-ink-muted size-4 shrink-0" />
            <h4 id={heading} tabIndex={-1} className="scroll-mt-19 font-semibold outline-none">
              {system.label}
            </h4>
            <span className="ml-auto">
              <AgreementMark agreement="close_call">
                {label ? `Close call · asked as ${label}` : "Close call"}
              </AgreementMark>
            </span>
          </div>
          <p>
            {pick.question && <span className="font-medium">{pick.question.text} </span>}
            <span className="text-meta text-ink-muted">{apart}</span>
          </p>
          <Readings sim={sim} pick={pick} />
        </div>
        <CardFooter>
          <span className="text-meta text-ink-muted max-w-[60ch]">
            Until {label ?? "it's answered"}
            {label ? " is answered" : ""}, the flow, the trace and the change follow Run{" "}
            {shownRun(pick)}.
          </span>
          {label && (
            <ButtonLink variant="secondary" href={answerHref(id, pick.question)}>
              Answer {label}
            </ButtonLink>
          )}
        </CardFooter>
      </Card>
    </article>
  );
}
