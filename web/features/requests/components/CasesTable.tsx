// The harder cases as a table: each case under the behaviour (or the thresholds being tried) next to
// what's paid today, and the decisions it exercises. "Same", "No flag" (S9) or the other figure, never
// colour alone. A credit posted after the payout shows its flagged variance under the payout.
import { formatEngineUsd } from "@/lib/numbers";
import { StatusLabel } from "@/ui/status-label";
import { Table, TBody, Td, Th, THead, Tr } from "@/ui/table";
import { varianceLine, type CaseKind } from "../helpers";
import type { CaseRow } from "../useCases";

/** Today next to the behaviour: "Same", "No flag" (the same amount, but S9's variance unflagged), or
 * today's figure. "–" until both are in. */
function compared(mine: number | undefined, theirs: number | undefined, unflagged: boolean) {
  if (theirs === undefined || mine === undefined) return "–";
  if (theirs !== mine)
    return <StatusLabel tone="bad">{formatEngineUsd(theirs)} · differs</StatusLabel>;
  if (unflagged) return <StatusLabel tone="bad">No flag</StatusLabel>;
  return (
    <StatusLabel tone="ok" className="text-ink-muted">
      Same
    </StatusLabel>
  );
}

export function CasesTable({
  kind,
  rows,
  changed,
  labelOf,
}: {
  kind: CaseKind;
  rows: CaseRow[];
  changed: boolean;
  labelOf: (key: string) => string;
}) {
  // "Today" is the system of record's when a plugin has read it, else the as-is reading, as modelled.
  const todayLabel = rows.some((r) => !r.example.today) ? "Today (as modelled)" : "Today";
  const cases = { rows, changed };
  return (
    <Table caption={`${kind} cases`}>
      <THead>
        <Th>Case</Th>
        <Th num>{cases.changed ? "With your thresholds" : "Under the behaviour"}</Th>
        <Th num>{todayLabel}</Th>
        <Th>Decisions</Th>
      </THead>
      <TBody>
        {cases.rows.map(({ example: e, mine, minePayout, today: theirs, todayPayout }) => {
          const variance = minePayout && varianceLine(minePayout);
          // S9: the same amount, but today's run raises no flag for the late credit.
          const unflagged =
            Boolean(variance) && todayPayout !== undefined && !varianceLine(todayPayout);
          return (
            <Tr key={e.id}>
              <Td label="Case" wide className="pl-card-x">
                <span className="block font-semibold">{e.title}</span>
                <span className="text-meta text-ink-muted font-mono">{e.id}</span>
              </Td>
              <Td label={cases.changed ? "With your thresholds" : "Under the behaviour"} num>
                {mine === undefined ? "–" : formatEngineUsd(mine)}
                {variance && (
                  <span className="text-meta text-ink-muted block whitespace-normal">
                    <span className="sr-only">stays paid · </span>
                    {variance}
                  </span>
                )}
              </Td>
              <Td label={todayLabel} num>
                {compared(mine, theirs, unflagged)}
                {e.today && (
                  <span className="text-meta text-ink-muted block">read from {e.today.source}</span>
                )}
              </Td>
              <Td label="Decisions" className="pr-card-x">
                <span className="flex flex-wrap gap-1">
                  {e.exercises.map((k) => (
                    <span
                      key={k}
                      className="text-tag bg-surface-muted rounded-sm px-1.5 py-0.5 font-mono font-medium"
                    >
                      {labelOf(k)}
                    </span>
                  ))}
                </span>
              </Td>
            </Tr>
          );
        })}
      </TBody>
    </Table>
  );
}
