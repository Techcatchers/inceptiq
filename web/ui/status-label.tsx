// A state shown as an icon plus a label, never colour alone (DESIGN.md, The Never Colour Alone Rule).
// The tones are the reserved status colours; `running` is the one isolated wait that may spin (PRD
// 12 §2), and it stops under reduced motion while the label carries the state.
import type { ReactNode } from "react";
import { cn } from "./cn";
import {
  Ban,
  CircleCheck,
  CircleDashed,
  CircleMinus,
  CircleStop,
  CircleX,
  Clock,
  Eye,
  LoaderCircle,
  TriangleAlert,
  type LucideIcon,
} from "./icons";

const TONES = {
  ok: { icon: CircleCheck, className: "text-success" },
  warn: { icon: TriangleAlert, className: "text-warning" },
  bad: { icon: CircleX, className: "text-danger" },
  blocked: { icon: Ban, className: "text-danger" },
  idle: { icon: CircleMinus, className: "text-ink-muted" },
  waiting: { icon: Clock, className: "text-ink-muted" },
  read: { icon: Eye, className: "text-success" },
  running: { icon: LoaderCircle, className: "text-ink-muted" },
  stopped: { icon: CircleStop, className: "text-ink-muted" },
  // A stated answer (ADR 0010 §3): in force for this request, not yet approved. Never a status colour.
  stated: { icon: CircleDashed, className: "text-ink-muted" },
} satisfies Record<string, { icon: LucideIcon; className: string }>;

export type StatusTone = keyof typeof TONES;

export function StatusLabel({
  tone,
  children,
  className,
}: {
  tone: StatusTone;
  children: ReactNode;
  className?: string;
}) {
  const { icon: Icon, className: color } = TONES[tone];
  return (
    <span className={cn("inline-flex items-center gap-1 whitespace-nowrap", color, className)}>
      <Icon
        aria-hidden="true"
        className={cn("size-4 shrink-0", tone === "running" && "motion-safe:animate-spin")}
      />
      {children}
    </span>
  );
}
