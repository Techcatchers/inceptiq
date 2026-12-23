"use client";

// Evaluation: the evaluator's scores (EvaluatorCard), each
// system's scores for Run 1 and Run 2 with the reasons and each run's own work (the run filter first,
// under 55rem only), and Cases and coverage. Every score and reason is the API's.
import { useSimulateView } from "../context";
import { evaluatedSystems, sectionId } from "../two-runs";
import { useUrlState } from "../useUrlState";
import { CoverageCard } from "./CoverageCard";
import { EvalSystemCard } from "./EvalSystemCard";
import { EvaluatorCard } from "./EvaluatorCard";
import { RunFilter } from "./RunFilter";
import { SimSection } from "./SimSection";

export function EvaluationView() {
  const { sim } = useSimulateView();
  const url = useUrlState();
  const only = url.params.get("run") === "2" ? 2 : 1;
  const ev = sim.evaluation;
  const meta =
    ev?.state === "one_order"
      ? "Scored in one order only; the swap check didn't come back"
      : ev?.state === "ok"
        ? "scored blind, in both orders"
        : undefined;
  const scoredSystems = evaluatedSystems(sim);
  const coverage = ev?.coverage ?? [];
  const dupes = coverage.filter((c) => c.verdict === "duplicate").length;
  return (
    <>
      <SimSection
        id={sectionId("scores")}
        title="The evaluator's scores"
        meta={meta}
        purpose="Who scored higher overall, and how the levels read."
        deep
      >
        <EvaluatorCard />
      </SimSection>
      <SimSection
        id={sectionId("systems")}
        title="Systems"
        count={scoredSystems.length}
        purpose="Each section's score for Run 1 and Run 2, with the reasons and each run's own work."
        deep
      >
        {sim.runs.length > 1 && <RunFilter sim={sim} only={only} />}
        {scoredSystems.map((s) => (
          <EvalSystemCard key={s.id} system={s} only={only} />
        ))}
      </SimSection>
      <SimSection
        id={sectionId("coverage")}
        title="Cases and coverage"
        meta={
          coverage.length
            ? `${String(coverage.length)} cases${dupes ? ` · ${String(dupes)} ${dupes === 1 ? "duplicate" : "duplicates"}` : ""}`
            : undefined
        }
        purpose="Whether each case adds something, or repeats another. Advisory: a case the runs disagree on is never dropped."
        deep
      >
        <CoverageCard sim={sim} />
      </SimSection>
    </>
  );
}
