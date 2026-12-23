"use client";

// A decision the requester stated for a department that hasn't approved it yet (ADR 0010 §3): "Stated
// by Sofia · not yet approved by Finance", or "Stated by you" on the requester's own
// screens. The dashed circle and the words carry it, never a status colour: it's in force for this
// request. Wherever a decision shows.
import { formatAt } from "@/lib/dates";
import { CircleDashed } from "@/ui/icons";
import { firstName } from "../helpers";
import { useMe } from "../hooks";

export function StatedLine({
  decision,
  withTime,
}: {
  decision: {
    by: { id: string; display_name: string } | null;
    at: string;
    awaiting: { name: string };
  };
  withTime?: boolean;
}) {
  const me = useMe();
  const by = !decision.by
    ? "the requester"
    : decision.by.id === me
      ? "you"
      : firstName(decision.by.display_name);
  return (
    <p className="text-meta text-ink-muted flex items-start gap-1.5">
      <CircleDashed aria-hidden="true" className="mt-[0.0625rem] size-3.5 shrink-0" />
      <span>
        Stated by {by}
        {withTime && <> {formatAt(decision.at)}</>} · not yet approved by{" "}
        <span className="text-ink">{decision.awaiting.name}</span>
      </span>
    </p>
  );
}
