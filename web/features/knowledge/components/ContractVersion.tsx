"use client";

// One contract version (ADR 0017 §9): what it covers, its signers and its other versions, from the
// `kb/contracts` row, with "Open contract v2" to the real Contract page (contractHref). No new detail
// route, and nothing the Contract page shows is drawn twice.
import { useEffect, useRef } from "react";
import { contractHref } from "@/features/contract/helpers";
import { ButtonLink } from "@/ui/button";
import { EmptyState } from "@/ui/empty-state";
import { Page, PageHeader } from "@/ui/page";
import { RowListSkeleton } from "@/ui/row-list.skeleton";
import { TextLink } from "@/ui/link";
import { kbHref } from "../helpers";
import { useKbContracts } from "../hooks";
import { Ago } from "./Ago";
import { ContractCoverCard } from "./ContractCoverCard";
import { ContractOthers } from "./ContractOthers";
import { Crumbs } from "./Crumbs";
import { QueryFailed } from "./QueryFailed";

export function ContractVersion({
  projectId,
  cr,
  version,
}: {
  projectId: string;
  cr: string;
  version: number;
}) {
  const query = useKbContracts(projectId);
  const title = useRef<HTMLHeadingElement>(null);
  const c = query.data?.items.find((x) => x.cr === cr && x.version === version);
  useEffect(() => {
    if (c) title.current?.focus();
  }, [c]);
  const header = (
    <PageHeader
      crumbs={<Crumbs tab="contracts" />}
      titleRef={title}
      title={`${cr} · contract v${String(version)}`}
      meta={
        c && (
          <>
            <Ago at={c.signed_at ?? c.created_at} prefix={c.signed_at ? "Signed" : "Built"} /> ·{" "}
            {c.title}
          </>
        )
      }
      actions={
        <ButtonLink variant="secondary" href={contractHref(cr)}>
          Open contract v{version}
        </ButtonLink>
      }
    />
  );
  if (query.isPending)
    return (
      <Page width="flow" busy>
        <RowListSkeleton />
      </Page>
    );
  if (query.isError || !c)
    return (
      <Page width="flow">
        {header}
        {query.isError ? (
          <QueryFailed error={query.error} retry={() => void query.refetch()} />
        ) : (
          <EmptyState
            title="This contract version doesn't exist"
            action={<TextLink href={kbHref({ tab: "contracts" })}>Back to Contracts</TextLink>}
          >
            {cr} has no version {version} in this project.
          </EmptyState>
        )}
      </Page>
    );
  const others = query.data.items.filter((x) => x.cr === cr && x.version !== version);
  return (
    <Page width="flow">
      {header}
      <ContractCoverCard contract={c} />
      <ContractOthers others={others} />
    </Page>
  );
}
