"use client";

// The Archive and Unarchive confirms (DESIGN.md, The CR stage: the one exception to confirming in place):
// a 30rem modal with the question as its title, what happens, then the safe choice
// (secondary, focused first) and the commit (primary). Esc closes it and React Aria returns focus to
// the trigger. On phones the buttons stack, the commit on top. While it works the commit says
// "Archiving…" and is aria-disabled; a refusal shows inline (role="alert") and the dialog stays open.
// On success it closes and focus moves to the stage's new action.
import { useEffect, useRef, type ReactNode } from "react";
import { messageOf } from "@/lib/api/client";
import { Button } from "@/ui/button";
import { Modal, ModalBody, ModalFooter, ModalHeader } from "@/ui/modal";
import { useArchive } from "../hooks";
import type { Cr } from "../schemas";

/** The stage's action slot: focus lands on its first control once the dialog has done its work. */
export const STAGE_ACTIONS_ID = "stage-actions";

const focusStage = () => {
  document
    .querySelector<HTMLElement>(`#${STAGE_ACTIONS_ID} button, #${STAGE_ACTIONS_ID} a`)
    ?.focus();
};

export function ArchiveConfirm({
  cr,
  undo,
  isOpen,
  onOpenChange,
  children,
}: {
  cr: Cr;
  /** Unarchive, not Archive. */
  undo: boolean;
  isOpen: boolean;
  onOpenChange: (open: boolean) => void;
  /** What happens, under the title. */
  children: ReactNode;
}) {
  const archive = useArchive(cr.id, cr.project_id, undo);
  const verb = undo ? "Unarchive" : "Archive";
  const done = useRef(false);
  const landed = undo ? !cr.archived : Boolean(cr.archived);
  useEffect(() => {
    // Two things to wait for, in either order: the open dialog makes the page behind it inert, where
    // focus() does nothing, and until the CR has changed the stage still shows its old buttons.
    if (isOpen || !landed || !done.current) return;
    done.current = false;
    focusStage();
  }, [isOpen, landed]);
  const close = (open: boolean) => {
    if (!open) archive.reset();
    onOpenChange(open);
  };
  return (
    <Modal size="sm" isOpen={isOpen} onOpenChange={close}>
      <ModalHeader title={`${verb} ${cr.id}?`} hideClose />
      <ModalBody className="gap-3">
        {children}
        {archive.isError && (
          <p role="alert" className="text-danger">
            {undo ? "Not unarchived" : "Not archived"}: {messageOf(archive.error)}
          </p>
        )}
      </ModalBody>
      <ModalFooter className="max-sm:flex-col-reverse max-sm:items-stretch max-sm:*:h-11 max-sm:*:w-full">
        <Button
          variant="secondary"
          autoFocus
          onPress={() => {
            close(false);
          }}
        >
          {undo ? "Keep it archived" : "Keep it open"}
        </Button>
        <Button
          variant="primary"
          isPending={archive.isPending}
          onPress={() => {
            archive.mutate(undefined, {
              onSuccess: () => {
                done.current = true;
                close(false);
              },
            });
          }}
        >
          {archive.isPending ? `${verb.replace(/e$/, "")}ing…` : verb}
        </Button>
      </ModalFooter>
    </Modal>
  );
}
