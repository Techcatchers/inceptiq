"use client";

// Retire or Supersede a decision (ADR 0017 §5; DESIGN.md, Knowledge base: the second exception to
// confirm in place, since each needs a required reason). ui/modal `sm`: the question as the title,
// what happens, then the reason. Supersede first asks which later decision on the same key replaces
// it. The safe choice takes the focus; Esc closes. An empty reason or no choice is refused inline, the
// focus on the field; a 409 or 422 shows under the commit and the dialog stays open. On phones the
// buttons stack, the commit on top.
import { useRef } from "react";
import { messageOf } from "@/lib/api/client";
import { Button } from "@/ui/button";
import { Modal, ModalBody, ModalFooter, ModalHeader } from "@/ui/modal";
import { TextArea } from "@/ui/text-area";
import type { KbDecision, KbDecisionRow } from "../schemas";
import { useRetireForm } from "../useRetireForm";
import { RetireConsequences } from "./RetireConsequences";
import { SupersedeChoice } from "./SupersedeChoice";
import { InlineError } from "./InlineError";

export function RetireDialog({
  decision,
  mode,
  candidates,
  onClose,
  onDone,
}: {
  decision: KbDecision;
  mode: "retire" | "supersede";
  /** The later confirmed decisions on the key: the only ones that can replace it. */
  candidates: KbDecisionRow[];
  onClose: () => void;
  onDone: (text: string) => void;
}) {
  const id = decision.decision.id;
  const supersede = mode === "supersede";
  const field = useRef<HTMLTextAreaElement>(null);
  const choices = useRef<HTMLDivElement>(null);
  const { retire, reason, setReason, choice, choose, error, commit, verb, label } = useRetireForm(
    id,
    { supersede, onDone, field, choices },
  );
  const none = supersede && candidates.length === 0;
  return (
    <Modal
      size="sm"
      isOpen
      onOpenChange={(open) => {
        if (!open) onClose();
      }}
    >
      <ModalHeader title={`${verb} ${id}?`} hideClose />
      <ModalBody>
        {supersede ? (
          <SupersedeChoice
            listRef={choices}
            decision={decision}
            candidates={candidates}
            value={choice}
            onChange={choose}
            error={error?.choice ?? null}
          />
        ) : (
          <RetireConsequences decision={decision} />
        )}
        {!none && (
          <TextArea
            ref={field}
            label={`Why ${verb.toLowerCase()} it?`}
            value={reason}
            onChange={setReason}
            rows={3}
            hint={`Required. It's shown on ${supersede ? "both decisions'" : `${id}'s`} history, with your name.`}
            error={error?.reason ?? null}
            errorId="kb-retire-error"
          />
        )}
        <InlineError message={retire.isError ? messageOf(retire.error) : null} />
      </ModalBody>
      <ModalFooter className="max-sm:flex-col-reverse max-sm:items-stretch">
        <Button variant="secondary" autoFocus onPress={onClose} className="max-sm:w-full">
          {none ? "Close" : "Keep it"}
        </Button>
        {!none && (
          <Button
            variant="primary"
            isPending={retire.isPending}
            onPress={commit}
            className="max-sm:w-full"
          >
            {label}
          </Button>
        )}
      </ModalFooter>
    </Modal>
  );
}
