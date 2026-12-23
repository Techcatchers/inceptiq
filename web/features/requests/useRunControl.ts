"use client";

// Stop LOGIQ, Edit request and Run again as written (ADR 0008 §6),
// shared by the header (the controls, the editor) and For you (the running and cancelled
// cards). The confirm and the editor are local state; whether each control shows is the API's flags.
// Focus follows the work: Stop now goes to the running card, then the cancelled card; Cancel edit and a
// save go back to the card. What changed is announced once, in the header's polite live region.
import { useEffect, useRef, useState } from "react";
import { messageOf } from "@/lib/api/client";
import { useCancelCr, useEditCr } from "./hooks";
import { saveError, stopError } from "./run";
import type { Cr } from "./schemas";

/** For you's run card (running or cancelled), and the header's title as the fallback on other tabs. */
export const RUN_CARD_ID = "cr-run-card";
export const CR_TITLE_ID = "cr-title";

const focusRunCard = () =>
  (document.getElementById(RUN_CARD_ID) ?? document.getElementById(CR_TITLE_ID))?.focus();

type Phase = "stop" | "save" | "again" | null;
type Follow = "running" | "cancelled" | "any" | null;

export interface RunControl {
  /** The in-place confirm: open, or just closed (Stop LOGIQ takes focus back). */
  confirm: "closed" | "open" | "returned";
  openConfirm: () => void;
  keepRunning: () => void;
  stopNow: () => void;
  /** The cancel is in flight (it answers once the job has stopped), or answered while LOGIQ still
   * shows as running. */
  stopping: boolean;
  stopNote: string | null;
  /** The editor is open. It stays open, with the draft, when editing stops being allowed. */
  editing: boolean;
  /** The editor's text: kept here, so a re-read that locks the editor never loses it. */
  draft: string;
  setDraft: (text: string) => void;
  /** Why the open editor can't save any more (`run.can_edit` turned false); null while it can. */
  locked: string | null;
  startEdit: () => void;
  cancelEdit: () => void;
  save: (text: string) => void;
  saving: boolean;
  saveError: string | null;
  runAgain: () => void;
  runningAgain: boolean;
  runAgainError: string | null;
  /** The one message for the polite live region. */
  announce: string;
}

/** Focus the run card once the run reaches the state an action waits for ("any": at once). */
function useFollowFocus(state: Cr["run"]["state"] | undefined, editing: boolean) {
  const follow = useRef<Follow>(null);
  useEffect(() => {
    const want = follow.current;
    if (!want || editing || (want !== "any" && want !== state)) return;
    follow.current = null;
    focusRunCard();
  }, [state, editing]);
  return (want: Follow) => {
    follow.current = want;
  };
}

function announceOf({
  phase,
  stopNote,
  cancelled,
  saved,
}: {
  phase: Phase;
  stopNote: string | null;
  cancelled: boolean;
  saved: boolean;
}) {
  if (phase === "stop")
    return stopNote ?? (cancelled ? "LOGIQ stopped. Nothing more is spent." : "Stopping LOGIQ…");
  if (!saved) return "";
  return phase === "save"
    ? "Saved. LOGIQ is reading the edited request."
    : "LOGIQ is reading the request again.";
}

/** Edit request, Save and run, and Run again as written: one edit_cr mutation. */
function useRerun(id: string, cr: Cr | undefined, followTo: (want: Follow) => void) {
  const edit = useEditCr(id);
  const [phase, setPhase] = useState<"save" | "again" | null>(null);
  const failed = (p: typeof phase) => phase === p && edit.isError;
  return {
    edit,
    phase,
    reset: () => {
      edit.reset();
      setPhase(null);
    },
    run: (text: string, next: "save" | "again", onSaved: () => void) => {
      setPhase(next);
      // Set before the call: the re-read that settles it may already show the run.
      followTo("running");
      edit.mutate(text, {
        onSuccess: onSaved,
        onError: () => {
          followTo(null);
        },
      });
    },
    saving: phase === "save" && edit.isPending,
    saveError: failed("save") ? saveError(edit.error, ownerOf(cr)) : null,
    runningAgain: phase === "again" && edit.isPending,
    runAgainError: failed("again") ? `LOGIQ didn't start again: ${messageOf(edit.error)}` : null,
  };
}

/** Why an open editor can't save any more, and that the text stays (DESIGN.md, Edit in place). */
function lockedLine(cr: Cr): string {
  const stays = "Your text stays here until you cancel the edit.";
  if (cr.run.edit_locked_at)
    return `Approvals were requested, so the request can't be changed now. ${stays}`;
  if (cr.run.state === "running")
    return `LOGIQ started reading ${cr.run.rereading ? "the answers" : "the request"}, so the request can't be changed now. ${stays}`;
  return `The request can't be changed now. ${stays}`;
}

export function useRunControl(id: string, cr: Cr | undefined): RunControl {
  const cancel = useCancelCr(id);
  const [confirm, setConfirm] = useState<RunControl["confirm"]>("closed");
  const [open, setOpen] = useState(false);
  const [draft, setDraft] = useState("");
  const [stopAsked, setStopAsked] = useState(false);
  const state = cr?.run.state;
  // The editor stays open, with the draft, when editing stops being allowed (DESIGN.md, Edit in
  // place): the field turns read-only and says why. Only Cancel edit or a save closes it.
  const editing = open;
  const followTo = useFollowFocus(state, editing);
  const rerun = useRerun(id, cr, followTo);
  const stopNote = stopAsked && cancel.isError ? stopError(cancel.error) : null;
  const restart = (text: string, next: "save" | "again") => {
    cancel.reset();
    setStopAsked(false);
    rerun.run(text, next, () => {
      setOpen(false);
    });
  };
  return {
    confirm,
    openConfirm: () => {
      setConfirm("open");
    },
    keepRunning: () => {
      setConfirm("returned");
    },
    stopNow: () => {
      setConfirm("closed");
      setOpen(false);
      rerun.reset();
      setStopAsked(true);
      focusRunCard();
      followTo("cancelled");
      cancel.mutate(undefined, {
        onError: () => {
          followTo(null);
        },
      });
    },
    stopping: cancel.isPending || (cancel.isSuccess && state === "running"),
    stopNote,
    editing,
    draft,
    setDraft,
    locked: open && cr && !cr.run.can_edit && !rerun.saving ? lockedLine(cr) : null,
    startEdit: () => {
      rerun.reset();
      setDraft(cr?.text ?? "");
      setOpen(true);
    },
    cancelEdit: () => {
      rerun.reset();
      setOpen(false);
      followTo("any");
    },
    save: (text) => {
      restart(text, "save");
    },
    saving: rerun.saving,
    saveError: rerun.saveError,
    runAgain: () => {
      if (cr) restart(cr.text, "again");
    },
    runningAgain: rerun.runningAgain,
    runAgainError: rerun.runAgainError,
    announce: announceOf({
      phase: stopAsked ? "stop" : rerun.phase,
      stopNote,
      cancelled: state === "cancelled",
      saved: rerun.edit.isSuccess,
    }),
  };
}

const ownerOf = (cr: Cr | undefined) => cr?.owner.display_name ?? "the requirement owner";
