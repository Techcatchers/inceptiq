// Payout bars (DESIGN.md): the readings table is the chart, a single series in
// one neutral hue. An ink-subtle bar, 0.75rem high, with a rounded data end and a square baseline,
// scaled to the row maximum, and the value at its tip. The approved reading turns ink and is labelled,
// so the change isn't colour alone. Decorative: the value beside it carries the number.
import type { ReactNode } from "react";
import { cn } from "./cn";

export function PayoutBar({
  value,
  max,
  approved,
  children,
}: {
  value: number;
  max: number;
  approved?: boolean;
  /** The value at the tip, usually a link to its evidence. */
  children: ReactNode;
}) {
  const width = max > 0 ? Math.max(1, (value / max) * 100) : 0;
  return (
    <span className="flex min-w-0 items-center gap-3">
      <span aria-hidden="true" className="border-hairline flex h-3 min-w-16 flex-1 border-l">
        <span
          className={cn("h-3 rounded-r-sm", approved ? "bg-ink" : "bg-ink-subtle")}
          style={{ width: `${String(width)}%` }}
        />
      </span>
      <span className="shrink-0 tabular-nums">{children}</span>
    </span>
  );
}
