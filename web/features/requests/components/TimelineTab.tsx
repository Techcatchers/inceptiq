"use client";

// Timeline: the ledger's events, the request's
// stages and its agent steps in one list, newest first; the latest five events and stages, the rest
// behind Show more. Everyone sees the steps and where the time went; an admin also sees each step's
// estimated cost and opens it to its models and calls (the API sends costs null to anyone else).
// One meta line under "Events" totals it, and the footer says what model work counts.
import { Card, CardHeader, CardTitle } from "@/ui/card";
import { useTimeline, useTimelineSteps } from "../hooks";
import { timelineRows } from "../timeline-rows";
import { TabError } from "./TabError";
import { TabIntro } from "./TabIntro";
import { TimelineCard } from "./TimelineCard";
import { TimelineSkeleton } from "./TimelineTab.skeleton";

const empty = (
  <>
    <TabIntro>Newest first</TabIntro>
    <Card>
      <CardHeader className="pb-card-y grid gap-1.5">
        <CardTitle>Events</CardTitle>
        <p className="text-meta text-ink-muted">Nothing has happened on this request yet.</p>
      </CardHeader>
    </Card>
  </>
);

export function TimelineTab({ id, owner = null }: { id: string; owner?: string | null }) {
  const timeline = useTimeline(id);
  const steps = useTimelineSteps(id);
  if (timeline.isPending || steps.isPending) return <TimelineSkeleton />;
  // One error for both: the steps carry the stages, so the events alone would read wrong.
  if (timeline.isError || steps.isError) {
    return (
      <TabError
        what="The timeline"
        error={timeline.error ?? steps.error}
        onRetry={() => {
          void timeline.refetch();
          void steps.refetch();
        }}
      />
    );
  }
  const rows = timelineRows(timeline.data, steps.data);
  if (rows.length === 0) return empty;
  return <TimelineCard id={id} data={steps.data} rows={rows} owner={owner} />;
}
