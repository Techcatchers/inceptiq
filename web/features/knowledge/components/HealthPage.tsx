"use client";

// One source's health (ADR 0017 §3; DESIGN.md, Knowledge base's health page): the title with its
// status and Sync now, who connected it and what's in scope, the fact strip, the warning banner, the
// resources (problems first), Index checks, and Stale entries with Purge. What's shown is as of each
// read; Sync now is the live check, and the page follows the reads while any runs.
import { useEffect, useRef, useState } from "react";
import { connectionHref, personName, pluginName } from "@/features/integrations/helpers";
import { usePeople } from "@/features/profile/hooks";
import { EmptyState } from "@/ui/empty-state";
import { TextLink } from "@/ui/link";
import { Page, PageHeader } from "@/ui/page";
import { StatusLabel } from "@/ui/status-label";
import { sourceStatus } from "../health";
import { kbHref, plural } from "../helpers";
import { useKbSources } from "../hooks";
import type { PurgeOut } from "../schemas";
import { Crumbs } from "./Crumbs";
import { HealthActions } from "./HealthActions";
import { HealthBanner } from "./HealthBanner";
import { HealthPageSkeleton } from "./HealthPage.skeleton";
import { HealthStrip } from "./HealthStrip";
import { IndexChecks } from "./IndexChecks";
import { QueryFailed } from "./QueryFailed";
import { SourceResources } from "./SourceResources";
import { StaleEntries } from "./StaleEntries";

const purged = (out: PurgeOut) =>
  `Purged ${plural(out.nodes, "entry", "entries")} from ${out.objects.join(", ") || "nothing stale"} just now`;

export function HealthPage({
  projectId,
  connectionId,
}: {
  projectId: string;
  connectionId: string;
}) {
  const query = useKbSources(projectId);
  const people = usePeople().data ?? [];
  const title = useRef<HTMLHeadingElement>(null);
  const [said, setSaid] = useState("");
  const source = query.data?.sources.find((s) => s.connection.id === connectionId);
  const found = Boolean(source);
  useEffect(() => {
    if (found) title.current?.focus();
  }, [found]);
  if (query.isPending)
    return (
      <Page width="flow" busy>
        <HealthPageSkeleton />
      </Page>
    );
  if (query.isError || !source)
    return (
      <Page width="flow">
        <PageHeader title="Source" crumbs={<Crumbs tab="sources" />} />
        {query.isError ? (
          <QueryFailed error={query.error} retry={() => void query.refetch()} />
        ) : (
          <EmptyState
            title="This source isn't connected"
            action={<TextLink href={kbHref()}>Back to Sources</TextLink>}
          >
            The project has no connection with this ID. It may have been disconnected.
          </EmptyState>
        )}
      </Page>
    );
  const c = source.connection;
  const status = sourceStatus(source);
  return (
    <Page width="flow">
      <PageHeader
        crumbs={<Crumbs tab="sources" />}
        titleRef={title}
        title={
          <span className="inline-flex flex-wrap items-center gap-x-3 gap-y-1">
            {pluginName(c.plugin_id)}
            <StatusLabel tone={status.tone} className="text-body font-medium">
              {status.label}
            </StatusLabel>
          </span>
        }
        meta={
          <>
            Connected by {personName(people, c.created_by)} · what&apos;s shown is as of each read;
            Sync now reads the source again ·{" "}
            <TextLink href={connectionHref(c.id)}>Open in Integrations</TextLink>
          </>
        }
        actions={<HealthActions projectId={projectId} source={source} />}
      />
      <p role="status" className="sr-only">
        {said}
      </p>
      <HealthStrip source={source} />
      <HealthBanner source={source} />
      <SourceResources source={source} />
      <IndexChecks source={source} />
      <StaleEntries
        projectId={projectId}
        source={source}
        onPurged={(out) => {
          setSaid(purged(out));
          title.current?.focus();
        }}
      />
    </Page>
  );
}
