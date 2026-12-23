"use client";

// One call's input and output, for an admin (25 Nov, a minimal change built without an artifact):
// the call's line (alias, time, tries, outcome), then "What it was given" by reference (the
// request, decisions, params, code and model refs with their commit or version, the record count,
// the cases) and "What it returned", as stored. A call from before its input and output were
// stored says so; an output that's missing says why. The dialog traps focus, closes on Escape and
// returns focus to the call's name (ui/modal, React Aria's).
import { Modal, ModalBody, ModalHeader } from "@/ui/modal";
import { CallBody } from "./CallBody";

export function CallDialog({
  run,
  title,
  isOpen,
  onOpenChange,
}: {
  run: string;
  title: string;
  isOpen: boolean;
  onOpenChange: (open: boolean) => void;
}) {
  return (
    <Modal isOpen={isOpen} onOpenChange={onOpenChange}>
      <ModalHeader title={title} />
      <ModalBody label="Input and output">
        <CallBody run={run} />
      </ModalBody>
    </Modal>
  );
}
