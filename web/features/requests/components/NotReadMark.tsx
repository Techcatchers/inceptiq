// Under a Conversation entry: where a reply came from, and whether LOGIQ re-read it (ADR 0011 §6).
// One meta line in the mention lines' style, never a status colour and never a button: Reopen stays
// parked. A read in-app reply, and any entry that isn't a reply (`read` null), shows nothing.
import { capitalised, pluginName } from "@/features/integrations/helpers";
import { CircleMinus, Ticket } from "@/ui/icons";
import type { Entry } from "../schemas";

const NOT_READ = "not re-read: LOGIQ re-reads only while questions are open.";

export function NotReadMark({ entry }: { entry: Pick<Entry, "read" | "source_system"> }) {
  const { read, source_system: system } = entry;
  if (read === null || (read && !system)) return null;
  const Icon = system ? Ticket : CircleMinus;
  // The catalog names a plugin it lists ("jira" → "Jira"); one it doesn't shows as-is, capitalised.
  const name = system && pluginName(system);
  const from = name ? `From ${capitalised(name)}` : null;
  const text = read ? from : from ? `${from} · stored, ${NOT_READ}` : `Stored, ${NOT_READ}`;
  return (
    <p className="text-meta text-ink-muted flex items-start gap-1.5">
      <Icon aria-hidden="true" className="mt-[0.0625rem] size-3.5 shrink-0" />
      <span>{text}</span>
    </p>
  );
}
