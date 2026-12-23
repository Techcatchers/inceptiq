"use client";

// One scenario of a signed version this contract re-asserts: its
// title and "Was S3 in CR-1042 v2", what was signed (`expected`, frozen at build), what this contract
// asserts, and code's result. Figures are the API's, formatted.
import { InheritedResult } from "@/features/simulate/components/InheritedResult";
import { wasIn } from "@/features/simulate/inherited";
import { Td, Tr } from "@/ui/table";
import { useContractView } from "../context";
import { apart } from "@/lib/numbers";
import { ExactValue } from "@/ui/exact-value";
import { outputFigure, outputNames } from "../helpers";
import type { Inherits } from "../schemas";

export function InheritsRow({
  entry,
  scenario: s,
}: {
  entry: Inherits;
  scenario: Inherits["scenarios"][number];
}) {
  const { contract, sim } = useContractView();
  const [name] = outputNames(contract, sim);
  const v = `v${String(entry.version)}`;
  const figure = (outputs: Record<string, boolean | number | string | null> | undefined) =>
    name && outputs && name in outputs ? outputFigure(name, outputs, sim, contract) : { text: "–" };
  const now = contract.outcomes.find((o) => o.scenario === s.id)?.outputs;
  // Compared side by side: two that round alike while they differ read exact.
  const [signed = { text: "–" }, asserted = { text: "–" }] = apart([
    figure(s.expected),
    figure(now),
  ]);
  return (
    <Tr>
      <Td wide className="min-w-56">
        <span className="block font-medium break-words">
          <span translate="no">{s.id}</span> · {s.title}
        </span>
        <span className="text-meta text-ink-muted block">
          {wasIn(s.signed_id, entry.cr, entry.version)}
        </span>
      </Td>
      <Td label={`Signed in ${v}`} num>
        <span translate="no">
          <ExactValue {...signed} />
        </span>
      </Td>
      <Td label="This contract" num>
        <span
          translate="no"
          className={s.result === "changed" ? "font-medium underline underline-offset-2" : ""}
        >
          <ExactValue {...asserted} />
        </span>
      </Td>
      <Td label="Result" wide>
        <InheritedResult inherited={s} compact />
      </Td>
    </Tr>
  );
}
