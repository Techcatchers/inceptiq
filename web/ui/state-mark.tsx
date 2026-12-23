// The state mark (DESIGN.md, the approved impact-areas design; it replaced the reading
// chip): LOGIQ's reading of a function, or an area's rollup, as an icon plus words in meta. Flat: no
// fill, no ring, no radius, no padding, so a row of them is never a row of pills. Never a status
// colour: Likely changes is the row's one emphasis (ink at 500). Nothing reads Likely until LOGIQ says.
import { cn } from "./cn";
import { CircleHelp, CircleMinus, Eye, LoaderCircle, Pencil, type LucideIcon } from "./icons";

const KINDS = {
  likely: { icon: Pencil, label: "Likely changes", tone: "text-ink font-medium" },
  unclear: { icon: CircleHelp, label: "Unclear", tone: "text-ink" },
  unlikely: { icon: Eye, label: "Read, no change", tone: "text-ink-muted" },
  reading: { icon: LoaderCircle, label: "Reading", tone: "text-ink-muted" },
  not_read: { icon: CircleMinus, label: "Not read", tone: "text-ink-subtle" },
  ranked: { icon: CircleMinus, label: "Ranked, not read", tone: "text-ink-subtle" },
} satisfies Record<string, { icon: LucideIcon; label: string; tone: string }>;

export type StateKind = keyof typeof KINDS;

export function StateMark({ kind, className }: { kind: StateKind; className?: string }) {
  const { icon: Icon, label, tone } = KINDS[kind];
  return (
    <span
      data-state-mark={kind}
      className={cn(
        "text-meta inline-flex items-center gap-1.5 whitespace-nowrap",
        tone,
        className,
      )}
    >
      <Icon
        aria-hidden="true"
        className={cn("size-3.5 shrink-0", kind === "reading" && "motion-safe:animate-spin")}
      />
      {label}
    </span>
  );
}
