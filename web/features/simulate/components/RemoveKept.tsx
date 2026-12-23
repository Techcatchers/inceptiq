"use client";

// Remove a kept scenario (an editor's, in business review or sign-off, with the run finished and
// current). It moves the fingerprint as Keep does, so it always confirms in place:
// "Remove K-…? PROTOLAB runs again.", or while a contract is in sign-off, that signatures reset. Once
// accepted, PROTOLAB runs again and the drafting card takes focus.
import { useRef, useState } from "react";
import { messageOf } from "@/lib/api/client";
import { Button } from "@/ui/button";
import { ConfirmInPlace } from "@/ui/confirm-in-place";
import { useSimulateView } from "../context";
import { keepsIn } from "../helpers";
import { inSignOff } from "../try-record";
import { useRemoveRecord } from "../hooks";
import type { Scenario } from "../schemas";

export function RemoveKept({ scenario: s }: { scenario: Scenario }) {
  const { id, cr, running, stale, say, focusDrafting } = useSimulateView();
  const [confirming, setConfirming] = useState(false);
  const trigger = useRef<HTMLButtonElement>(null);
  const remove = useRemoveRecord(id);
  const exampleId = s.example_id;
  if (running || stale || !exampleId || !keepsIn(cr.status)) return null;
  const go = () => {
    setConfirming(false);
    // Not mutate's own callback: this row's control unmounts while PROTOLAB runs again.
    remove.mutateAsync(exampleId).then(
      () => {
        say(`Removed ${s.id}. PROTOLAB runs again, about 30 seconds.`);
        focusDrafting();
      },
      () => undefined,
    );
  };
  if (confirming)
    return (
      <ConfirmInPlace
        message={
          inSignOff(cr.status) ? (
            <>
              <strong className="font-semibold">This removes {s.id} from the contract.</strong>{" "}
              {cr.contract_version === null
                ? "The contract"
                : `Contract v${String(cr.contract_version)}`}{" "}
              is in sign-off: signatures reset, and PROTOLAB runs again.
            </>
          ) : (
            <>
              <strong className="font-semibold">Remove {s.id}?</strong> PROTOLAB runs again.
            </>
          )
        }
        confirmLabel={`Remove ${s.id}`}
        cancelLabel="Cancel"
        returnFocusTo={trigger}
        onCancel={() => {
          setConfirming(false);
        }}
        onConfirm={go}
      />
    );
  return (
    <span className="grid gap-1">
      <Button
        ref={trigger}
        variant="secondary"
        isPending={remove.isPending}
        onPress={() => {
          remove.reset();
          setConfirming(true);
        }}
      >
        Remove {s.id}
      </Button>
      {remove.isError && (
        <span role="alert" className="text-meta text-danger">
          {messageOf(remove.error)}
        </span>
      )}
    </span>
  );
}
