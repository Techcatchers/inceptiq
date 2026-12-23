"use client";

// PROTOLAB drafting (the design's drafting state): the focus card with a timer counted up in the
// browser from the simulation's `at` (when it started), what PROTOLAB does, and what it has done so
// far as the API reports it (each run, once a running row lists them). After an accepted Re-run, Keep
// or Remove whose run hasn't started, it says so ("Queued") and times from the acceptance; past 3
// minutes, calmly, with Try again. The count is role="timer", so it's never announced by itself.
// After an action, focus moves to its heading. Once both runs finished and the evaluator scores
// (ADR 0012 §12.15), it says so: both runs done, then "Scoring both runs".
import { useEffect, useRef, useState } from "react";
import { formatTime } from "@/lib/dates";
import { formatElapsed, secondsBetween } from "@/features/requests/run";
import { CHIP_CLASS } from "@/features/requests/components/StatusChip";
import { AgentMark } from "@/ui/agent-mark";
import { Card, CardBody, CardHeader, CardTitle } from "@/ui/card";
import { Button } from "@/ui/button";
import { Clock, LoaderCircle, RotateCcw } from "@/ui/icons";
import { runLabel } from "../helpers";
import type { Queued } from "../hooks";
import { isEvaluating } from "../evaluating";
import type { CrSimulation } from "../schemas";
import { ProgressStep as Step } from "./ProgressStep";

const TICK_MS = 1_000;

function useNow(): number {
  const [now, setNow] = useState(Date.now);
  useEffect(() => {
    const timer = setInterval(() => {
      setNow(Date.now());
    }, TICK_MS);
    return () => {
      clearInterval(timer);
    };
  }, []);
  return now;
}

/** What PROTOLAB has done so far: each run, then the evaluator's step. */
function progress(sim: CrSimulation, scoring: boolean) {
  if (sim.runs.length === 0) return null;
  return (
    <ol className="divide-hairline grid divide-y" aria-label="Progress">
      {sim.runs.map((run, i) => (
        // A run is its position; two may share a code hash.
        <Step key={i} done={run.ok} note={run.ok ? "Ran in the sandbox" : "Didn't finish"}>
          {runLabel(sim, i)}
        </Step>
      ))}
      {sim.runs.length === 2 && (
        <Step done={false} note={scoring ? "Scoring both runs" : "Waits for both runs"}>
          The evaluator scores both runs
        </Step>
      )}
    </ol>
  );
}

export function DraftingCard({
  sim,
  queued,
  onRetry,
  focus,
  onFocused,
}: {
  sim: CrSimulation;
  /** An accepted action whose run hasn't started: timed from when it was accepted. */
  queued: Queued | null;
  /** Wait again, after a stalled queue. */
  onRetry: () => void;
  /** Take focus once shown (after Re-run, Keep or Remove). */
  focus: boolean;
  onFocused: () => void;
}) {
  const now = useNow();
  const heading = useRef<HTMLHeadingElement>(null);
  useEffect(() => {
    if (!focus) return;
    heading.current?.focus();
    onFocused();
  }, [focus, onFocused]);
  const from = queued ? new Date(queued.since).toISOString() : sim.at;
  const scoring = !queued && isEvaluating(sim);
  const start = formatTime(from);
  return (
    <Card variant="focus" aria-busy={!queued?.stalled}>
      <CardHeader>
        <AgentMark agent="PROTOLAB" />
        <CardTitle as="h2">
          <span ref={heading} tabIndex={-1} className="outline-none">
            {scoring ? "PROTOLAB is evaluating which run to pick" : "PROTOLAB is simulating"}
          </span>
        </CardTitle>
        <span className={`${CHIP_CLASS} ml-auto gap-1`} title={`Started ${start}`}>
          <LoaderCircle aria-hidden="true" className="size-3.5 motion-safe:animate-spin" />
          <span role="timer">{formatElapsed(secondsBetween(from, now))}</span>
          <span className="sr-only">, started at {start}</span>
        </span>
      </CardHeader>
      <CardBody>
        <p className="max-w-[68ch]">
          It writes each system&apos;s logic today and after the change as small functions, then
          runs them on the records in the sandbox, on two runs, each on its own model, and an
          evaluator scores both. Usually 2 to 3 minutes; after a kept or removed record, 30 seconds
          or more, since it reuses the code. You can leave; For you tells you when it&apos;s done.
        </p>
        {queued?.stalled ? (
          <div className="bg-surface border-hairline flex flex-wrap items-center gap-x-3 gap-y-2 rounded-md border px-3 py-2">
            <Clock aria-hidden="true" className="text-ink-muted size-4 shrink-0" />
            <p className="min-w-0 flex-1">
              PROTOLAB hasn&apos;t started after 3 minutes. The worker may be busy; the request is
              still queued, and the results below are the last that finished.
            </p>
            <Button variant="secondary" onPress={onRetry}>
              <RotateCcw aria-hidden="true" />
              Try again
            </Button>
          </div>
        ) : queued ? (
          <p className="text-meta text-ink-muted">
            Queued: PROTOLAB starts when the worker picks it up.
          </p>
        ) : (
          progress(sim, scoring)
        )}
      </CardBody>
    </Card>
  );
}
