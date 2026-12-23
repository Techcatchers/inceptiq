// The stage's now row, left of its actions (DESIGN.md, The CR stage): a 2rem mark (the agent's while
// it works or when its work is what you act on, else the state's icon on surface-muted), one title-size
// line, and one meta line with its time, relative with the exact time on hover. While running the
// elapsed time sits beside the line instead (the run timer: role="timer", never announced; the start
// in its title and in screen-reader text), counted once a second from `since` in the browser.
import { formatExact, formatRelative } from "@/lib/dates";
import { AgentMark } from "@/ui/agent-mark";
import { metaOf } from "../stage";
import type { CrStage } from "../stage-schemas";
import { StageIcon } from "./StageIcon";
import { StageTimer } from "./StageTimer";

/** The agent's mark while it works or when its work is what you act on; else the state's icon. */
function markOf(stage: CrStage) {
  if (stage.agent && stage.state !== "failed") return <AgentMark agent={stage.agent} />;
  return (
    <span
      aria-hidden="true"
      className="bg-surface-muted text-ink-muted grid size-8 shrink-0 place-items-center rounded-md"
    >
      <StageIcon stage={stage} />
    </span>
  );
}

export function StageNow({ stage, frozen = false }: { stage: CrStage; frozen?: boolean }) {
  const { before, after, time } = metaOf(stage);
  const since = stage.since;
  return (
    <>
      {markOf(stage)}
      <div className="grid min-w-0 gap-0.5">
        <p className="text-title leading-snug font-semibold text-pretty">
          {stage.label}
          {stage.state === "running" && since && <StageTimer since={since} frozen={frozen} />}
        </p>
        {(before || after || time) && (
          <p className="text-meta text-ink-muted leading-snug">
            {before}
            {time && since && (
              <time dateTime={since} title={formatExact(since)}>
                {formatRelative(since)}
              </time>
            )}
            {after}
          </p>
        )}
      </div>
    </>
  );
}
