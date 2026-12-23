"use client";

// "Try it on harder cases" (the simulate-contract design): Normal · Boundary · Exception, each
// case under the behaviour next to what's paid today, and the decisions it exercises. Boundary adds the
// threshold what-if. Every payout is from the engine (run_simulation); "today" is the system of record's
// when a plugin has read it, else the as-is reading run by the engine, labelled "as modelled".
import { formatTime } from "@/lib/dates";
import { Card, CardBody, CardFooter, CardHeader, CardTitle } from "@/ui/card";
import { EmptyState } from "@/ui/empty-state";
import { StatusLabel } from "@/ui/status-label";
import { ToggleGroup } from "@/ui/toggle-group";
import type { Behaviour } from "../engine-schemas";
import { CASES, type CaseKind } from "../helpers";
import type { useCases } from "../useCases";
import { CasesTable } from "./CasesTable";
import { Thresholds } from "./Thresholds";

const INTRO: Record<CaseKind, string> = {
  normal: "Deals as they usually come, either side of the policy change.",
  boundary: "Deals at the edge of the quota threshold.",
  exception: "Deals the rules have to handle on purpose: credits, late amendments.",
};

type Cases = ReturnType<typeof useCases>;

export function CasesCard({
  kind,
  onKind,
  behaviour,
  cases,
}: {
  kind: CaseKind;
  onKind: (kind: CaseKind) => void;
  behaviour: Behaviour;
  cases: Cases;
}) {
  const sim = cases.simulation.data;
  const labelOf = (key: string) => behaviour.decisions.find((d) => d.key === key)?.label ?? key;
  return (
    <Card>
      <CardHeader>
        <CardTitle>Try it on harder cases</CardTitle>
        <span className="ml-auto">
          <ToggleGroup label="Cases" items={CASES} selected={kind} onSelect={onKind} />
        </span>
      </CardHeader>
      <CardBody>
        <p>{INTRO[kind]}</p>
        {kind === "boundary" && behaviour.rules.threshold !== "none" && (
          <Thresholds
            rules={behaviour.rules}
            trying={cases.trying}
            approved={cases.approved}
            onTry={cases.setTrying}
          />
        )}
      </CardBody>
      {cases.rows.length === 0 ? (
        <div className="px-card-x pb-card-y">
          <EmptyState title={`No ${kind} cases in this project yet`} />
        </div>
      ) : (
        <CasesTable kind={kind} rows={cases.rows} changed={cases.changed} labelOf={labelOf} />
      )}
      <CardFooter>
        <span className="text-meta text-ink-muted">
          Each case is also a contract scenario
          {sim && <> · engine · {formatTime(sim.at)}</>}
        </span>
        {cases.simulation.isError && sim && (
          <StatusLabel tone="warn" className="text-meta">
            Stale · {formatTime(sim.at)}
          </StatusLabel>
        )}
      </CardFooter>
    </Card>
  );
}
