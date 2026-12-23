// A pick's reasons (at most 3, the API's, de-duplicated across the evaluator's orders), each with its
// scenario tags as links to their Scenarios rows (#sc-S7). A scenario ID never sits inside the text.
import type { Pick } from "../pick-schemas";
import { scenarioRowId } from "../two-runs";

const SCENARIO_TAG =
  "bg-surface-muted text-tag text-ink rounded-sm px-1.5 font-mono font-medium underline decoration-1 underline-offset-2";

export function PickReasons({ reasons }: { reasons: Pick["reasons"] }) {
  if (!reasons.length) return null;
  return (
    <ul className="grid max-w-[80ch] list-disc gap-1 pl-5">
      {reasons.map((r) => (
        <li key={r.text}>
          {r.text}{" "}
          {r.scenarios.map((id) => (
            <a key={id} href={`#${scenarioRowId(id)}`} translate="no" className={SCENARIO_TAG}>
              {id}
            </a>
          ))}
        </li>
      ))}
    </ul>
  );
}
