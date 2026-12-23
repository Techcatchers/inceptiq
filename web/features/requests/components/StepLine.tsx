"use client";

// One agent step on the Timeline, for everyone: "PROTOLAB simulated · 13 min
// 24 s", with "· est. $2.42" for an admin, whose line is the button that opens the step's models and
// calls. A failed step says why, what failed and what to do, with a warning icon in ink text; a
// step that went on says so quietly. A running simulation, whose calls are recorded only when it
// finishes, has nothing to open.
import { useContext } from "react";
import { formatMicroUsd } from "@/lib/numbers";
import { LoaderCircle, TriangleAlert } from "@/ui/icons";
import { ShowMore } from "@/ui/show-more";
import { callsPending, failed, stepLabel, stepNote, stopWords, type TimelineStep } from "../steps";
import { Duration } from "./Duration";
import { StepDetail } from "./StepDetail";
import { TimelineContext } from "./timeline-context";

type Props = {
  step: TimelineStep;
  estimate: boolean;
  owner: string | null;
  stoppedBy: string | null;
};

function line(step: TimelineStep, opts: { estimate: boolean; now: number }) {
  const { estimate, now } = opts;
  const running = step.outcome === null;
  // While it runs the API sends no seconds: count them from its start, on the tab's clock.
  const seconds = step.seconds ?? (now - new Date(step.at).getTime()) / 1000;
  const cost = step.total_microusd;
  return (
    <span className="text-left">
      <span data-label>
        {running && (
          <LoaderCircle
            aria-hidden="true"
            className="text-ink-muted mr-1.5 inline size-3.5 -translate-y-px motion-safe:animate-spin"
          />
        )}
        {stepLabel(step)}
      </span>{" "}
      <span className="text-ink-muted tabular-nums @max-[34rem]:block">
        <span className="@max-[34rem]:hidden">·</span>{" "}
        <span className="whitespace-nowrap">
          <Duration seconds={seconds} />
          {running && " so far"}
        </span>
        {cost !== null && !callsPending(step) && (
          <>
            {" · "}
            <span className="whitespace-nowrap">
              {estimate && "est. "}
              {formatMicroUsd(cost)}
            </span>
          </>
        )}
      </span>
    </span>
  );
}

function noteOf({ step, owner, stoppedBy }: Props) {
  if (failed(step)) {
    const admin = step.total_microusd !== null;
    return (
      <p className="text-meta text-ink flex max-w-[66ch] items-start gap-1.5 text-pretty">
        <TriangleAlert aria-hidden="true" className="text-warning mt-0.5 size-3.5 shrink-0" />
        <span>{stopWords(step, { admin, owner, stoppedBy })}</span>
      </p>
    );
  }
  const note = stepNote(step);
  return note && <p className="text-meta text-ink-muted max-w-[66ch] text-pretty">{note}</p>;
}

export function StepLine(props: Props) {
  const { step, estimate } = props;
  const { now } = useContext(TimelineContext);
  const note = noteOf(props);
  // Costs and the calls are an admin's (the API sends them null to anyone else).
  if (step.total_microusd === null || step.models === null || callsPending(step))
    return (
      <div className="grid gap-0.5">
        <p>{line(step, { estimate, now })}</p>
        {note}
      </div>
    );
  return (
    <ShowMore
      quiet
      heading={false}
      className="gap-0.5"
      note={note}
      label={line(step, { estimate, now })}
    >
      <StepDetail step={step} estimate={estimate} />
    </ShowMore>
  );
}
