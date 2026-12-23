"use client";

// One entry (ADR 0017 §2; DESIGN.md, Knowledge base's entry page): the name as the headline, then its
// findings, its signature or formula, where it came from, the neighbourhood, its links and what uses
// it. Focus goes to the headline on arrival. A node ID that a sync removed answers 404.
import { useEffect, useRef } from "react";
import { Breakable } from "@/ui/breakable";
import { cn } from "@/ui/cn";
import { ButtonLink } from "@/ui/button";
import { EmptyState } from "@/ui/empty-state";
import { Page, PageHeader } from "@/ui/page";
import { isCode, kbHref, kindOne, shortVersion } from "../helpers";
import { useKbEntry } from "../hooks";
import type { KbEntry } from "../schemas";
import { Crumbs } from "./Crumbs";
import { DefinitionCard } from "./DefinitionCard";
import { EntryPageSkeleton } from "./EntryPage.skeleton";
import { Findings } from "./Findings";
import { LinksCard } from "./LinksCard";
import { Neighbourhood } from "./Neighbourhood";
import { QueryFailed } from "./QueryFailed";
import { UsedInCard } from "./UsedInCard";
import { WhereCard } from "./WhereCard";

function meta(entry: KbEntry) {
  const { node, source } = entry;
  if (!isCode(node.kind)) return `${kindOne(node)} · ${source.object}`;
  return (
    <>
      {kindOne(node)} ·{" "}
      <code translate="no" className="font-mono">
        {source.object}
      </code>{" "}
      at{" "}
      <code translate="no" className="font-mono" title={source.version}>
        {shortVersion(source.version)}
      </code>
    </>
  );
}

const gone = (
  <EmptyState
    title="This entry is gone since the last sync"
    action={
      <ButtonLink variant="secondary" href={kbHref({ tab: "browse" })}>
        Back to Browse
      </ButtonLink>
    }
  >
    A sync removed it, or read it again under a new ID. Search Browse for its name.
  </EmptyState>
);

export function EntryPage({ projectId, id }: { projectId: string; id: number }) {
  const query = useKbEntry(projectId, id);
  const title = useRef<HTMLHeadingElement>(null);
  const loaded = query.data?.node.id;
  useEffect(() => {
    if (loaded !== undefined) title.current?.focus();
  }, [loaded]);
  if (query.isPending)
    return (
      <Page width="flow" busy>
        <EntryPageSkeleton />
      </Page>
    );
  if (query.isError)
    return (
      <Page width="flow">
        <PageHeader title="Entry" crumbs={<Crumbs tab="browse" />} />
        <QueryFailed
          error={query.error}
          retry={() => void query.refetch()}
          title="This entry didn't load"
          notFound={gone}
        />
      </Page>
    );
  const entry = query.data;
  const code = isCode(entry.node.kind);
  return (
    <Page width="flow">
      <PageHeader
        crumbs={<Crumbs tab="browse" />}
        titleRef={title}
        title={
          <span translate={code ? "no" : undefined} className={cn(code && "font-mono")}>
            {code ? <Breakable text={entry.node.name} /> : entry.node.name}
          </span>
        }
        meta={meta(entry)}
      />
      <Findings findings={entry.findings} />
      <DefinitionCard entry={entry} />
      <WhereCard entry={entry} />
      <Neighbourhood projectId={projectId} entry={entry.node} />
      <LinksCard projectId={projectId} entry={entry.node} />
      <UsedInCard used={entry.used_in} />
    </Page>
  );
}
