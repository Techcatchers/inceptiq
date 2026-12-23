"use client";

// How the change flows on the contract's Overview: The rule and The code path
// from the pinned simulation's flow (`ContractOut.flow`), as on Simulate. "In the flow" (a systems-
// touched row) outlines that system's code path and switches to it. View the draft opens Drafts.
// Decision tags read this version's own decisions (what was signed, not today's conversation), and its
// params give the Assumed tags.
import { useEffect, useRef } from "react";
import { ChangeFlowCard } from "@/features/simulate/components/ChangeFlowCard";
import { pickedRun } from "@/features/simulate/flow-view";
import { ArrowRight } from "@/ui/icons";
import { useContractView, useFocusTarget } from "../context";
import { contractHref, personName } from "../helpers";
import type { Contract } from "../schemas";
import { ContractLink } from "./ContractLink";

export const FLOW_CARD = "flow";

/** The version's decisions, by label, for its decision tags. */
const notesOf = (contract: Contract, people: Parameters<typeof personName>[0]) =>
  new Map(
    contract.decisions.map((d) => [
      d.label,
      {
        question: d.question,
        answer: d.value,
        by: personName(people, d.decided_by),
        at: d.decided_at,
      },
    ]),
  );

export function FlowCard() {
  const { id, contract, sim, people, params, setParams, outlined } = useContractView();
  useFocusTarget(FLOW_CARD);
  const paths = contract.flow?.paths ?? [];
  const roles = new Map(contract.systems.map((s) => [s.id, s.roles]));
  const pointed = outlined !== null && paths.some((p) => p.system_id === outlined);
  // Once per new outline: a later tab change or view switch is the person's.
  const switched = useRef<string | null>(null);
  useEffect(() => {
    if (!pointed || switched.current === outlined) return;
    switched.current = outlined;
    if (params.get("flow") !== "code") setParams({ flow: "code" });
  });
  return (
    <ChangeFlowCard
      id={FLOW_CARD}
      rule={paths.map((p) => ({
        id: p.system_id,
        label: p.label,
        roles: roles.get(p.system_id) ?? [],
        today: p.today,
        after: p.after,
      }))}
      paths={paths}
      trace={contract.flow?.trace ?? []}
      roles={roles}
      scenarios={sim?.scenarios ?? []}
      tags={{
        open: { href: contractHref(id, "decisions"), label: "Open in Decisions" },
        notes: notesOf(contract, people),
        params: contract.params,
        scenarios: sim?.scenarios ?? [],
      }}
      run={pickedRun(
        sim,
        paths.map((p) => p.system_id),
      )}
      url={{ params, set: setParams }}
      outlined={outlined}
      draftAction={() => (
        <ContractLink tab="drafts" className="text-meta inline-flex items-center gap-1">
          View the draft
          <ArrowRight aria-hidden="true" className="size-3.5" />
        </ContractLink>
      )}
    />
  );
}
