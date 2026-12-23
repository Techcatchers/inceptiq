// An entry's findings (DESIGN.md, Simulate's Findings, not errors): code-made counts in a neutral
// surface-muted box with Info, "Links to check". Never a warning colour: a finding is for a dev to
// look at, not a failure.
import { Info } from "@/ui/icons";
import { findingText } from "../helpers";
import type { KbEntry } from "../schemas";

export function Findings({ findings }: { findings: KbEntry["findings"] }) {
  if (findings.length === 0) return null;
  return (
    <section
      aria-labelledby="kb-findings"
      className="bg-surface-muted grid grid-cols-[auto_minmax(0,1fr)] gap-x-3 gap-y-1 rounded-md px-4 py-3"
    >
      <Info aria-hidden="true" className="text-ink-muted mt-0.5 size-4" />
      <h2 id="kb-findings" className="font-semibold">
        Links to check
      </h2>
      <ul className="col-start-2 grid max-w-[64ch] gap-1">
        {findings.map((f) => (
          <li key={`${f.kind}-${f.direction}`}>{findingText(f)}</li>
        ))}
      </ul>
    </section>
  );
}
