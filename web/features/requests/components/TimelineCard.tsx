"use client";

// The Timeline's card: "Events", the totals line, the rows, Show more and
// the footer that says what model work counts.
import { useState, type ReactNode } from "react";
import { formatRelative } from "@/lib/dates";
import { formatMicroUsd } from "@/lib/numbers";
import { Button } from "@/ui/button";
import { Card, CardFooter, CardHeader, CardTitle } from "@/ui/card";
import { Info } from "@/ui/icons";
import type { TimelineSteps } from "../steps";
import { splitLatest, type TimelineRow } from "../timeline-rows";
import { Duration } from "./Duration";
import { TabIntro } from "./TabIntro";
import { TimelineContext } from "./timeline-context";
import { TimelineItem } from "./TimelineItem";

const LATEST = 5;

/** "Open for 8 h 29 min · Model work 26 min 41 s · Waiting on people 8 h 2 min · Est. model cost
 * $4.46 at list prices" (the cost for admins only); "Took" once the clock stopped (`closed_at`).
 * One figure a line in a narrow card. */
function totals(data: TimelineSteps) {
  const { totals, note } = data;
  const items: [string, ReactNode][] = [
    [totals.closed_at ? "Took" : "Open for", <Duration key="e" seconds={totals.elapsed_seconds} />],
    ["Model work", <Duration key="m" seconds={totals.model_seconds} />],
    ["Waiting on people", <Duration key="w" seconds={totals.waiting_seconds} />],
  ];
  if (totals.microusd !== null)
    items.push([
      note ? "Est. model cost" : "Model cost",
      <>
        {formatMicroUsd(totals.microusd)}
        {note && <span className="text-ink-muted font-normal"> at list prices</span>}
      </>,
    ]);
  return (
    <dl className="text-meta text-ink-muted flex flex-wrap leading-relaxed @max-[34rem]:grid">
      {items.map(([term, value]) => (
        <div
          key={term}
          className="inline-flex gap-1 whitespace-nowrap [&+&]:before:mx-1.75 [&+&]:before:content-['·'] @max-[34rem]:[&+&]:before:content-none"
        >
          <dt>{term}</dt>
          <dd className="text-ink font-medium tabular-nums">{value}</dd>
        </div>
      ))}
    </dl>
  );
}

/** Each row with its relative time, shown only where it changes from the row above. */
function withTimes(rows: TimelineRow[], now: Date) {
  let prev: string | null = null;
  return rows.map((row) => {
    const relative = formatRelative(row.at, now);
    const showTime = relative !== prev;
    prev = relative;
    return { row, relative, showTime };
  });
}

function footer(data: TimelineSteps) {
  const untimed = data.steps.some((s) => !s.timed);
  return (
    <CardFooter className="flex-nowrap items-start justify-start gap-2">
      <Info aria-hidden="true" className="text-ink-muted mt-0.5 size-3.5 shrink-0" />
      <p className="text-meta text-ink-muted max-w-[72ch] text-pretty">
        Model work counts the time any model was answering, so calls side by side count once. The
        other <Duration seconds={data.totals.other_seconds} /> was INCEPTIQ&apos;s own work between
        calls: code checks, the sandbox and the queue.
        {untimed &&
          " Steps whose calls weren't timed one by one count their whole time as model work."}
      </p>
    </CardFooter>
  );
}

export function TimelineCard({
  id,
  data,
  rows,
  owner,
}: {
  id: string;
  data: TimelineSteps;
  rows: TimelineRow[];
  owner: string | null;
}) {
  const [all, setAll] = useState(false);
  const now = new Date();
  const { latest, earlierEvents } = splitLatest(rows, LATEST);
  const timed = withTimes(rows, now);
  const shown = all ? timed : timed.slice(0, latest.length);
  return (
    <TimelineContext value={{ cr: id, now: now.getTime(), closedAt: data.totals.closed_at }}>
      <TabIntro>Newest first</TabIntro>
      <Card className="@container">
        <CardHeader className="grid gap-1.5 pb-3">
          <CardTitle>Events</CardTitle>
          {totals(data)}
        </CardHeader>
        <ol aria-label="Events, newest first" className="border-hairline border-t">
          {shown.map((t, i) => (
            <TimelineItem
              key={t.row.key}
              {...t}
              estimate={data.note !== null}
              owner={owner}
              // The first row Show more revealed takes focus, so the keyboard carries on from there.
              ref={all && i === latest.length ? (el) => el?.focus() : undefined}
            />
          ))}
        </ol>
        {!all && earlierEvents > 0 && (
          <div className="border-hairline pr-card-x border-t py-1.5 pl-[calc(var(--spacing-card-x)+9rem)] @max-[34rem]:pl-[calc(var(--spacing-card-x)+1.625rem)]">
            <Button
              variant="ghost"
              onPress={() => {
                setAll(true);
              }}
            >
              {`Show ${String(earlierEvents)} earlier ${earlierEvents === 1 ? "event" : "events"}`}
            </Button>
          </div>
        )}
        {data.steps.length > 0 && footer(data)}
      </Card>
    </TimelineContext>
  );
}
