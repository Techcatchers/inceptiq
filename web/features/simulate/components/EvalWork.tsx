// One run's own work under a section's score in the Evaluation table:
// Logic, what it cites (EvalOwnWords) and Show the code (that run's to-be, a focusable mono
// region that scrolls sideways); Params and Explanation, that run's own words (EvalOwnWords);
// Edge cases (EvalEdgeCases); Draft, its kind
// tag and "Not applied". Every figure is the API's; the code is untrusted text, shown as text.
import { FlatTag } from "@/ui/flat-tag";
import type { Section } from "../pick-schemas";
import type { CrSimulation } from "../schemas";
import { EvalEdgeCases } from "./EvalEdgeCases";
import { EvalOwnWords } from "./EvalOwnWords";

const KIND = { code: "Code patch", planning_formula: "Formula change" } as const;
const PRE =
  "bg-surface text-mono border-hairline focus-visible:outline-accent mt-2 max-h-80 overflow-auto rounded-md border p-3 font-mono whitespace-pre outline-none focus-visible:outline-2";

export function EvalWork({
  sim,
  system,
  section,
  n,
}: {
  sim: CrSimulation;
  system: string;
  section: Section;
  n: number;
}) {
  const code = sim.runs.find((r) => r.n === n)?.code.find((c) => c.system === system);
  if (section === "params" || section === "explanation")
    return <EvalOwnWords sim={sim} system={system} section={section} n={n} />;
  if (section === "logic")
    return (
      <>
        <EvalOwnWords sim={sim} system={system} section="logic" n={n} />
        {code && (
          <details className="text-meta">
            <summary className="text-ink-muted hover:text-ink min-h-6 cursor-pointer">
              Show the code
            </summary>
            <pre
              tabIndex={0}
              aria-label={`Run ${String(n)}'s code after the change`}
              className={PRE}
            >
              {code.to_be}
            </pre>
          </details>
        )}
      </>
    );
  if (section === "edge_cases") return <EvalEdgeCases sim={sim} system={system} n={n} />;
  // The draft section.
  const draft = code?.draft;
  return draft ? (
    <span className="text-meta text-ink-muted flex flex-wrap items-center gap-2">
      <FlatTag>{KIND[draft.kind]}</FlatTag>
      Not applied
    </span>
  ) : (
    <span className="text-meta text-ink-muted">No draft from this run</span>
  );
}
