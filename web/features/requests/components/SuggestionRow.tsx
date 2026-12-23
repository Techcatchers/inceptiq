"use client";

// One suggestion row: the request text is a
// button stretched over the row, so the whole row fills the box; dismiss is its sibling, never inside
// it, and comes after "+N more" in the tab order. No CR ID, status, risk or date.
import { useId } from "react";
import { Button } from "@/ui/button";
import { cn } from "@/ui/cn";
import { X } from "@/ui/icons";
import { RowListItem } from "@/ui/row-list";
import { StretchedButton } from "@/ui/stretched-button";
import type { Touch } from "../suggest-schemas";
import { CHANGE_TYPE_LABEL, rowDescription, type ChangeType } from "../suggest-helpers";
import { TouchesLine } from "./TouchesLine";

export function SuggestionRow({
  id,
  text,
  changeType,
  touches = [],
  onUse,
  onDismiss,
}: {
  /** The DOM id of the row's button, so focus can return to it. */
  id?: string;
  text: string;
  changeType: ChangeType;
  touches?: Touch[];
  onUse: () => void;
  /** Absent for viewers: no dismiss control. */
  onDismiss?: () => void;
}) {
  const ids = useId();
  const tag = CHANGE_TYPE_LABEL[changeType];
  return (
    <RowListItem className="grid min-h-11 grid-cols-[minmax(0,1fr)_auto] items-start gap-x-2 gap-y-1.5">
      <StretchedButton
        id={id}
        onPress={onUse}
        aria-labelledby={`${ids}p ${ids}t`}
        aria-describedby={`${ids}d`}
        className={cn("text-ink", !onDismiss && "col-span-full")}
      >
        <span id={`${ids}p`} className="sr-only">
          Suggestion:
        </span>
        {/* 62ch: the design's reading measure for the request text. */}
        <span id={`${ids}t`} className="block max-w-[62ch] wrap-break-word">
          {text}
        </span>
        <span id={`${ids}d`} className="sr-only">
          {rowDescription(tag, touches)}
        </span>
      </StretchedButton>
      <TouchesLine tag={tag} touches={touches} />
      {onDismiss && (
        <Button
          variant="ghost"
          isIconOnly
          aria-label="Dismiss suggestion"
          aria-describedby={`${ids}t`}
          onPress={onDismiss}
          // -mr-1.5: the glyph, not the button's box, ends on the row's padding, as Recent's chips do.
          className="text-ink-subtle relative z-1 col-start-2 row-start-1 -mt-1 -mr-1.5 size-7 min-w-0 rounded-sm p-0 [&_svg]:size-3.5"
        >
          <X aria-hidden="true" />
        </Button>
      )}
    </RowListItem>
  );
}
