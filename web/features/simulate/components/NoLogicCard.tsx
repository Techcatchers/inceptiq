"use client";

// No logic found (`state` no_logic; the finding): a finding, not an error. The focus card says
// PROTOLAB never invents logic, lists what it read as neutral rows, and offers Connect a system (an
// admin's) and Re-run (the owner's or an admin's). Everyone else sees the finding only.
import { useCanEdit } from "@/lib/auth/can";
import { formatExact, formatRelative } from "@/lib/dates";
import { AgentMark } from "@/ui/agent-mark";
import { ButtonLink } from "@/ui/button";
import { Card, CardBody, CardFooter, CardHeader, CardTitle } from "@/ui/card";
import { NOLOGIC_ID } from "@/features/requests/stage";
import { FileText } from "@/ui/icons";
import type { CrSimulation } from "../schemas";
import { RerunAction } from "./RerunAction";

export function NoLogicCard({
  id,
  sim,
  steer,
  onAccepted,
}: {
  id: string;
  sim: CrSimulation;
  steer: boolean;
  onAccepted: () => void;
}) {
  const connect = useCanEdit("Integration");
  const read = sim.finding?.read ?? [];
  return (
    <Card variant="focus">
      <CardHeader>
        <AgentMark agent="PROTOLAB" />
        <CardTitle id={NOLOGIC_ID} tabIndex={-1}>
          No logic found for this requirement
        </CardTitle>
      </CardHeader>
      <CardBody>
        <p className="max-w-[68ch]">
          PROTOLAB simulates only the logic it finds in your systems; it never invents logic.
          Nothing it read computes what the request asks for.
        </p>
        {read.length > 0 && (
          <ul aria-label="What it read" className="grid gap-2">
            {read.map((line) => (
              <li
                key={line}
                className="bg-surface border-hairline flex items-start gap-2 rounded-md border px-3 py-2"
              >
                <FileText aria-hidden="true" className="text-ink-muted mt-0.5 size-4 shrink-0" />
                <p className="min-w-0">{line}</p>
              </li>
            ))}
          </ul>
        )}
        <p className="max-w-[68ch]">
          If the logic lives in another system, connect it and run again, or tell LOGIQ where in
          Conversation.
        </p>
      </CardBody>
      <CardFooter>
        <span className="text-meta text-ink-muted">
          {sim.id} · explored{" "}
          <time dateTime={sim.at} title={formatExact(sim.at)}>
            {formatRelative(sim.at)}
          </time>{" "}
          · no sandbox run
        </span>
        {(connect || steer) && (
          <div className="flex flex-wrap items-start gap-2">
            {connect && (
              <ButtonLink variant="secondary" href="/integrations/">
                Connect a system
              </ButtonLink>
            )}
            {steer && <RerunAction id={id} results={false} onAccepted={onAccepted} />}
          </div>
        )}
      </CardFooter>
    </Card>
  );
}
