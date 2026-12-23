// One call in an open step's calls list: its name, which opens what it was
// given and returned, its alias, a bar on the step's clock and its time. The bar is decoration: the
// name and time are its text, and a refused or failed call says so in words and with a warning icon,
// its bar outlined. A call the router retried says so under it.
import { Button } from "@/ui/button";
import { cn } from "@/ui/cn";
import { TriangleAlert } from "@/ui/icons";
import { retriedWords, type Call } from "../steps";
import { Duration } from "./Duration";

export type Placed = Call & { alias: string; name: string };

const time = (iso: string) => new Date(iso).getTime();
const pct = (n: number) => `${String(Math.min(100, Math.max(0, n * 100)))}%`;

export function CallRow({
  call,
  window,
  onOpen,
}: {
  call: Placed;
  window: [number, number];
  onOpen: () => void;
}) {
  const [from, to] = window;
  const start = time(call.started_at);
  const end = call.ended_at ? time(call.ended_at) : to;
  const off = call.outcome !== null && call.outcome !== "ok";
  const state = call.outcome === "schema_invalid" ? "refused" : off ? "failed" : null;
  const retried = retriedWords(call);
  const span = Math.max(1, to - from);
  return (
    <li className="text-meta grid grid-cols-[minmax(0,13rem)_minmax(0,1fr)_4.75rem] items-center gap-x-3 gap-y-0.5 @max-[34rem]:grid-cols-[minmax(0,1fr)_4.75rem]">
      <span className="flex min-w-0 items-center gap-1.5">
        <Button
          variant="inline"
          onPress={onOpen}
          aria-label={`${call.name}, ${call.alias}: view input and output`}
          // 1.5rem high: the calls sit close, and each name is a target (WCAG 2.5.8).
          className="inline-flex min-h-6 items-center truncate"
        >
          {call.name}
        </Button>
        <code translate="no" className="text-ink-muted shrink-0 font-mono">
          {call.alias}
        </code>
      </span>
      <span
        aria-hidden="true"
        className="bg-surface-muted relative h-3 rounded-xs @max-[34rem]:col-span-2 @max-[34rem]:row-start-2"
      >
        <span
          className={cn(
            "absolute inset-y-0 min-w-0.5 rounded-xs",
            off ? "bg-card ring-border-strong ring-1 ring-inset" : "bg-ink-subtle",
          )}
          style={{ left: pct((start - from) / span), width: pct((end - start) / span) }}
        />
      </span>
      <span className="inline-flex items-center justify-end gap-1 text-right whitespace-nowrap tabular-nums">
        {off && <TriangleAlert aria-hidden="true" className="text-warning size-3 shrink-0" />}
        <Duration seconds={(end - start) / 1000} />
        {!call.ended_at && " so far"}
        {state && <span className="sr-only">, {state}</span>}
      </span>
      {retried && <span className="text-ink-muted col-span-full">{retried}</span>}
    </li>
  );
}
