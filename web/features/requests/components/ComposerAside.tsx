"use client";

// Beside the composer's Mention: Attach, which opens the project's waiting tickets in ui/picker.
// It opens only where the API says
// it should (`state` is `ready`); otherwise it stays as it is today, disabled with the reason beside
// it: "Text only for now" with no ticket system connected, and what's waiting where there is one. A
// chosen ticket fills the box with its own words, which stay editable, and marks the request as that
// ticket's. The keys aren't spelled out: Enter still sends, Shift+Enter a new
// line.
import { useState } from "react";
import { Button } from "@/ui/button";
import { Paperclip } from "@/ui/icons";
import { Picker } from "@/ui/picker";
import { ticketId, type Attach } from "../tickets";
import { useTickets } from "../useTickets";

const WHY = "attach-why";
const FOOTER = "The box takes the ticket's own words. You can edit them before sending.";

export function ComposerAside({
  pid,
  attach,
  off = false,
}: {
  /** The project whose tickets Attach offers. */
  pid: string;
  attach: Attach;
  /** Nothing can be sent yet (no system connected): Attach is disabled, as Mention is. */
  off?: boolean;
}) {
  const [open, setOpen] = useState(false);
  // With nothing to send, the list isn't read at all: the reason falls back to text only.
  const list = useTickets(off ? "" : pid);
  const label = (
    <>
      <Paperclip aria-hidden="true" />
      Attach
    </>
  );
  if (list.reason !== null)
    return (
      <>
        <Button variant="ghost" isDisabled aria-describedby={WHY} className="px-2">
          {label}
        </Button>
        <span id={WHY}>{list.reason}</span>
      </>
    );
  return (
    <Picker
      mode="add"
      placement="bottom start"
      isOpen={open}
      onOpenChange={setOpen}
      trigger={
        <Button variant="ghost" className="px-2">
          {label}
        </Button>
      }
      title="Attach a ticket"
      meta={list.note}
      filterLabel="Filter tickets"
      groups={list.groups}
      // The one already attached is taken, as a mentioned person is: picking it again would only
      // overwrite whatever has been typed since.
      disabledKeys={attach.ticket ? [ticketId(attach.ticket)] : []}
      footerMeta={FOOTER}
      noMatch={(filter) => <>No ticket waiting matches “{filter}”.</>}
      onAdd={(item) => {
        const ticket = list.ticketOf(item.id);
        if (ticket) attach.onChoose(ticket);
      }}
    />
  );
}
