"use client";

// Risk (approved screen 5): the level (the focus), how it's scored, and why it's provisional. Scored in
// code by PACTIQ's rater (PRD 03 §2.3): every number here is the API's.
import { ApiError } from "@/lib/api/client";
import { formatTime } from "@/lib/dates";
import { AgentMark } from "@/ui/agent-mark";
import { Card, CardBody, CardHeader, CardTitle } from "@/ui/card";
import { EmptyState } from "@/ui/empty-state";
import { RiskBadge } from "@/ui/risk-badge";
import { factorList } from "../helpers";
import { useRisk } from "../hooks";
import { RiskScore } from "./RiskScore";
import { TabError } from "./TabError";
import { TabIntro } from "./TabIntro";
import { TabPanelsSkeleton } from "./TabPanels.skeleton";

export function RiskTab({ id }: { id: string }) {
  const risk = useRisk(id);
  if (risk.isPending) return <TabPanelsSkeleton />;
  if (risk.isError) {
    if (risk.error instanceof ApiError && risk.error.status === 404) {
      return (
        <EmptyState title="Not scored yet">
          Risk is scored once LOGIQ has read the request.
        </EmptyState>
      );
    }
    return <TabError what="Risk" error={risk.error} onRetry={() => void risk.refetch()} />;
  }
  const r = risk.data;
  const provisional = r.phase === "provisional";
  const why = r.floors[0]?.reason ?? r.drivers[0]?.evidence;
  return (
    <>
      <TabIntro>Scored in code by PACTIQ · {formatTime(r.at)}</TabIntro>
      <Card variant="focus">
        <CardHeader>
          <AgentMark agent="PACTIQ" />
          <CardTitle>
            {r.level} · {r.label}
            {provisional && ", provisional"}
          </CardTitle>
          <span className="ml-auto">
            <RiskBadge level={r.level} label={r.label} />
          </span>
        </CardHeader>
        <CardBody>
          {why && <p className="max-w-[62ch]">{why}</p>}
          <p className="text-meta text-ink-muted">Estimated duration: {r.duration_estimate}</p>
        </CardBody>
      </Card>
      <RiskScore risk={r} />
      {r.unmeasured.length > 0 && (
        <Card>
          <CardHeader>
            <CardTitle>Why it&apos;s provisional</CardTitle>
          </CardHeader>
          <CardBody>
            <p className="max-w-[62ch]">
              {factorList(r.unmeasured)} {r.unmeasured.length === 1 ? "isn't" : "aren't"} measured
              yet: no transaction source or code index is connected. They&apos;re left out, never
              guessed.
            </p>
          </CardBody>
        </Card>
      )}
    </>
  );
}
