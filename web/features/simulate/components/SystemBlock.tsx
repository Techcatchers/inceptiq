// One block of a two-run system card (Picked, Change): a hairline above, the label (an h5, meta 500,
// ink-muted) on a 4.5rem column beside its content, stacked under 40rem.
import type { ReactNode } from "react";
import { ProvisionalNote } from "./ProvisionalNote";

export const BLOCK =
  "border-hairline px-card-x grid gap-x-4 gap-y-1 border-t py-4 sm:grid-cols-[4.5rem_minmax(0,1fr)]";
export const BLOCK_LABEL = "text-meta text-ink-muted pt-0.5 font-medium";

export function SystemBlock({
  label,
  children,
  provisional,
}: {
  label: string;
  children: ReactNode;
  /** While the evaluator scores: the Provisional tag under the label (§12.15). */
  provisional?: boolean;
}) {
  return (
    <div className={BLOCK}>
      <div className="grid content-start gap-1">
        <h5 className={BLOCK_LABEL}>{label}</h5>
        {provisional && <ProvisionalNote short />}
      </div>
      {children}
    </div>
  );
}
