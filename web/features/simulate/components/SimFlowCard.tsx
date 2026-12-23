"use client";

// How the change flows on Simulate: the rule from each system's lines in the
// picked run's words, the code path and the traces from the API's flow. View the draft opens the
// system row's change (&code=<system>) and moves focus to the row.
import { crHref } from "@/features/requests/helpers";
import { TextButton } from "@/ui/button";
import { ArrowRight } from "@/ui/icons";
import { useSimulateView } from "../context";
import { pickedRun } from "../flow-view";
import { useDecisionNotes } from "../useDecisionNotes";
import { useUrlState } from "../useUrlState";
import { ChangeFlowCard } from "./ChangeFlowCard";
import { systemRowId } from "../two-runs";

export function SimFlowCard({ untitled }: { untitled?: boolean }) {
  const { cr, sim } = useSimulateView();
  const url = useUrlState();
  const notes = useDecisionNotes(cr.id);
  const flow = sim.flow;
  return (
    <ChangeFlowCard
      untitled={untitled}
      rule={sim.systems.map((s) => ({
        id: s.id,
        label: s.label,
        roles: s.roles,
        today: s.today ?? [],
        after: s.after ?? [],
      }))}
      paths={flow?.paths ?? []}
      trace={flow?.trace ?? []}
      roles={new Map(sim.systems.map((s) => [s.id, s.roles]))}
      scenarios={sim.scenarios}
      tags={{
        open: { href: crHref(cr.id, "conversation"), label: "Open in Conversation" },
        notes,
        params: sim.params,
        scenarios: sim.scenarios,
      }}
      run={pickedRun(
        sim,
        sim.systems.map((s) => s.id),
      )}
      url={url}
      draftAction={(system) => (
        <TextButton
          className="text-meta min-h-6"
          onPress={() => {
            url.set({ code: system, run: null, fn: null, sandbox: null, pane: null });
            requestAnimationFrame(() => {
              const row = document.getElementById(systemRowId(system));
              const still = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
              row?.scrollIntoView({ block: "start", behavior: still ? "instant" : "smooth" });
              row?.focus({ preventScroll: true });
            });
          }}
        >
          View the draft
          <ArrowRight aria-hidden="true" className="size-3.5" />
        </TextButton>
      )}
    />
  );
}
