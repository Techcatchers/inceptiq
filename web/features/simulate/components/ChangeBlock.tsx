"use client";

// A system card's Change block: the shown run's draft kind as a flat
// tag, whose draft ("Run 2's draft", "until D3 is answered" on an open close call) and "Not applied",
// then View code (or View formula), which opens the change itself, the before/after diff
// (SystemChange, on that run alone, in the URL as &code=<system>). A consumer has no change and no
// View button; a run that wrote none says the change is described above. View sandbox code follows
// it in the system card, for everyone.
import { Button } from "@/ui/button";
import { FlatTag } from "@/ui/flat-tag";
import { ChevronDown, CircleDashed } from "@/ui/icons";
import { cn } from "@/ui/cn";
import { useSimulateView } from "../context";
import { codeRuns } from "../helpers";
import type { Pick } from "../pick-schemas";
import type { System } from "../schemas";
import { draftWhose, labelOf, noChangeWords, shownRun } from "../two-runs";
import { useUrlState } from "../useUrlState";
import { SystemChange } from "./SystemChange";

const KIND = { code: "Code patch", planning_formula: "Formula change" } as const;
const VIEW = { code: "View code", planning_formula: "View formula" } as const;

export function ChangeBlock({ system, pick }: { system: System; pick: Pick }) {
  const { sim } = useSimulateView();
  const url = useUrlState();
  const runs = codeRuns(sim, system.id);
  const n = shownRun(pick);
  const mine = runs.filter((r) => r.index + 1 === n);
  const draft = mine[0]?.draft ?? null;
  const open = url.params.get("code") === system.id;
  const panel = `change-${system.id}`;
  const target = system.roles.includes("change_target");
  const whose = draftWhose(pick, labelOf(sim, system.id));
  return (
    <div className="grid min-w-0 gap-3">
      {!target ? (
        <p className="text-meta text-ink-muted">{noChangeWords(sim, system)}</p>
      ) : !draft ? (
        <p className="text-meta text-ink-muted inline-flex items-center gap-1.5">
          <CircleDashed aria-hidden="true" className="size-3.5 shrink-0" />
          No draft: the change is described above
        </p>
      ) : (
        <>
          <p className="text-meta text-ink-muted flex flex-wrap items-center gap-x-2 gap-y-1">
            <FlatTag>{KIND[draft.kind]}</FlatTag>
            <span>{whose} · Not applied</span>
          </p>
          <Button
            variant="secondary"
            className="justify-self-start"
            aria-expanded={open}
            aria-controls={open ? panel : undefined}
            onPress={() => {
              url.set({ code: open ? null : system.id, run: null, fn: null });
            }}
          >
            {VIEW[draft.kind]}
            <ChevronDown
              aria-hidden="true"
              className={cn(
                "transition-transform motion-reduce:transition-none",
                open && "rotate-180",
              )}
            />
          </Button>
          {open && (
            <div id={panel} className="border-hairline overflow-hidden rounded-md border">
              <SystemChange system={system} runs={mine} at={0} onPick={() => undefined} />
            </div>
          )}
        </>
      )}
    </div>
  );
}
