// A request row's time (DESIGN.md, Request row): relative, the exact moment on hover. On Requests it
// says which time it is, "Updated 25 Nov 2026, 10:35" or "Raised …", and screen readers hear the
// word too.
import { formatExact, formatRelative } from "@/lib/dates";

export function RowTime({ at, lead }: { at: string; lead?: "Updated" | "Raised" }) {
  return (
    <time
      dateTime={at}
      title={lead ? `${lead} ${formatExact(at)}` : formatExact(at)}
      className="whitespace-nowrap"
    >
      {lead && <span className="sr-only">{lead} </span>}
      {formatRelative(at)}
    </time>
  );
}
