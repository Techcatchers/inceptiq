"use client";

// No contract: the API answers 404 while no version is current. Before any was
// built, PACTIQ builds one when the owner approves a behaviour. After one was (a `contract_built`
// event on the timeline, or a link to a version), it was superseded when the request changed, and
// the owner approves the behaviour again on Simulate. Either way, it points at Simulate.
import { useSearchParams } from "next/navigation";
import { crHref, statusOf } from "@/features/requests/helpers";
import { useTimeline } from "@/features/requests/hooks";
import type { Cr } from "@/features/requests/schemas";
import { AgentMark } from "@/ui/agent-mark";
import { Card, CardBody, CardHeader, CardTitle } from "@/ui/card";
import { TextLink } from "@/ui/link";

export function NoContract({ id, cr }: { id: string; cr: Cr | undefined }) {
  const asked = Number(useSearchParams().get("v")) || 0;
  const built = (useTimeline(id).data ?? []).filter((e) => e.type === "contract_built").length;
  const last = asked || built;
  const where = cr ? ` ${id} is ${statusOf(cr.status).label.toLowerCase()} now.` : "";
  return (
    <Card variant="muted">
      <CardHeader>
        <span className="inline-flex items-center gap-2 font-semibold">
          <AgentMark agent="PACTIQ" size="sm" />
          PACTIQ
        </span>
      </CardHeader>
      <CardBody>
        <CardTitle>{last ? `v${String(last)} was superseded` : "No contract yet"}</CardTitle>
        <p className="max-w-[62ch]">
          {last
            ? `The request changed after v${String(last)} was built, so there's no current version. The requirement owner approves the behaviour again on Simulate, and PACTIQ builds the next one.`
            : "PACTIQ builds it when the requirement owner approves a behaviour on Simulate."}
          {where}
        </p>
        <p>
          <TextLink href={crHref(id, "simulate")}>Go to Simulate</TextLink>
        </p>
      </CardBody>
    </Card>
  );
}
