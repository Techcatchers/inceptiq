"use client";

// The stage's buttons (DESIGN.md, The CR stage): its one button and at most one secondary, each in
// the look the tab on screen gives it, then Change this on a signed request (ADR 0015, `can_change`),
// then More for the requester. Edit request opens the editor
// above; Run again as written runs it here; Stop LOGIQ and Try again open their confirm in place;
// Unarchive and More's Archive request confirm in a dialog. A refusal shows under the buttons.
import { useState } from "react";
import { messageOf } from "@/lib/api/client";
import type { TabId } from "../helpers";
import type { Cr } from "../schemas";
import { labelOf, lookOf } from "../stage";
import type { StageAction } from "../stage-schemas";
import type { RunControl } from "../useRunControl";
import { ArchiveDialog } from "./ArchiveDialog";
import { ChangeThis } from "./ChangeThis";
import { STAGE_ACTIONS_ID } from "./ArchiveConfirm";
import { MoreMenu } from "./MoreMenu";
import { StageButton } from "./StageButton";
import { UnarchiveDialog } from "./UnarchiveDialog";

interface Retry {
  open: () => void;
  /** Its confirm just closed: Try again takes focus back. */
  returned: boolean;
  pending: boolean;
  error: { agent: string; error: unknown } | null;
}

type Props = { cr: Cr; ctl: RunControl; tab: TabId; retry: Retry };

function errorOf(ctl: RunControl, retry: Retry): string | null {
  if (retry.error)
    return `${retry.error.agent} didn't start again: ${messageOf(retry.error.error)}`;
  return ctl.stopNote ?? ctl.runAgainError;
}

export function StageSlot({ cr, ctl, tab, retry }: Props) {
  const [dialog, setDialog] = useState<"archive" | "unarchive" | null>(null);
  const { stage } = cr;
  const press: Record<StageAction["kind"], () => void> = {
    open: () => undefined,
    stop: ctl.openConfirm,
    edit: ctl.startEdit,
    run_again: ctl.runAgain,
    // A stale snapshot's Run again: PROTOLAB's, confirmed in place like Try again (StageActions).
    rerun_simulation: retry.open,
    retry: retry.open,
    unarchive: () => {
      setDialog("unarchive");
    },
  };
  const busy: Partial<Record<StageAction["kind"], boolean>> = {
    run_again: ctl.runningAgain,
    rerun_simulation: retry.pending,
    retry: retry.pending,
  };
  const back: Partial<Record<StageAction["kind"], boolean>> = {
    stop: ctl.confirm === "returned",
    rerun_simulation: retry.returned,
    retry: retry.returned,
  };
  const button = (action: StageAction | null) => {
    const look = action && lookOf(action, stage, tab);
    if (!action || !look) return null;
    return (
      <StageButton
        crId={cr.id}
        action={action}
        label={labelOf(action, tab)}
        look={look}
        onPress={press[action.kind]}
        pending={busy[action.kind] ?? false}
        autoFocus={back[action.kind] ?? false}
      />
    );
  };
  const first = button(stage.action);
  const second = button(stage.secondary);
  const error = errorOf(ctl, retry);
  if (!first && !second && !cr.can_archive && !cr.can_change && !error) return null;
  const close = (open: boolean) => {
    if (!open) setDialog(null);
  };
  return (
    <div id={STAGE_ACTIONS_ID} className="grid justify-items-end gap-1 max-sm:col-span-full">
      <div className="flex flex-wrap justify-end gap-2 max-sm:w-full">
        {first}
        {second}
        <ChangeThis cr={cr} />
        {cr.can_archive && (
          <MoreMenu
            crId={cr.id}
            onArchive={() => {
              setDialog("archive");
            }}
          />
        )}
      </div>
      {error && (
        <p role="alert" className="text-meta text-danger max-w-[40ch] text-right max-sm:text-left">
          {error}
        </p>
      )}
      <ArchiveDialog cr={cr} isOpen={dialog === "archive"} onOpenChange={close} />
      <UnarchiveDialog cr={cr} isOpen={dialog === "unarchive"} onOpenChange={close} />
    </div>
  );
}
