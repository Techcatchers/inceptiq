// The composer's chips row: Change this's link chip first (ADR 0015), then the attached ticket's mark,
// then the mention chips. Nothing when there are none.
// Removing the link or the mark puts focus back in the box, as removing a mention does.
import type { RefObject } from "react";
import type { Follow } from "../useChangePrefill";
import type { useMentions } from "../useMentions";
import { ChangeLinkChip } from "./ChangeLinkChip";
import { DepartmentChips } from "./DepartmentChips";
import { TicketChip } from "./TicketChip";
import type { Attach } from "../tickets";

export function ComposerChips({
  mentions,
  follow,
  attach,
  box,
}: {
  mentions: ReturnType<typeof useMentions>;
  follow: Follow;
  attach: Attach;
  box: RefObject<HTMLTextAreaElement | null>;
}) {
  const { link } = follow;
  const { ticket } = attach;
  if (!link && !ticket && mentions.chips.length === 0) return null;
  return (
    <div className="flex flex-wrap items-center gap-2">
      {link && (
        <ChangeLinkChip
          link={link}
          onRemove={() => {
            follow.onUnlink();
            box.current?.focus();
          }}
        />
      )}
      {ticket && (
        <TicketChip
          ticket={ticket}
          onRemove={() => {
            attach.onRemove();
            box.current?.focus();
          }}
        />
      )}
      <DepartmentChips chips={mentions.chips} onRemove={mentions.remove} />
    </div>
  );
}
