"use client";

// A mention box's footer (ADR 0010 §2, ADR 0014 §5), in a reply and in Home's composer: Mention, which
// opens ui/picker in `add` mode anchored to it (typing "@" in the box opens it too), how many are
// mentioned, anything the box adds beside them, and its send button.
import type { ReactNode } from "react";
import { Button } from "@/ui/button";
import { AtSign } from "@/ui/icons";
import { Picker } from "@/ui/picker";
import type { useMentions } from "../useMentions";

export function MentionBar({
  mentions,
  placement = "top start",
  aside,
  disabled = false,
  children,
}: {
  mentions: ReturnType<typeof useMentions>;
  /** Where the picker opens: above a reply at the page's end, below Home's composer. */
  placement?: "top start" | "bottom start";
  /** Beside the count (the composer's Attach and keyboard hints). */
  aside?: ReactNode;
  /** Nothing can be sent yet (Home's composer with no connected system): Mention is disabled too. */
  disabled?: boolean;
  /** The send button. */
  children: ReactNode;
}) {
  return (
    <div className="text-meta text-ink-muted flex items-center gap-2">
      <span className="flex min-w-0 flex-wrap items-center gap-x-2 gap-y-1">
        <Picker
          mode="add"
          placement={placement}
          isOpen={mentions.open}
          onOpenChange={(next) => {
            mentions.setOpen(next);
            if (!next) mentions.backToField();
          }}
          trigger={
            <Button variant="ghost" isDisabled={disabled}>
              <AtSign aria-hidden="true" />
              Mention
            </Button>
          }
          title="Mention a department or person"
          filterLabel="Filter departments and people"
          groups={mentions.groups}
          defaultFilter={mentions.filter}
          disabledKeys={mentions.disabledKeys}
          footerMeta={mentions.footer}
          onAdd={(item) => {
            mentions.add(item);
            mentions.backToField();
          }}
        />
        {mentions.chips.length > 0 && <span>{mentions.chips.length} of 3 mentioned</span>}
        {aside}
      </span>
      <span className="ml-auto shrink-0">{children}</span>
    </div>
  );
}
