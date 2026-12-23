"use client";

// Why Try your own didn't run. The sandbox or its worker down (503) and a try past 20 s (504) are calm:
// a neutral row with the reason and Try again, since nothing is wrong with the record. A refusal (409:
// no finished simulation; 422: the record doesn't fit) says why in the danger tone, to fix first.
import { ApiError, messageOf } from "@/lib/api/client";
import { Button } from "@/ui/button";
import { Clock, RotateCcw } from "@/ui/icons";

/** Fixed words for the calm cases: the button already says Try again. */
const CALM: Record<number, string> = {
  503: "The sandbox isn't answering right now.",
  504: "Running this record took longer than 20 seconds.",
};

export function TryError({ error, onRetry }: { error: unknown; onRetry: () => void }) {
  const calm = error instanceof ApiError ? CALM[error.status] : undefined;
  if (!calm)
    return (
      <p role="alert" className="text-danger">
        {messageOf(error)}
      </p>
    );
  return (
    <div
      role="alert"
      className="bg-card border-hairline flex flex-wrap items-center gap-x-3 gap-y-2 rounded-md border px-3 py-2"
    >
      <Clock aria-hidden="true" className="text-ink-muted size-4 shrink-0" />
      <p className="min-w-0 flex-1">{calm} Nothing was stored; your record is still here.</p>
      <Button variant="secondary" onPress={onRetry}>
        <RotateCcw aria-hidden="true" />
        Try again
      </Button>
    </div>
  );
}
