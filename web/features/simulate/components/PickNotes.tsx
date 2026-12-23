// The Picked block's notes: on an open close call, how many cases the runs read differently (a link to
// its close-call card) and, with no scores, whose lines show for now; on one run, the gate the other
// run failed there, in code's words.
import { Ban } from "@/ui/icons";
import { TextLink } from "@/ui/link";
import type { Pick } from "../pick-schemas";
import type { CrSimulation } from "../schemas";
import { cellsFor, closeCallId, isOpenCall, labelOf, oneRun, scored, shownRun } from "../two-runs";

/** The other run's failed gate on this system, in code's words: the one-run finding. */
function refusal(sim: CrSimulation, p: Pick): string | null {
  // One run alone: the summary's finding says why, once, not on every system.
  if (p.verdict !== "single" || oneRun(sim)) return null;
  const other = sim.runs.find((r) => r.n !== p.run);
  const failed = other?.systems?.find((s) => s.system === p.system)?.checks.find((c) => !c.ok);
  return failed?.detail ?? other?.failure?.words ?? null;
}

export function PickNotes({ sim, pick }: { sim: CrSimulation; pick: Pick }) {
  const open = isOpenCall(pick);
  const n = cellsFor(sim, pick.system).filter((c) => c.two === "close_call").length;
  const why = refusal(sim, pick);
  const provisional = open && !scored(sim) ? shownRun(pick) : null;
  return (
    <>
      {open && n > 0 && (
        <p className="text-meta text-ink-muted">
          The runs read it differently on {n} {n === 1 ? "case" : "cases"}.{" "}
          <TextLink href={`#${closeCallId(pick.system)}`}>Compare the two readings</TextLink>
        </p>
      )}
      {provisional !== null && (
        <p className="text-meta text-ink-muted">
          Run {provisional}&apos;s lines show for now, because it passed more checks.
        </p>
      )}
      {why && (
        <p className="bg-surface border-hairline flex max-w-[80ch] items-start gap-2 rounded-md border px-3 py-2">
          <Ban aria-hidden="true" className="text-ink-muted mt-0.5 size-4 shrink-0" />
          <span className="min-w-0">
            <strong className="font-semibold">Refused: out for {labelOf(sim, pick.system)}.</strong>{" "}
            {why}. The evaluator didn&apos;t see that run here.
          </span>
        </p>
      )}
    </>
  );
}
