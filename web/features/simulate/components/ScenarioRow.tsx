"use client";

// One scenario: its ID and title (a person's words or the model's: shown as text), the kind tag,
// what it exercises with decision tags, Show runs (aria-expanded; &scenario=S7 in the URL), where
// its record came from, then today, after and how the runs agree. On a two-run row
// the record also says whose case it is ("Run 2's case"), the row is an anchor for the
// reasons' scenario tags (#sc-S1), and its cells are PairFigureCells.
import { DecisionTags } from "@/features/contract/components/DecisionTags";
import { TextButton } from "@/ui/button";
import { ChevronDown, ChevronUp } from "@/ui/icons";
import { Td, Tr } from "@/ui/table";
import { useSimulateView } from "../context";
import { askedFor, figures } from "../helpers";
import type { Scenario } from "../schemas";
import { useUrlState } from "../useUrlState";
import { isTwoRun, scenarioRowId } from "../two-runs";
import { FigureCells } from "./FigureCells";
import { PairFigureCells } from "./PairFigureCells";
import { ScenarioRecord } from "./ScenarioRecord";
import { ScenarioRunsRow } from "./ScenarioRunsRow";

const KIND = { normal: "Normal", boundary: "Boundary", exception: "Exception" };

export function ScenarioRow({ scenario: s }: { scenario: Scenario }) {
  const { sim } = useSimulateView();
  const url = useUrlState();
  const open = url.params.get("scenario") === s.id;
  const detail = `runs-${s.id}`;
  const two = isTwoRun(sim);
  return (
    <>
      <Tr>
        <Td wide className="min-w-56">
          <span
            id={two ? scenarioRowId(s.id) : undefined}
            className="block scroll-mt-19 font-medium break-words"
          >
            {s.id} · {s.title}
          </span>
          <span className="mt-1 flex flex-wrap items-center gap-1.5">
            <span className="text-tag bg-surface-muted rounded-sm px-1.5 font-medium">
              {KIND[s.kind]}
            </span>
            {s.exercises.length > 0 && (
              <span className="text-meta text-ink-muted inline-flex items-center gap-1">
                exercises <DecisionTags labels={s.exercises} />
              </span>
            )}
            <TextButton
              className="text-meta"
              aria-label={`${open ? "Hide" : "Show"} runs for ${s.id}`}
              aria-expanded={open}
              aria-controls={open ? detail : undefined}
              onPress={() => {
                url.set({ scenario: open ? null : s.id });
              }}
            >
              {open ? "Hide runs" : "Show runs"}
              {open ? (
                <ChevronUp aria-hidden="true" className="size-3.5" />
              ) : (
                <ChevronDown aria-hidden="true" className="size-3.5" />
              )}
            </TextButton>
          </span>
        </Td>
        <ScenarioRecord scenario={s} two={two} />
        {two ? (
          <PairFigureCells cells={sim.cells} scenario={s.id} />
        ) : (
          <FigureCells f={figures(sim, sim.cells, s.id)} asked={askedFor(sim, s)} />
        )}
      </Tr>
      {open && <ScenarioRunsRow id={detail} scenario={s} />}
    </>
  );
}
