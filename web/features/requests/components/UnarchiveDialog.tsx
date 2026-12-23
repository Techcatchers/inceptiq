"use client";

// Unarchive CR-1042? (the cr-stage-cta design): where it comes back, that it returns to
// everyone's lists, that what the archive stopped waits for you, and that anything only queued picks
// up again.
import { STEP_NAME } from "../stage";
import type { Cr } from "../schemas";
import { ArchiveConfirm } from "./ArchiveConfirm";

export function UnarchiveDialog({
  cr,
  isOpen,
  onOpenChange,
}: {
  cr: Cr;
  isOpen: boolean;
  onOpenChange: (open: boolean) => void;
}) {
  return (
    <ArchiveConfirm cr={cr} undo isOpen={isOpen} onOpenChange={onOpenChange}>
      <p>
        It comes back where it was, at {STEP_NAME[cr.stage.step]}, and moves back to My requests for
        you and Involved for everyone involved. Anything the archive stopped waits for you to run it
        again; anything that was only queued picks up again.
      </p>
    </ArchiveConfirm>
  );
}
