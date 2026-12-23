// The agent mark (DESIGN.md, The Quiet Identity Rule): the agent's tint behind
// its initials in the muted hue, with a hairline border mixed from the hue. Identity only: never on
// numbers, statuses or risk. Decorative: the agent's name always sits beside it, in ink.
import { cn } from "./cn";

export type Agent = "LOGIQ" | "PROTOLAB" | "PACTIQ";

const MARKS: Record<Agent, { initials: string; className: string }> = {
  LOGIQ: {
    initials: "LQ",
    className:
      "bg-agent-logiq-tint text-agent-logiq border-[color-mix(in_srgb,var(--color-agent-logiq)_18%,var(--color-agent-logiq-tint))]",
  },
  PROTOLAB: {
    initials: "PL",
    className:
      "bg-agent-protolab-tint text-agent-protolab border-[color-mix(in_srgb,var(--color-agent-protolab)_18%,var(--color-agent-protolab-tint))]",
  },
  PACTIQ: {
    initials: "PQ",
    className:
      "bg-agent-pactiq-tint text-agent-pactiq border-[color-mix(in_srgb,var(--color-agent-pactiq)_18%,var(--color-agent-pactiq-tint))]",
  },
};

export function AgentMark({ agent, size = "md" }: { agent: Agent; size?: "sm" | "md" }) {
  const { initials, className } = MARKS[agent];
  return (
    <span
      aria-hidden="true"
      className={cn(
        "text-tag inline-grid shrink-0 place-items-center rounded-md border font-mono font-medium",
        size === "md" ? "size-8" : "size-6",
        className,
      )}
    >
      {initials}
    </span>
  );
}

/** The agent an actor ID such as `agent:LOGIQ@0.1.0` names, or null for anything else. */
export function agentOf(actorId: string): Agent | null {
  const name = /^agent:([A-Z]+)/.exec(actorId)?.[1];
  return name === "LOGIQ" || name === "PROTOLAB" || name === "PACTIQ" ? name : null;
}
