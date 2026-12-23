"use client";

// Run checks (ADR 0012 §6, step 5): re-derive each system at a newer indexed commit and re-run its
// cells. While a system is re-read, one quiet line each in a polite live region, and the matrix updates
// in place when it's done. The button keeps focus throughout: it's pending while systems are read, and
// it becomes Try again when the read takes over 5 minutes. A viewer sees the lines, never a control.
import { messageOf } from "@/lib/api/client";
import { useIdentity } from "@/lib/auth/identity";
import { formatClock } from "@/lib/dates";
import { Button } from "@/ui/button";
import { Clock, LoaderCircle } from "@/ui/icons";
import { readingLines, rederivedLines } from "../conformance";
import { useContractView } from "../context";
import { useRunChecks } from "../hooks";
import type { Contract } from "../schemas";

/** "Checked at 15:40 · ERPNext re-derived at b72e0d1" after a 202's reads, with no "Checked at" when
 * nothing was re-read (nothing was checked); "Checked at 15:20." after a 200. */
function checkedLine(contract: Contract, queued: Contract | undefined) {
  const clock = `Checked at ${formatClock(contract.conformance_at ?? contract.created_at)}`;
  const lines = queued ? rederivedLines(queued, contract) : [];
  if (!lines.length) return `${clock}.`;
  const words = lines.map((l) => l.line);
  return (lines.some((l) => l.reread) ? [clock, ...words] : words).join(" · ");
}

export function RunChecks() {
  const { id, contract } = useContractView();
  const { run, waiting, stalled, again } = useRunChecks(id);
  const viewer = useIdentity()?.role === "viewer";
  const reading = waiting.length > 0 && !stalled;
  const status = stalled ? (
    <p className="text-meta text-ink-muted flex items-start gap-2">
      <Clock aria-hidden="true" className="mt-0.5 size-4 shrink-0" />
      <span>
        <span className="text-ink">Still reading after 5 minutes.</span> The worker may be busy; the
        matrix shows the last checks that finished.
      </span>
    </p>
  ) : reading ? (
    readingLines(contract).map((line) => (
      <p key={line} className="text-meta text-ink-muted flex items-start gap-2">
        <LoaderCircle
          aria-hidden="true"
          className="mt-0.5 size-4 shrink-0 motion-safe:animate-spin"
        />
        <span>
          <span className="text-ink">{line}</span> PROTOLAB re-derives today&apos;s logic (2 runs).
        </span>
      </p>
    ))
  ) : run.data ? (
    <p>{checkedLine(contract, run.data)}</p>
  ) : null;
  return (
    <>
      {!viewer && (
        <Button
          variant={stalled ? "secondary" : "primary"}
          isPending={run.isPending || reading}
          onPress={() => {
            if (stalled) again();
            else run.mutate();
          }}
        >
          {stalled ? "Try again" : "Run checks"}
        </Button>
      )}
      {run.isError && (
        <p role="alert" className="text-danger basis-full">
          Run checks didn&apos;t start: {messageOf(run.error)}
        </p>
      )}
      {/* Always mounted, so screen readers hear each change; it takes a row only when it says something. */}
      <div role="status" className={status ? "grid basis-full gap-1" : undefined}>
        {status}
      </div>
    </>
  );
}
