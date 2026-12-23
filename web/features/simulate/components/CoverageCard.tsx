// Cases and coverage: untitled, since its section names it. Per
// case: who wrote it, whether it adds a case or repeats another (with up to 2 of the evaluator's
// reasons), and whether Combined shows it. Advisory: a case the runs disagree on is never dropped.
import { Card } from "@/ui/card";
import { FlatTag } from "@/ui/flat-tag";
import { Check, Copy } from "@/ui/icons";
import { Table, TBody, Td, Th, THead, Tr } from "@/ui/table";
import type { CrSimulation } from "../schemas";
import { caseTag } from "../two-runs";

const MAX_REASONS = 2;

export function CoverageCard({ sim }: { sim: CrSimulation }) {
  const rows = sim.evaluation?.coverage ?? [];
  const by = new Map(sim.scenarios.map((s) => [s.id, s]));
  if (!rows.length)
    return (
      <Card>
        <p className="px-card-x py-card-y text-ink-muted">
          No coverage came back: every case shows in Combined.
        </p>
      </Card>
    );
  return (
    <Card>
      <Table caption="Each case, who wrote it, and whether it adds coverage">
        <THead>
          <Th>Case</Th>
          <Th>Written by</Th>
          <Th>Coverage</Th>
          <Th>In Combined</Th>
        </THead>
        <TBody>
          {rows.map((c) => {
            const s = by.get(c.scenario);
            const tag = s ? caseTag(s.by) : null;
            return (
              <Tr key={c.scenario}>
                <Td wide>
                  <span className="font-medium">
                    {c.scenario}
                    {s ? ` · ${s.title}` : ""}
                  </span>
                </Td>
                <Td label="Written by">{tag ? <FlatTag quiet>{tag}</FlatTag> : "Your record"}</Td>
                <Td label="Coverage">
                  <span className="inline-flex items-center gap-1">
                    {c.verdict === "keep" ? (
                      <Check aria-hidden="true" className="text-ink-muted size-3.5" />
                    ) : (
                      <Copy aria-hidden="true" className="text-ink-muted size-3.5" />
                    )}
                    {c.verdict === "keep" ? "Adds a case" : `Repeats ${c.of ?? "another"}`}
                  </span>
                  {c.reasons.slice(0, MAX_REASONS).map((r) => (
                    <span key={r} className="text-meta text-ink-muted block max-w-[48ch]">
                      {r}
                    </span>
                  ))}
                </Td>
                <Td label="In Combined">
                  {c.in_combined ? "Yes" : "No: a duplicate with the same results"}
                </Td>
              </Tr>
            );
          })}
        </TBody>
      </Table>
    </Card>
  );
}
