"use client";

// The Simulate tab's engine runs (ADR 0004 §6–7): each case of the chosen kind under the behaviour,
// with the threshold and multiplier the person is trying, and under the as-is reading ("Today", as
// modelled until a transaction source exists). The what-if is debounced and never in the URL: it
// isn't a decision (the simulate-contract design). Every figure comes back from the engine.
import { useEffect, useState } from "react";
import type { Behaviour, Example, Payout, Rules } from "./engine-schemas";
import { withThresholds, type CaseKind } from "./helpers";
import { useSimulation } from "./hooks";

const DEBOUNCE_MS = 300;

function useDebounced<T>(value: T): T {
  const [settled, setSettled] = useState(value);
  useEffect(() => {
    const timer = setTimeout(() => {
      setSettled(value);
    }, DEBOUNCE_MS);
    return () => {
      clearTimeout(timer);
    };
  }, [value]);
  return settled;
}

/** The rules of the reading marked as what the systems pay today, if any. */
function asIsRules(examples: Example[]): Rules | null {
  for (const example of examples) {
    const reading = example.readings.find((r) => r.as_is);
    if (reading) return reading.rules;
  }
  return null;
}

export interface CaseRow {
  example: Example;
  /** Under the behaviour, or the thresholds being tried; undefined until the engine answers. */
  mine: number | undefined;
  /** The engine's whole result for `mine`: its flags and variance (S9). */
  minePayout: Payout | undefined;
  /** What the system of record pays, or the as-is reading as modelled. */
  today: number | undefined;
  /** The as-is reading's whole result, when the engine ran it (not a system of record's figure). */
  todayPayout: Payout | undefined;
}

export interface Thresholds {
  threshold_bp: number;
  multiplier_bp: number;
}

export function useCases({
  pid,
  examples,
  behaviour,
  kind,
}: {
  pid: string;
  examples: Example[];
  behaviour: Behaviour;
  kind: CaseKind;
}) {
  const approved = {
    threshold_bp: behaviour.rules.threshold_bp,
    multiplier_bp: behaviour.rules.multiplier_bp,
  };
  const [trying, setTrying] = useState<Thresholds>(approved);
  const settled = useDebounced(trying);
  const cases = examples.filter((e) => e.kind === kind);
  const rules = withThresholds(behaviour.rules, settled.threshold_bp, settled.multiplier_bp);
  const asIs = asIsRules(examples);
  const runs = cases.flatMap((e) => [
    { example_id: e.id, rules },
    ...(asIs && !e.today ? [{ example_id: e.id, rules: asIs }] : []),
  ]);
  const simulation = useSimulation(pid, runs);
  // Results come back in the order of the runs; while a new run is in flight or failed, the last
  // results stay (checked by example, so a different kind's never shows).
  const results = simulation.data?.results;
  const at = (i: number, id: string) =>
    i >= 0 && results?.[i]?.example_id === id ? results[i].payout : undefined;
  const rows = cases.map((example): CaseRow => {
    const mine = at(
      runs.findIndex((r) => r.example_id === example.id && r.rules === rules),
      example.id,
    );
    const modelled = example.today
      ? undefined
      : at(
          runs.findIndex((r) => r.example_id === example.id && r.rules === asIs),
          example.id,
        );
    return {
      example,
      mine: mine?.payout_cents,
      minePayout: mine,
      today: example.today?.payout_cents ?? modelled?.payout_cents,
      todayPayout: modelled,
    };
  });
  const changed =
    trying.threshold_bp !== approved.threshold_bp ||
    trying.multiplier_bp !== approved.multiplier_bp;
  return { rows, simulation, trying, setTrying, approved, changed };
}
