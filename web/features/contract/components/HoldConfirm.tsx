"use client";

// Run again on the sign-off hold, confirmed in place in a second footer on surface:
// what it supersedes and who signs next. Keep waiting, or Run again (focused).
import type { RefObject } from "react";
import { CardFooter } from "@/ui/card";
import { ConfirmInPlace } from "@/ui/confirm-in-place";
import { andList } from "@/features/requests/question-words";
import { useContractView } from "../context";

export function HoldConfirm({
  v,
  names,
  trigger,
  onCancel,
  onConfirm,
}: {
  v: string;
  /** The contracts that closed since: "CR-1061". */
  names: string;
  trigger: RefObject<HTMLButtonElement | null>;
  onCancel: () => void;
  onConfirm: () => void;
}) {
  const { contract } = useContractView();
  // Who signs the next version: this one's signers ("Finance and Sales Ops").
  const signers = andList(
    contract.signers.map((s) => s.department?.name ?? s.person?.display_name ?? ""),
  );
  return (
    <CardFooter className="bg-surface rounded-b-lg">
      <ConfirmInPlace
        message={
          <>
            <strong className="font-semibold">Run PROTOLAB again?</strong> Contract {v} is
            superseded with the reason &ldquo;Run again to include {names}&apos;s cases&rdquo;
            {signers ? `, and ${signers} sign the next version.` : "."}
          </>
        }
        cancelLabel="Keep waiting"
        confirmLabel="Run again"
        returnFocusTo={trigger}
        spread
        onCancel={onCancel}
        onConfirm={onConfirm}
      />
    </CardFooter>
  );
}
