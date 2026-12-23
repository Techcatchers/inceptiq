"use client";

// /requests/contract/?cr=CR-1061&tab=…: one CR's behaviour contract (a static export reads the CR
// from the query string, PRD 12 §5). With no `cr`, a pointer back to the requests.
import { useSearchParams } from "next/navigation";
import { ButtonLink } from "@/ui/button";
import { EmptyState } from "@/ui/empty-state";
import { Page } from "@/ui/page";
import { ContractView } from "./ContractView";

export function ContractPage() {
  const id = useSearchParams().get("cr");
  if (id) return <ContractView key={id} id={id} />;
  return (
    <Page width="cr">
      <EmptyState
        title="Which request's contract?"
        action={
          <ButtonLink variant="secondary" href="/requests/">
            See this project&apos;s requests
          </ButtonLink>
        }
      >
        Open a contract from its request&apos;s Contract tab.
      </EmptyState>
    </Page>
  );
}
