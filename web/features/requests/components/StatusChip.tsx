// A CR's status as a chip with its icon and time ("Awaiting answers · 3 hours ago", the exact moment
// on hover), never colour alone.
import { formatExact, formatRelative } from "@/lib/dates";
import { StatusLabel } from "@/ui/status-label";
import { statusOf } from "../helpers";

/** The chip's pill, shared with the header's run chip (RunChip). */
export const CHIP_CLASS =
  "bg-surface-muted text-meta inline-flex items-center rounded-full px-2 py-0.5 tabular-nums";

export function StatusChip({ status, at }: { status: string; at?: string }) {
  const { label, tone } = statusOf(status);
  return (
    <span className={CHIP_CLASS}>
      <StatusLabel tone={tone} className="[&_svg]:size-3.5">
        {label}
        {at && (
          <>
            {" · "}
            <time dateTime={at} title={formatExact(at)}>
              {formatRelative(at)}
            </time>
          </>
        )}
      </StatusLabel>
    </span>
  );
}
