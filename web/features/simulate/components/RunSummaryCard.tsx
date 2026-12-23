"use client";

// The run summary (DESIGN.md: the Simulate tab's focus card): "PROTOLAB ran 3 times · results agree
// on N of M scenarios", the run chips, the agreement tally, a signed contract's cases in a line of
// their own (ADR 0015 §4), the structure line when the runs disagree on the proposed structure,
// LOGIQ's question or the runs that didn't run everywhere, where the records came from, then the
// footer. Re-run is the stage's, at the top of the page. After a failed run it's chipped
// "Stale · 3 hours ago"; while PROTOLAB runs again it steps back from focus. A two-run row
// heads it "Two runs · agree on 18 of 21 results · 1 close call, asked" with its
// Runs and Results facts (PairRunFacts) in place of the chips and tally.
import { formatExact, formatRelative } from "@/lib/dates";
import { AgentMark } from "@/ui/agent-mark";
import { AgreementMark } from "@/ui/agreement-mark";
import { Card, CardBody, CardFooter, CardHeader, CardTitle } from "@/ui/card";
import { Ban } from "@/ui/icons";
import { useSimulateView } from "../context";
import { failureWords, footerLine, headline, tallyItems } from "../helpers";
import { isTwoRun, twoHeadline } from "../two-runs";
import { InheritedSummary } from "./InheritedSummary";
import { PairRunFacts } from "./PairRunFacts";
import { ProvenanceLine } from "./ProvenanceLine";
import { QuestionPointer } from "./QuestionPointer";
import { RunChips } from "./RunChips";
import { StaleChip } from "./StaleChip";

/** The heading focus moves to when a run this page started finishes. */
export const SUMMARY_ID = "simulate-summary";

export function RunSummaryCard() {
  const { id, sim, stale, running } = useSimulateView();
  const split = sim.systems.filter((s) => s.structure === "disagree");
  const two = isTwoRun(sim);
  // A close call's question is in the tally; the guess check's still get the pointer.
  const calls = new Set(sim.picks.flatMap((p) => (p.question ? [p.question.label] : [])));
  const asked = sim.asked.filter((l) => !calls.has(l));
  const failed = two ? [] : sim.runs.flatMap((r, i) => (r.ok ? [] : [{ r, n: i + 1 }]));
  return (
    <Card variant={running ? "default" : "focus"}>
      <CardHeader>
        <AgentMark agent="PROTOLAB" />
        <CardTitle id={SUMMARY_ID} tabIndex={-1}>
          {two ? twoHeadline(sim) : headline(sim)}
          {two && stale && (
            <span className="text-ink-muted font-normal"> · from the last finished run</span>
          )}
        </CardTitle>
        {stale && <StaleChip at={sim.at} />}
      </CardHeader>
      <CardBody>
        {two ? (
          <PairRunFacts />
        ) : (
          <>
            <RunChips sim={sim} />
            <ul aria-label="Agreement" className="flex flex-wrap gap-x-4 gap-y-1">
              {tallyItems(sim).map((t) => (
                <li key={t.agreement}>
                  <AgreementMark agreement={t.agreement}>{t.label}</AgreementMark>
                </li>
              ))}
            </ul>
          </>
        )}
        <InheritedSummary />
        {split.map((s) => (
          <AgreementMark key={s.id} agreement="disagree" why={s.structure_reason ?? undefined}>
            Proposed structure in {s.label}: the runs disagree
          </AgreementMark>
        ))}
        {asked.length > 0 && <QuestionPointer id={id} asked={asked} />}
        {failed.length > 0 && (
          <ul aria-label="Findings" className="grid gap-2">
            {failed.map(({ r, n }) => (
              <li
                key={n}
                className="bg-surface border-hairline flex items-start gap-2 rounded-md border px-3 py-2"
              >
                <Ban aria-hidden="true" className="text-warning mt-0.5 size-4 shrink-0" />
                <p className="min-w-0">
                  <strong className="font-semibold">
                    Run {n} didn&apos;t run everywhere: {failureWords(r.failures)}.
                  </strong>{" "}
                  Where it didn&apos;t run, the figures count the runs that finished.
                </p>
              </li>
            ))}
          </ul>
        )}
        {!two && <ProvenanceLine sim={sim} />}
      </CardBody>
      <CardFooter>
        <span className="text-meta text-ink-muted max-w-[60ch]">
          {footerLine(sim)} ·{" "}
          <time dateTime={sim.at} title={formatExact(sim.at)}>
            {formatRelative(sim.at)}
          </time>
          {two
            ? " · every figure is from running the code"
            : ". Every figure is from running the code; no model states a number."}
        </span>
      </CardFooter>
    </Card>
  );
}
