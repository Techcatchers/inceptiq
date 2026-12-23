"use client";

// An admin's open step: each call on the step's own clock, as a bar from
// its start to its end across the step's window. Each name opens what the call was given and what
// it returned. Only drawn when every call was timed (`drawable`).
import { useContext, useState } from "react";
import { callName, stepLabel, type TimelineStep } from "../steps";
import { CallDialog } from "./CallDialog";
import { CallRow, type Placed } from "./CallRow";
import { TimelineContext } from "./timeline-context";

const time = (iso: string) => new Date(iso).getTime();

export function CallsList({ step }: { step: TimelineStep }) {
  const { now } = useContext(TimelineContext);
  // The last call opened stays while its dialog closes, so focus returns to its name.
  const [shown, setShown] = useState<Placed | null>(null);
  const [isOpen, setIsOpen] = useState(false);
  const calls = (step.models ?? [])
    .flatMap((m) => m.calls_detail.map((c) => ({ ...c, alias: m.alias })))
    .sort((a, b) => time(a.started_at) - time(b.started_at))
    .map((c, i) => ({ ...c, name: callName(c, i + 1) }));
  const window: [number, number] = [time(step.at), step.ended_at ? time(step.ended_at) : now];
  return (
    <div className="grid gap-1">
      <h3 className="text-meta text-ink-muted font-medium">Calls, on the step&apos;s own clock</h3>
      <ol aria-label={`Calls for ${stepLabel(step)}`} className="grid gap-1">
        {calls.map((c) => (
          <CallRow
            key={c.id}
            call={c}
            window={window}
            onOpen={() => {
              setShown(c);
              setIsOpen(true);
            }}
          />
        ))}
      </ol>
      {shown && (
        <CallDialog
          run={shown.id}
          title={`${shown.name}, ${shown.alias}`}
          isOpen={isOpen}
          onOpenChange={setIsOpen}
        />
      )}
    </div>
  );
}
