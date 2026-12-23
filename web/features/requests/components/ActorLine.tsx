// Who said or did something: an agent's mark or a person's avatar, the name in ink, then a role or
// status beside it. Agents get their quiet tint; people stay neutral grey (DESIGN.md).
import type { ReactNode } from "react";
import { AgentMark, agentOf } from "@/ui/agent-mark";
import { Avatar } from "@/ui/avatar";
import type { Actor } from "../schemas";

export function ActorLine({ actor, children }: { actor: Actor; children?: ReactNode }) {
  const agent = actor.kind === "agent" ? agentOf(actor.id) : null;
  return (
    <span className="flex min-w-0 flex-1 flex-wrap items-center gap-x-2.5 gap-y-1">
      {agent ? <AgentMark agent={agent} /> : <Avatar name={actor.name} />}
      {/* Each entry's heading, under the page's h1: its "Show more" parts sit at h3 beneath it. */}
      <h2 className="text-title font-semibold">{actor.name}</h2>
      {children}
    </span>
  );
}
