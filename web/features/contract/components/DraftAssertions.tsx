// A system's assertions on its drafts card (DESIGN.md, Drafts card): in the app's own terms, each
// line rendered by code with its expected values from the runs' majority, or on a two-run contract
// (one with picks) from each system's picked run.
import { cn } from "@/ui/cn";
import { useContractView } from "../context";
import type { ContractSystem } from "../schemas";
import { PRE, TAG } from "./draft-styles";

const ASSERTS: Record<ContractSystem["kind"], string> = {
  code: "Unit tests",
  planning: "Check line item and expected cell values",
  database: "Check query · must return 0 rows",
};

export function DraftAssertions({
  id,
  system,
  assertions,
}: {
  id: string;
  system: ContractSystem;
  assertions: ContractSystem["assertions"];
}) {
  const { contract } = useContractView();
  if (assertions.length === 0) return null;
  const from = contract.picks.length ? "each system's picked run" : "the runs' majority";
  return (
    <section
      aria-labelledby={`${id}-a`}
      className="border-hairline pb-card-y grid gap-3 border-t pt-3"
    >
      <h3 id={`${id}-a`} className="px-card-x font-semibold">
        Assertions
      </h3>
      <p className="px-card-x text-meta text-ink-muted flex flex-wrap items-center gap-2">
        <span className={TAG}>{ASSERTS[system.kind]}</span>
        {assertions.length} · expected values from {from}
      </p>
      <pre
        tabIndex={0}
        role="region"
        aria-label={`${ASSERTS[system.kind]} for ${system.label}`}
        className={cn(PRE, "whitespace-pre")}
      >
        <code>{assertions.map((a) => a.text).join("\n")}</code>
      </pre>
    </section>
  );
}
