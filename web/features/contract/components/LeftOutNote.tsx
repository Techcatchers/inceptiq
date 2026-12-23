"use client";

// The left-out note on a Sign card (DESIGN.md): dashed border-strong with Split, naming a scenario the
// runs disagree on, that it isn't in what's signed, and why; See why opens Scenarios.
import { Split } from "@/ui/icons";
import { useContractView } from "../context";
import { scenarioTitle } from "../helpers";
import { ContractLink } from "./ContractLink";
import { LEFT_OUT } from "./LeftOutCard";

export function LeftOutNote({ scenario, reason }: { scenario: string; reason: string }) {
  const { sim } = useContractView();
  return (
    <div className="border-border-strong flex items-start gap-2 rounded-md border border-dashed p-3">
      <Split aria-hidden="true" className="text-warning mt-0.5 size-4 shrink-0" />
      <p>
        <strong className="font-semibold">One scenario isn&apos;t in what you sign:</strong>{" "}
        {scenarioTitle(scenario, sim)}. {reason}{" "}
        <ContractLink tab="scenarios" focus={LEFT_OUT}>
          See why
        </ContractLink>
      </p>
    </div>
  );
}
