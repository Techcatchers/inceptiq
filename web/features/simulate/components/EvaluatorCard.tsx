"use client";

// The evaluator's scores: untitled, since its section names
// it. How it scored (blind, both orders), "Overall: Run 2 scored higher · 54 to 49.5, of 60", up to 3
// overall reasons (then Show n more), and How the levels read. With no scores, what that means.
// Reasons are the evaluator's text: shown as text.
import { useState } from "react";
import { TextButton } from "@/ui/button";
import { Card, CardBody } from "@/ui/card";
import { useSimulateView } from "../context";
import { LEVELS, overallWords } from "../eval-words";
import { EvaluatorMissing } from "./EvaluatorMissing";

const SHOWN = 3;

export function EvaluatorCard() {
  const { sim } = useSimulateView();
  const [all, setAll] = useState(false);
  const ev = sim.evaluation;
  const overall = ev?.state === "failed" ? null : ev?.overall;
  if (!overall) return <EvaluatorMissing />;
  const words = overallWords(overall);
  const reasons = all ? overall.reasons : overall.reasons.slice(0, SHOWN);
  const more = overall.reasons.length - SHOWN;
  return (
    <Card>
      <CardBody className="pt-card-y">
        <p className="max-w-[72ch]">
          The evaluator saw the two runs as A and B, never their models, and scored each section on
          fixed levels, twice, with the order swapped. Each score is the mean of the two. It writes
          no code and no figures: every figure is from the sandbox.
        </p>
        <p>
          <strong className="font-semibold">Overall: {words.lead}</strong>{" "}
          <span className="text-meta text-ink-muted tabular-nums">· {words.score}</span>
        </p>
        {reasons.length > 0 && (
          <ul className="grid max-w-[72ch] list-disc gap-1 pl-5">
            {reasons.map((r) => (
              <li key={r}>{r}</li>
            ))}
          </ul>
        )}
        {more > 0 && (
          <TextButton
            className="text-meta justify-self-start"
            aria-expanded={all}
            onPress={() => {
              setAll((now) => !now);
            }}
          >
            {all ? "Show fewer" : `Show ${String(more)} more`}
          </TextButton>
        )}
        <details className="text-meta">
          <summary className="text-ink-muted hover:text-ink min-h-6 cursor-pointer">
            How the levels read
          </summary>
          <dl className="mt-1 grid grid-cols-[auto_minmax(0,1fr)] gap-x-3 gap-y-0.5">
            {LEVELS.map(([n, words]) => (
              <div key={n} className="contents">
                <dt className="font-semibold tabular-nums">{n}</dt>
                <dd>{words}</dd>
              </div>
            ))}
          </dl>
        </details>
      </CardBody>
    </Card>
  );
}
