"use client";

// A system card's Picked block: which run's figures, logic and
// flow show, and why, from the API's pick: "Run 2 · higher on logic, params and edge cases · scored
// 11.5 to 7, of 12", at most 3 reasons with their scenario tags (links to the Scenarios rows), then
// See both runs' scores (Evaluation, at this system). An open close call reads "Nothing yet" and
// links to its card; one run names the gate the other run failed. No pick is made here.
import { TextButton } from "@/ui/button";
import { ArrowRight } from "@/ui/icons";
import { useSimulateView } from "../context";
import { isEvaluating } from "../evaluating";
import type { Pick } from "../pick-schemas";
import { evalSystemId, pickWords, scored, shownRun, SUBSTANCE_TITLE } from "../two-runs";
import { useUrlState } from "../useUrlState";
import { PickNotes } from "./PickNotes";
import { PickReasons } from "./PickReasons";

/** Switch to Evaluation, then bring this system's scores to just under the section bar. */
function useSeeScores(system: string) {
  const url = useUrlState();
  return () => {
    url.set({ view: "evaluation", code: null, sandbox: null, pane: null });
    // The view renders after the URL changes: look for the heading for a few frames.
    let frames = 30;
    const land = () => {
      const el = document.getElementById(evalSystemId(system));
      if (!el) {
        frames -= 1;
        if (frames > 0) requestAnimationFrame(land);
        return;
      }
      const still = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
      el.scrollIntoView({ block: "start", behavior: still ? "instant" : "smooth" });
      el.focus({ preventScroll: true });
    };
    requestAnimationFrame(land);
  };
}

export function PickBlock({ pick }: { pick: Pick }) {
  const { sim } = useSimulateView();
  const see = useSeeScores(pick.system);
  const words = pickWords(pick);
  // While the evaluator scores, this is code's provisional pick: no reasons, notes or scores yet.
  if (isEvaluating(sim))
    return (
      <p>
        <span className="font-semibold">Run {shownRun(pick)} for now</span>
        <span className="text-meta text-ink-muted"> · the evaluator is choosing</span>
      </p>
    );
  return (
    <div className="grid min-w-0 gap-2">
      <p>
        <span className="font-semibold">{words.lead}</span>
        {words.meta && (
          <span className="text-meta text-ink-muted" title={SUBSTANCE_TITLE}>
            {" "}
            · {words.meta}
          </span>
        )}
      </p>
      <PickNotes sim={sim} pick={pick} />
      <PickReasons reasons={pick.reasons} />
      {scored(sim) && pick.verdict !== "single" && (
        <TextButton className="text-meta justify-self-start" onPress={see}>
          See both runs&apos; scores
          <ArrowRight aria-hidden="true" className="size-3.5" />
        </TextButton>
      )}
    </div>
  );
}
