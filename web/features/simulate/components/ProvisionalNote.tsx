// "Provisional · The evaluator is choosing which run to use" (ADR 0012 §12.15): on each block that
// depends on the pick while the evaluator scores, in the Stale chip's place, as a flat tag (a label,
// never a button) and its words. `short` is the tag alone, for a block label column; the words stay
// for screen readers.
import { FlatTag } from "@/ui/flat-tag";
import { PROVISIONAL } from "../evaluating";

export function ProvisionalNote({ short }: { short?: boolean }) {
  return (
    <span className="text-meta text-ink-muted flex flex-wrap items-center gap-x-1.5 gap-y-0.5">
      <FlatTag>Provisional</FlatTag>
      <span className={short ? "sr-only" : undefined}>
        {short
          ? `, ${PROVISIONAL}`
          : `${PROVISIONAL.charAt(0).toUpperCase()}${PROVISIONAL.slice(1)}`}
      </span>
    </span>
  );
}
