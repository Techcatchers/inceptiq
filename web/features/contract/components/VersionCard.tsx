"use client";

// One version in History (DESIGN.md, History, changed): what made it ("S12 added by Sofia
// Lindqvist"), the fingerprint it moved from, and that signatures reset, with What changed behind
// Show more; an older version is tagged Superseded.
import { formatClock, formatDayTime } from "@/lib/dates";
import { Card, CardBody, CardHeader, CardTitle } from "@/ui/card";
import { useContractView } from "../context";
import type { Version } from "../schemas";
import { WhatChanged } from "./WhatChanged";

const STATUS: Record<Version["status"], string> = {
  in_sign_off: "in sign-off",
  signed: "signed",
  superseded: "Superseded",
};

function made(v: Version): string {
  const r = v.reason;
  const by = r.by ? ` by ${r.by.display_name}` : "";
  if (r.added.length) return `${r.added.join(", ")} added${by}`;
  if (r.removed.length) return `${r.removed.join(", ")} removed${by}`;
  return "";
}

const hash = (value: string) => (
  <code translate="no" className="font-mono">
    {value.slice(0, 7)}
  </code>
);

export function VersionCard({ v }: { v: Version }) {
  const { contract } = useContractView();
  const before = contract.history.find((x) => x.version === v.version - 1);
  const lead = made(v);
  const superseded = v.status === "superseded";
  return (
    <Card>
      <CardHeader>
        <CardTitle>
          v{v.version}
          {!superseded && ` · ${STATUS[v.status]}`}
        </CardTitle>
        {superseded && (
          <span className="text-tag bg-surface-muted text-ink-muted rounded-sm px-1.5 font-medium">
            Superseded
          </span>
        )}
        <time dateTime={v.created_at} className="text-meta text-ink-muted ml-auto">
          {formatDayTime(v.created_at)}
        </time>
      </CardHeader>
      <CardBody>
        <p className="max-w-[72ch]">
          {before ? (
            <>
              {lead && <strong className="font-semibold">{lead}. </strong>}
              That moved the fingerprint from {hash(before.fingerprint)} to {hash(v.fingerprint)},
              so v{before.version} was superseded and its signatures reset.
            </>
          ) : (
            "Built by PACTIQ when the requirement owner approved the behaviour."
          )}
        </p>
        {superseded && (
          <p className="text-meta text-ink-muted">
            Superseded{v.superseded_at ? ` at ${formatClock(v.superseded_at)}` : ""}. Its signatures
            don&apos;t carry over.
          </p>
        )}
        <WhatChanged v={v} />
      </CardBody>
    </Card>
  );
}
