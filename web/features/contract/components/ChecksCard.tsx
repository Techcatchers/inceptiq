"use client";

// The signed contract's focus card: what's left to fix, by system,
// and what waits for new structure first, with Open conformance. Before the first run, that it's next
// (and, approved by the requester alone, that no signatures were needed).
import { formatDayTime } from "@/lib/dates";
import { ButtonLink } from "@/ui/button";
import { Card, CardBody, CardFooter, CardHeader, CardTitle } from "@/ui/card";
import { Chip } from "@/ui/chip";
import { fixHeadline, fixList, totalsLine } from "../conformance";
import { useContractView } from "../context";
import { contractHref, sourceLabel, sourceTitle } from "../helpers";
import { FOCUS_CARD } from "./layout";

export function ChecksCard() {
  const { id, contract } = useContractView();
  const totals = totalsLine(contract);
  const openConformance = (
    <ButtonLink variant="primary" href={contractHref(id, "conformance")}>
      Open conformance
    </ButtonLink>
  );
  if (!totals)
    return (
      <Card variant="focus">
        <CardHeader>
          <CardTitle id={FOCUS_CARD} tabIndex={-1}>
            {contract.approved_alone ? "Approved" : "Signed"} · conformance runs next
          </CardTitle>
        </CardHeader>
        <CardBody>
          <p className="max-w-[62ch]">
            {contract.approved_alone
              ? `The requester's approval closed it at ${formatDayTime(contract.signed_at ?? contract.created_at)}, with no signatures needed.`
              : `Every signature was in at ${formatDayTime(contract.signed_at ?? contract.created_at)}.`}{" "}
            Conformance checks each system against the contract next.
          </p>
        </CardBody>
      </Card>
    );
  const fixes = fixList(contract);
  return (
    <Card variant="focus">
      <CardHeader>
        <CardTitle id={FOCUS_CARD} tabIndex={-1}>
          {fixHeadline(contract)}
        </CardTitle>
        <Chip className="ml-auto">{totals}</Chip>
      </CardHeader>
      {fixes.length > 0 && (
        <CardBody>
          <ul className="divide-hairline grid divide-y">
            {fixes.map((f) => (
              <li
                key={f.system.id}
                className="flex flex-wrap justify-between gap-x-4 gap-y-0.5 py-2"
              >
                <span className="max-w-[60ch]">
                  <strong className="font-semibold">{f.system.label}</strong>
                  {f.fail > 0 && ` · ${String(f.fail)} fail: ${f.fails}`}
                  {f.waits && ` · ${f.waits}`}
                </span>
                <span className="text-meta text-ink-muted" title={sourceTitle(f.system.source)}>
                  {sourceLabel(f.system.source)}
                </span>
              </li>
            ))}
          </ul>
        </CardBody>
      )}
      <CardFooter>
        <span className="text-meta text-ink-muted">
          PROTOLAB&apos;s drafts show the change for each system.
        </span>
        {openConformance}
      </CardFooter>
    </Card>
  );
}
