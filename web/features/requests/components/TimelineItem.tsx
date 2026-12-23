// One Timeline row, on one grid for every row: the time · who · what · the
// stage's time. The time shows only where it changes from the row above (screen readers hear every
// row's); the exact moment is on hover. A stage carries its status at 500 and how long the request
// stayed in it, right-aligned, with its start and end on hover; a wait on people has a Clock, its
// words and a surface band. Under a 34rem card the time moves above the line.
import { useContext } from "react";
import { formatExact } from "@/lib/dates";
import { AgentMark } from "@/ui/agent-mark";
import { Avatar } from "@/ui/avatar";
import { cn } from "@/ui/cn";
import { Clock } from "@/ui/icons";
import { statusOf } from "../helpers";
import type { TimelineRow, Who } from "../timeline-rows";
import { Duration } from "./Duration";
import { StepLine } from "./StepLine";
import { TimelineContext } from "./timeline-context";

type Props = {
  row: TimelineRow;
  relative: string;
  /** False when the row above reads the same time. */
  showTime: boolean;
  estimate: boolean;
  owner: string | null;
  ref?: (el: HTMLLIElement | null) => void;
};

function whoMark(who: Who) {
  return who.kind === "agent" ? (
    <AgentMark agent={who.agent} size="sm" />
  ) : (
    <Avatar name={who.name} size="sm" />
  );
}

function stageMark(row: TimelineRow & { kind: "stage" }) {
  if (row.waiting)
    return (
      <span role="img" aria-label="Waiting on people" className="text-ink">
        <Clock aria-hidden="true" className="size-4" />
      </span>
    );
  return (
    <span role="img" aria-label="INCEPTIQ working">
      <AgentMark agent={row.agent} size="sm" />
    </span>
  );
}

function what({ row, estimate, owner }: Pick<Props, "row" | "estimate" | "owner">) {
  if (row.kind === "step")
    return <StepLine step={row.step} estimate={estimate} owner={owner} stoppedBy={row.stoppedBy} />;
  if (row.kind === "event") return <p className="text-pretty">{row.text}</p>;
  return (
    <>
      <p className="font-medium text-pretty">{statusOf(row.stage.status).label}</p>
      {row.detail && (
        <p className="text-meta text-ink-muted max-w-[66ch] text-pretty">{row.detail}</p>
      )}
    </>
  );
}

/** A closing stage (approved for development, and on): it starts where the request's clock stopped,
 * so it has no time of its own; the header's "Took" is the request's. */
const closing = (row: TimelineRow & { kind: "stage" }, closedAt: string | null) =>
  closedAt !== null && new Date(row.stage.started_at).getTime() >= new Date(closedAt).getTime();

function stageTime(row: TimelineRow & { kind: "stage" }) {
  const { started_at: from, ended_at: to } = row.stage;
  return (
    <span
      title={`${formatExact(from)} to ${to ? formatExact(to) : "now"}`}
      className="col-start-4 pt-px text-right font-medium whitespace-nowrap tabular-nums @max-[34rem]:col-start-3 @max-[34rem]:row-start-2"
    >
      <Duration seconds={row.stage.seconds} />
      {!to && <span className="text-meta text-ink-muted block font-normal">so far</span>}
    </span>
  );
}

export function TimelineItem({ row, relative, showTime, estimate, owner, ref }: Props) {
  const { closedAt } = useContext(TimelineContext);
  return (
    <li
      ref={ref}
      tabIndex={ref ? -1 : undefined}
      className={cn(
        "px-card-x border-hairline grid grid-cols-[6.5rem_1.5rem_minmax(0,1fr)_6.5rem] items-start gap-x-3 gap-y-0.5 border-t py-2.5 outline-none first:border-t-0",
        // The first row Show more revealed takes focus: its ring is the accent's, inside the card.
        "focus-visible:outline-accent focus-visible:outline-2 focus-visible:-outline-offset-2",
        "@max-[34rem]:grid-cols-[1.5rem_minmax(0,1fr)_5.25rem] @max-[34rem]:gap-x-2.5",
        row.kind === "stage" && row.waiting && "bg-surface",
      )}
    >
      <time
        dateTime={row.at}
        title={formatExact(row.at)}
        className={cn(
          "text-meta text-ink-muted pt-0.5 whitespace-nowrap @max-[34rem]:col-[2/-1] @max-[34rem]:row-start-1 @max-[34rem]:pt-0",
          !showTime && "sr-only",
        )}
      >
        {relative}
      </time>
      <span className="col-start-2 grid h-6 place-items-center @max-[34rem]:col-start-1 @max-[34rem]:row-start-2">
        {row.kind === "stage" ? (
          stageMark(row)
        ) : row.kind === "event" ? (
          whoMark(row.who)
        ) : (
          <AgentMark agent={row.agent} size="sm" />
        )}
      </span>
      <div
        className={cn(
          "grid min-w-0 gap-0.5 pt-px @max-[34rem]:row-start-2",
          row.kind === "stage"
            ? "col-start-3 @max-[34rem]:col-start-2"
            : "col-[3/-1] @max-[34rem]:col-[2/-1]",
        )}
      >
        {what({ row, estimate, owner })}
      </div>
      {row.kind === "stage" && !closing(row, closedAt) && stageTime(row)}
    </li>
  );
}
