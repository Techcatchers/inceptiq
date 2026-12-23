"use client";

// A confirm in place (DESIGN.md: Re-run, Keep and Remove, promoted from Stop LOGIQ's): the question
// and two buttons stand where the trigger was, never a dialog. Focus moves to the confirm on open;
// Esc or Cancel calls onCancel and returns focus to the trigger once it's back.
import type { KeyboardEvent, ReactNode, RefObject } from "react";
import { useId } from "react";
import { Button } from "./button";
import { cn } from "./cn";

export function ConfirmInPlace({
  message,
  confirmLabel,
  cancelLabel,
  onConfirm,
  onCancel,
  returnFocusTo,
  spread = false,
  touch = false,
}: {
  /** "**Re-run PROTOLAB?** It calls the models again…": the bold question, then what happens. */
  message: ReactNode;
  confirmLabel: string;
  cancelLabel: string;
  onConfirm: () => void;
  onCancel: () => void;
  /** The trigger, focused again after a cancel (it renders again in this one's place). */
  returnFocusTo?: RefObject<HTMLElement | null>;
  /** Fill the row, the question left and the buttons right (a card footer of its own). */
  spread?: boolean;
  /** Under 40rem the buttons are the touch height (a focus card's footer). */
  touch?: boolean;
}) {
  const id = useId();
  const cancel = () => {
    onCancel();
    requestAnimationFrame(() => returnFocusTo?.current?.focus());
  };
  const onKeyDown = (event: KeyboardEvent) => {
    if (event.key !== "Escape") return;
    event.preventDefault();
    // Inside a dialog, Esc closes the confirm first, not the dialog.
    event.stopPropagation();
    cancel();
  };
  return (
    <div
      role="group"
      aria-labelledby={id}
      onKeyDown={onKeyDown}
      className={cn(
        "flex flex-wrap items-center gap-x-3 gap-y-2 max-sm:w-full",
        spread && "w-full justify-between",
      )}
    >
      <p id={id} className="max-w-[60ch]">
        {message}
      </p>
      <div className={cn("flex gap-2 max-sm:w-full max-sm:*:flex-1", touch && "max-sm:*:h-touch")}>
        <Button variant="ghost" onPress={cancel}>
          {cancelLabel}
        </Button>
        <Button variant="primary" autoFocus onPress={onConfirm}>
          {confirmLabel}
        </Button>
      </div>
    </div>
  );
}
