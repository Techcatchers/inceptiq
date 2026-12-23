// The risk badge (DESIGN.md): an icon, the level number and its label ("4 · High") on the level's
// tint, never colour alone. A provisional level adds a "provisional" tag. Level and label come from
// the API's risk rubric; this only shows them.
import { cn } from "./cn";
import { ShieldAlert } from "./icons";

const LEVELS: Record<number, string> = {
  1: "bg-risk-very-low-tint text-risk-very-low",
  2: "bg-risk-low-tint text-risk-low",
  3: "bg-risk-medium-tint text-risk-medium",
  4: "bg-risk-high-tint text-risk-high",
  5: "bg-risk-very-high-tint text-risk-very-high",
};

export function RiskBadge({
  level,
  label,
  provisional,
}: {
  level: number;
  label: string;
  provisional?: boolean;
}) {
  return (
    <span className="inline-flex items-center gap-1.5 whitespace-nowrap">
      <span
        className={cn(
          "text-tag inline-flex items-center gap-1 rounded-full px-2 py-0.5 font-medium tabular-nums",
          LEVELS[level],
        )}
      >
        <ShieldAlert aria-hidden="true" className="size-3" />
        <span className="sr-only">Risk </span>
        {level} · {label}
      </span>
      {provisional && (
        <span className="text-tag bg-surface-muted text-ink-muted rounded-full px-2 py-0.5 font-medium">
          provisional
        </span>
      )}
    </span>
  );
}
