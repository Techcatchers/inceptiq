"use client";

// Your tried records (DESIGN.md, Try your own): each with "Tried by you", today, after and how the
// runs agree, since every run's code ran on it, then Keep this scenario (an editor's, in business
// review or sign-off, with the run finished and current; nobody else sees a disabled one). At the cap,
// Keep is disabled with its reason beside it. The title is the person's words: shown as text.
import { Button } from "@/ui/button";
import { Plus } from "@/ui/icons";
import { ProvenanceBadge } from "@/ui/provenance-badge";
import { Table, TBody, Td, Th, THead, Tr } from "@/ui/table";
import { useSimulateView, type Tried } from "../context";
import { afterLabel, figures, KEEP_CAP, keepsIn, keptCount } from "../helpers";
import { isTwoRun } from "../two-runs";
import { FigureCells } from "./FigureCells";
import { PairFigureCells } from "./PairFigureCells";

export function TriedTable({
  tried,
  keeping,
  onKeep,
}: {
  tried: Tried[];
  /** The record whose Keep is under way. */
  keeping: string | null;
  onKeep: (t: Tried) => void;
}) {
  const { cr, sim, edit, running, stale } = useSimulateView();
  const keeps = edit && keepsIn(cr.status) && !running && !stale;
  const full = keptCount(sim) >= KEEP_CAP;
  return (
    <Table caption="Your records and their results" className="border-hairline border-t">
      <THead>
        <Th>Your record</Th>
        <Th>Record</Th>
        <Th num>Today</Th>
        <Th num>{afterLabel(sim)}</Th>
        <Th>Runs</Th>
      </THead>
      <TBody>
        {tried.map((t) => (
          <Tr key={t.n}>
            <Td wide className="min-w-56">
              <span className="grid justify-items-start gap-2">
                <span className="font-medium break-words">
                  {t.n} · {t.title}
                </span>
                {keeps && (
                  <span className="flex flex-wrap items-center gap-x-3 gap-y-1">
                    <Button
                      variant="secondary"
                      isDisabled={full}
                      aria-label={`Keep this scenario, ${t.n}`}
                      isPending={keeping === t.n}
                      onPress={() => {
                        onKeep(t);
                      }}
                    >
                      <Plus aria-hidden="true" />
                      Keep this scenario
                    </Button>
                    {full && (
                      <span className="text-meta text-ink-muted">
                        {KEEP_CAP} of {KEEP_CAP} kept. Remove one from Scenarios to keep another.
                      </span>
                    )}
                  </span>
                )}
              </span>
            </Td>
            <Td label="Record">
              <ProvenanceBadge kind="tried" />
            </Td>
            {isTwoRun(sim) ? (
              <PairFigureCells cells={t.cells} scenario={t.cells[0]?.scenario ?? ""} />
            ) : (
              <FigureCells f={figures(sim, t.cells, t.cells[0]?.scenario ?? "")} />
            )}
          </Tr>
        ))}
      </TBody>
    </Table>
  );
}
