// How the figures were chosen, on a contract pinned to a two-run
// simulation: the run chips (each with the systems it was picked for, by alias, never a vendor),
// then System · Run · How · Why from `ContractOut.picks`, read from the pinned simulation and never
// copied, and, when there's a close call, a note on what happens to one nobody chose. Every score is the API's.
import { AgentMark } from "@/ui/agent-mark";
import { Card, CardFooter, CardHeader, CardTitle } from "@/ui/card";
import { cn } from "@/ui/cn";
import { Table, TBody, Th, THead } from "@/ui/table";
import { andList } from "@/features/requests/question-words";
import type { Contract } from "../schemas";
import { PickRow } from "./PickRow";

export function PicksCard({ contract }: { contract: Contract }) {
  const label = (id: string) => contract.systems.find((s) => s.id === id)?.label ?? id;
  const nobody = contract.picks.filter((p) => p.left_out);
  // The note is about close calls: none, no note.
  const calls = contract.picks.some((p) => p.verdict === "close_call");
  return (
    <Card>
      <CardHeader>
        <AgentMark agent="PACTIQ" />
        <CardTitle>How the figures were chosen</CardTitle>
        <span className="text-meta text-ink-muted ml-auto">from {contract.simulation_id}</span>
      </CardHeader>
      <ul aria-label="The runs" className="px-card-x flex flex-wrap gap-2 pt-3 pb-4">
        {contract.runs.map((r) => (
          <li
            key={r.label}
            // DESIGN.md's run-chip, or run-chip-unpicked (ink-muted) for a run picked for nothing.
            className={cn(
              "bg-surface-muted text-meta inline-flex cursor-default flex-wrap items-center gap-x-1.5 rounded-sm px-2 py-0.5",
              r.picked_for.length ? "text-ink" : "text-ink-muted",
            )}
          >
            <strong className="font-semibold">{r.label}</strong>
            <code translate="no" className="text-ink-muted font-mono">
              {r.model}
            </code>
            <span>
              ·{" "}
              {r.picked_for.length
                ? `picked for ${andList(r.picked_for.map(label))}`
                : "picked for nothing"}
            </span>
          </li>
        ))}
      </ul>
      <Table
        caption="Each system's run, how it was chosen, and why"
        className="border-hairline border-t"
      >
        <THead>
          <Th>System</Th>
          <Th>Run</Th>
          <Th>How</Th>
          <Th>Why</Th>
        </THead>
        <TBody>
          {contract.picks.map((p) => (
            <PickRow key={p.system} pick={p} contract={contract} />
          ))}
        </TBody>
      </Table>
      {calls && (
        <CardFooter>
          <span className="text-meta text-ink-muted max-w-[72ch]">
            {nobody.length
              ? `${andList(nobody.map((p) => label(p.system)))}: a close call nobody chose, so its differing cases are left out of the contract with "Close call" as the reason, shown to every signer.`
              : `Left unanswered after the round, a close call's cases would be left out of the contract with "Close call" as the reason, shown to every signer.`}
          </span>
        </CardFooter>
      )}
    </Card>
  );
}
