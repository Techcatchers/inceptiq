"use client";

// Keep's confirm in place, in Try your own's footer, shown while a contract is in sign-off: keeping
// adds the record to the contract, so the signatures reset and PROTOLAB runs again. Focus moves to
// Keep; Esc or Cancel returns it to the row's Keep.
import type { RefObject } from "react";
import { CardFooter } from "@/ui/card";
import { ConfirmInPlace } from "@/ui/confirm-in-place";
import type { Tried } from "../context";

export function KeepConfirm({
  tried,
  version,
  returnTo,
  onCancel,
  onConfirm,
}: {
  tried: Tried;
  /** The contract version in sign-off. */
  version: number | null;
  returnTo: RefObject<HTMLElement | null>;
  onCancel: () => void;
  onConfirm: (t: Tried) => void;
}) {
  return (
    <CardFooter>
      <ConfirmInPlace
        message={
          <>
            <strong className="font-semibold">This adds {tried.n} to the contract.</strong>{" "}
            {version === null ? "The contract" : `Contract v${String(version)}`} is in sign-off:
            signatures reset, and PROTOLAB runs again.
          </>
        }
        confirmLabel={`Keep ${tried.n}`}
        cancelLabel="Cancel"
        returnFocusTo={returnTo}
        onCancel={onCancel}
        onConfirm={() => {
          onConfirm(tried);
        }}
      />
    </CardFooter>
  );
}
