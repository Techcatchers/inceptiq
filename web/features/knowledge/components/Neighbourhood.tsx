"use client";

// The Neighbourhood (DESIGN.md, Neighbourhood graph; ADR 0017 §9) on ui/flow-canvas: one hop round
// the entry, what links in on the left, the entry in the middle, what it links to on the right, 6 a
// side and then "N more". Solid edges resolved, dashed matched by name only, said in the legend and on
// each node in words. The SVG is aria-hidden; every node is a link with a full sentence, in to out.
// Under a 40rem card it stacks as lists and the legend hides with the edges.
import { useId } from "react";
import { messageOf } from "@/lib/api/client";
import { Card, CardHeader, CardTitle } from "@/ui/card";
import { ErrorAlert } from "@/ui/error-alert";
import { FlowCanvas } from "@/ui/flow-canvas";
import { Skeleton } from "@/ui/skeleton";
import { neighbourhood } from "../neighbourhood";
import { useKbNeighbours } from "../hooks";
import type { KbNode } from "../schemas";
import { NeighbourhoodLegend } from "./NeighbourhoodLegend";

export function Neighbourhood({ projectId, entry }: { projectId: string; entry: KbNode }) {
  const id = useId();
  const query = useKbNeighbours(projectId, entry.id);
  const graph = query.data ? neighbourhood(entry, query.data.groups) : null;
  return (
    <section aria-labelledby={`${id}-h`} aria-busy={query.isPending || undefined}>
      <Card className="overflow-hidden">
        <CardHeader className="pb-card-y justify-between">
          <CardTitle id={`${id}-h`}>Neighbourhood</CardTitle>
          <p className="text-meta text-ink-muted">
            Direct links only · up to 6 a side · choose one to open it
          </p>
        </CardHeader>
        {query.isPending && (
          <div aria-hidden="true" className="border-hairline bg-surface border-t p-6">
            <Skeleton className="h-48 w-full rounded-md" />
          </div>
        )}
        {query.isError && (
          <div className="border-hairline px-card-x border-t py-4">
            <ErrorAlert
              title="The links didn't load"
              message={messageOf(query.error)}
              onRetry={() => void query.refetch()}
            />
          </div>
        )}
        {graph?.empty && (
          <p className="border-hairline px-card-x text-ink-muted border-t py-4">
            No links in or out.
          </p>
        )}
        {graph && !graph.empty && (
          <>
            <FlowCanvas
              id={id}
              label={`Links in and out of ${entry.name}`}
              nodes={graph.nodes}
              drawn={graph.edges}
              className="border-hairline border-t"
            />
            <NeighbourhoodLegend heuristic={graph.heuristic} />
          </>
        )}
      </Card>
    </section>
  );
}
