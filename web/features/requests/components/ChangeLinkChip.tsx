// The composer's link chip (ADR 0015 §5): first
// in the chips row, outlined (the card tone with an inset border-strong ring) so it reads apart from the
// mention chips, "Changes CR-1042 · contract v2", and a remove button named for what it does.
// Removing it sends a plain request with the same text; it isn't a mention, so it isn't counted.
import { IconButton } from "@/ui/button";
import { FileText, X } from "@/ui/icons";
import type { ChangeLink } from "../useChangePrefill";

export function ChangeLinkChip({ link, onRemove }: { link: ChangeLink; onRemove: () => void }) {
  return (
    <span className="bg-card text-meta text-ink inline-flex items-center gap-1 rounded-full py-0.5 pr-0.5 pl-2 font-medium shadow-[inset_0_0_0_1px_var(--color-border-strong)]">
      <FileText aria-hidden="true" className="text-ink-muted size-3.5" />
      Changes <span translate="no">{link.cr}</span> · contract v{link.version}
      <IconButton label={`Don't link this request to ${link.cr}`} icon={X} onPress={onRemove} />
    </span>
  );
}
