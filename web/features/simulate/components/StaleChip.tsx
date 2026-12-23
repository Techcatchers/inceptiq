// "Stale · 3 hours ago" on the run summary after a failed run: the results are the last that
// finished, their time relative with the exact one on hover.
import { formatExact, formatRelative } from "@/lib/dates";
import { CHIP_CLASS } from "@/features/requests/components/StatusChip";
import { Clock } from "@/ui/icons";

export function StaleChip({ at }: { at: string }) {
  return (
    <span className={`${CHIP_CLASS} ml-auto gap-1`}>
      <Clock aria-hidden="true" className="size-3.5" />
      Stale ·{" "}
      <time dateTime={at} title={formatExact(at)}>
        {formatRelative(at)}
      </time>
    </span>
  );
}
