"use client";

// Where a request is, and its one next step (the cr-stage-cta design), in the CR header
// under the request panel, right above the tab bar, on every tab: a group named "Where CR-1042 is",
// with the track, a hairline, then the now row and its actions. The stage is the API's, for the person
// looking; while their own Approve is in flight it reads "PACTIQ is building contract v2" instead, with
// no button. Stopped or archived it sits on surface. A change of stage is announced once, politely;
// the timer never is. Archive and Unarchive say where the request went instead ("Moved to Archived in
// <project>", "Back in <project>'s requests"), until the stage next moves.
import { useState } from "react";
import { cn } from "@/ui/cn";
import type { TabId } from "../helpers";
import { useApproving } from "../hooks";
import type { Cr } from "../schemas";
import { announceOf, buildingStage } from "../stage";
import type { RunControl } from "../useRunControl";
import { StageActions } from "./StageActions";
import { StageNow } from "./StageNow";
import { StageTrack } from "./StageTrack";

/** The stage bar names itself by this heading; Simulate reads it to tell focus left in the stage. */
export const STAGE_HEADING = "stage-h";
const HEADING = STAGE_HEADING;

/** Just archived (true) or unarchived (false) while this page was open, until the stage moves on. */
function useMoved(cr: Cr): boolean | null {
  const archived = Boolean(cr.archived);
  const [seen, setSeen] = useState(archived);
  const [moved, setMoved] = useState<{ to: boolean; label: string } | null>(null);
  if (seen !== archived) {
    setSeen(archived);
    setMoved({ to: archived, label: cr.stage.label });
  }
  return moved?.label === cr.stage.label ? moved.to : null;
}

/** What the polite region says: where an archive moved it, or the stage's own words. */
function announcement(moved: boolean | null, project: string | undefined, said: string): string {
  if (moved === null) return said;
  if (moved) return project ? `Moved to Archived in ${project}` : "Moved to Archived";
  return project ? `Back in ${project}'s requests` : "Back in your requests";
}

export function StageBar({
  cr,
  ctl,
  tab,
  projectName,
}: {
  cr: Cr;
  ctl: RunControl;
  tab: TabId;
  /** The request's own project, for where Archive and Unarchive move it. */
  projectName?: string;
}) {
  const building = useApproving(cr.id);
  const moved = useMoved(cr);
  const stage = building ? buildingStage(cr.contract_version) : cr.stage;
  return (
    <div
      role="group"
      aria-labelledby={HEADING}
      className={cn(
        "shadow-raised rounded-lg",
        stage.state === "stopped" ? "bg-surface" : "bg-card",
      )}
    >
      <h3 id={HEADING} className="sr-only">
        Where {cr.id} is
      </h3>
      <StageTrack stage={stage} />
      <div className="grid grid-cols-[auto_minmax(0,1fr)_auto] items-center gap-x-3 gap-y-2 px-4 py-3 max-sm:grid-cols-[auto_minmax(0,1fr)] max-sm:p-3">
        <StageNow stage={stage} frozen={ctl.stopping} />
        {!building && <StageActions cr={cr} ctl={ctl} tab={tab} />}
      </div>
      <p role="status" className="sr-only">
        {announcement(moved, projectName, announceOf(stage))}
      </p>
    </div>
  );
}
