// The evidence list (DESIGN.md evidence-row): for each figure, its formula in
// mono, then what it read, then the engine's run line. A row is a link target (`id`): it's on surface
// while targeted, so following a payout's link lands on its working.
// The label column fits a reading letter (A) or a deal ID (DL-4471).
import type { ReactNode } from "react";

export interface EvidenceRow {
  id: string;
  label: ReactNode;
  formula: ReactNode;
  /** What the step read: policy versions, deal and credit IDs. */
  sources: string[];
  run?: ReactNode;
}

export function EvidenceList({ rows }: { rows: EvidenceRow[] }) {
  return (
    <ol className="grid gap-2">
      {rows.map((row) => (
        <li
          key={row.id}
          id={row.id}
          tabIndex={-1}
          className="target:bg-surface focus:bg-surface grid scroll-mt-24 grid-cols-[minmax(1.5rem,auto)_minmax(0,1fr)] gap-x-2 gap-y-1 rounded-md px-3 py-2 outline-none"
        >
          <span className="font-semibold">{row.label}</span>
          <span className="text-mono font-mono break-words">{row.formula}</span>
          <span className="text-meta text-ink-muted col-start-2 flex flex-wrap gap-x-3 gap-y-1">
            {row.sources.map((source) => (
              <span key={source}>{source}</span>
            ))}
            {row.run && <span>{row.run}</span>}
          </span>
        </li>
      ))}
    </ol>
  );
}
