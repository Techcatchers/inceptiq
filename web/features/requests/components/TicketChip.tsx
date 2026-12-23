// The composer's ticket mark:
// in the chips row, outlined like the Change this link chip so it reads apart from the mention chips,
// "From REQ-14", and a remove button named for what it does. Removing it sends the same text with no
// ticket behind it; it isn't a mention, so it isn't counted.
import { IconButton } from "@/ui/button";
import { Ticket, X } from "@/ui/icons";
import type { Attached } from "../tickets";

export function TicketChip({ ticket, onRemove }: { ticket: Attached; onRemove: () => void }) {
  return (
    <span className="bg-card text-meta text-ink inline-flex items-center gap-1 rounded-full py-0.5 pr-0.5 pl-2 font-medium shadow-[inset_0_0_0_1px_var(--color-border-strong)]">
      <Ticket aria-hidden="true" className="text-ink-muted size-3.5" />
      From <span translate="no">{ticket.key}</span>
      <IconButton label={`Don't link this request to ${ticket.key}`} icon={X} onPress={onRemove} />
    </span>
  );
}
