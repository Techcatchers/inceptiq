"use client";

// Sources (the landing tab; ADR 0017 §3): one row per connection with its health in words, the
// "What's stored" table by kind, then what came from the project's requests: decisions and signed
// contracts. A project with no connection gets the muted "Nothing is stored yet" card.
import { count } from "@/features/integrations/helpers";
import { ButtonLink } from "@/ui/button";
import { EmptyState } from "@/ui/empty-state";
import { Check, FileText } from "@/ui/icons";
import { RowList } from "@/ui/row-list";
import { kbHref } from "../helpers";
import { useKbSources } from "../hooks";
import { KindTable } from "./KindTable";
import { QueryFailed } from "./QueryFailed";
import { RequestsSummaryRow } from "./RequestsSummaryRow";
import { SourceHealthRow } from "./SourceHealthRow";
import { SourcesTabSkeleton } from "./SourcesTab.skeleton";

export function SourcesTab({ projectId, projectName }: { projectId: string; projectName: string }) {
  const query = useKbSources(projectId);
  if (query.isPending) return <SourcesTabSkeleton />;
  if (query.isError) return <QueryFailed error={query.error} retry={() => void query.refetch()} />;
  const { sources, totals } = query.data;
  if (sources.length === 0)
    return (
      <EmptyState
        title="Nothing is stored yet"
        action={
          <ButtonLink variant="secondary" href="/integrations/">
            Open Integrations
          </ButtonLink>
        }
      >
        {projectName} has no system connected. Connect one in Integrations, and what INCEPTIQ reads
        from it shows here after its first sync.
      </EmptyState>
    );
  return (
    <>
      <RowList
        title="Sources"
        headingId="kb-sources"
        meta={`${count(sources.length, { one: "connection", many: "connections", what: "" })} · health per connection`}
      >
        {sources.map((s) => (
          <SourceHealthRow key={s.connection.id} source={s} />
        ))}
      </RowList>
      <KindTable data={query.data} />
      <RowList title="From requests" headingId="kb-requests">
        <RequestsSummaryRow
          href={kbHref({ tab: "decisions", proj: 1 })}
          icon={Check}
          title="Decisions"
          line={`Decided or reused on ${projectName}'s requests.`}
          n={totals.decisions}
        />
        <RequestsSummaryRow
          href={kbHref({ tab: "contracts" })}
          icon={FileText}
          title="Signed contracts"
          line={`${projectName}'s contract versions, as signed.`}
          n={totals.contracts}
        />
      </RowList>
    </>
  );
}
