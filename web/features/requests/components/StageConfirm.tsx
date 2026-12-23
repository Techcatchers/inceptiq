// A confirm in the stage's action slot (Stop LOGIQ's pattern, DESIGN.md Header action): the bold
// question and what happens, then the commit (primary, focused) and the way out (secondary). Esc or the
// way out calls `onCancel`, which hands focus back to the trigger. Under 40rem the buttons share the
// row at the touch height.
import type { KeyboardEvent, ReactNode } from "react";
import { useId } from "react";
import { Button } from "@/ui/button";

export function StageConfirm({
  question,
  confirmLabel,
  cancelLabel,
  onConfirm,
  onCancel,
}: {
  /** "**Stop LOGIQ?** Work so far is kept; nothing more is spent." */
  question: ReactNode;
  confirmLabel: string;
  cancelLabel: string;
  onConfirm: () => void;
  onCancel: () => void;
}) {
  const id = useId();
  const onKeyDown = (event: KeyboardEvent) => {
    if (event.key !== "Escape") return;
    event.preventDefault();
    onCancel();
  };
  return (
    <div
      role="group"
      aria-labelledby={id}
      onKeyDown={onKeyDown}
      className="border-hairline col-span-full flex flex-wrap items-center gap-x-3 gap-y-2 border-t pt-3"
    >
      <p id={id} className="min-w-0 flex-[1_1_20rem]">
        {question}
      </p>
      <div className="flex gap-2 max-sm:w-full max-sm:*:h-11 max-sm:*:flex-1">
        <Button variant="primary" autoFocus onPress={onConfirm}>
          {confirmLabel}
        </Button>
        <Button variant="secondary" onPress={onCancel}>
          {cancelLabel}
        </Button>
      </div>
    </div>
  );
}
