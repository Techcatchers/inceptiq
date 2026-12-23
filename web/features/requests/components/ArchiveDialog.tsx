"use client";

// Archive CR-1042? (the cr-stage-cta design): what archiving does to this request now,
// from its stage: a running agent stops, open questions pause, a contract in sign-off can't be signed
// (signatures so far are kept); then that nothing runs or asks, that it moves to Archived for everyone
// involved, and that it can come back any time.
import type { Cr } from "../schemas";
import { ArchiveConfirm } from "./ArchiveConfirm";

/** What this request loses while archived, from where it is. */
function nowLines(cr: Cr): string[] {
  const { stage } = cr;
  if (stage.state === "running" && stage.agent)
    return [`${stage.agent} stops now. After you unarchive, run it again.`];
  if (stage.step === "understand" && (stage.state === "action" || stage.state === "waiting"))
    return ["The open questions are paused, and no one is reminded."];
  if (stage.step === "contract" && stage.state !== "done" && cr.contract_version !== null)
    return [
      `Contract v${String(cr.contract_version)} can't be signed while it's archived. Signatures so far are kept.`,
    ];
  return [];
}

export function ArchiveDialog({
  cr,
  isOpen,
  onOpenChange,
}: {
  cr: Cr;
  isOpen: boolean;
  onOpenChange: (open: boolean) => void;
}) {
  const lines = [
    ...nowLines(cr),
    "Nothing runs or asks while it's archived.",
    "It moves to Archived, for you and for everyone involved.",
    "You can unarchive it at any time, and it comes back where it was.",
  ];
  return (
    <ArchiveConfirm cr={cr} undo={false} isOpen={isOpen} onOpenChange={onOpenChange}>
      <ul className="text-ink-muted grid list-disc gap-1 pl-4.5">
        {lines.map((line) => (
          <li key={line}>{line}</li>
        ))}
      </ul>
    </ArchiveConfirm>
  );
}
