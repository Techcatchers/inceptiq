"use client";

// Re-run (the owner or an admin), confirmed in place as Stop LOGIQ is: "Re-run PROTOLAB?", with Keep
// these and Run again. Esc or Keep these returns focus to Re-run. Once the API accepts it (202), the
// drafting card shows and takes focus; a refusal says why beside the button. `held`: the didn't-hold
// card's Run again, the view's primary: "Run PROTOLAB again?", with Not now and Run again, full width
// at the touch height under 40rem.
import { useRef, useState } from "react";
import { messageOf } from "@/lib/api/client";
import { Button } from "@/ui/button";
import { ConfirmInPlace } from "@/ui/confirm-in-place";
import { RefreshCw } from "@/ui/icons";
import { useRerun } from "../hooks";

export function RerunAction({
  id,
  results,
  onAccepted,
  held = false,
}: {
  id: string;
  /** Results are on screen: the confirm says they stay until the new run finishes. */
  results: boolean;
  onAccepted: () => void;
  /** The simulation didn't hold: Run again, the primary. */
  held?: boolean;
}) {
  const [open, setOpen] = useState(false);
  const trigger = useRef<HTMLButtonElement>(null);
  const rerun = useRerun(id);
  if (open)
    return (
      <ConfirmInPlace
        message={
          held ? (
            <>
              <strong className="font-semibold">Run PROTOLAB again?</strong> It calls the models
              again, about 2 minutes.
            </>
          ) : (
            <>
              <strong className="font-semibold">Re-run PROTOLAB?</strong> It calls the models again,
              about 2 minutes.
              {results
                ? " These results stay until it finishes, and a contract already built doesn’t change."
                : " A contract already built doesn’t change."}
            </>
          )
        }
        confirmLabel="Run again"
        cancelLabel={held ? "Not now" : "Keep these"}
        spread={held}
        touch={held}
        returnFocusTo={trigger}
        onCancel={() => {
          setOpen(false);
        }}
        onConfirm={() => {
          setOpen(false);
          // Not mutate's own callback: this control unmounts once the run shows as running, and
          // TanStack skips an unmounted observer's callbacks. A refusal shows through isError.
          rerun.mutateAsync().then(onAccepted, () => undefined);
        }}
      />
    );
  return (
    <div className="grid justify-items-end gap-1 max-sm:w-full">
      <Button
        ref={trigger}
        variant={held ? "primary" : "secondary"}
        className={held ? "max-sm:h-touch max-sm:w-full" : undefined}
        isPending={rerun.isPending}
        onPress={() => {
          rerun.reset();
          setOpen(true);
        }}
      >
        {!held && <RefreshCw aria-hidden="true" />}
        {held ? "Run again" : "Re-run"}
      </Button>
      {rerun.isError && (
        <p role="alert" className="text-meta text-danger max-w-[40ch] text-right">
          {messageOf(rerun.error)}
        </p>
      )}
    </div>
  );
}
