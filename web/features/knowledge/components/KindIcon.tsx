// The system icon for an entry's kind (DESIGN.md, Knowledge base): Code for code, Layers for
// planning, Ticket for tickets, Table2 for a database table. Decorative: the row's words say the kind.
import { Code, Layers, Table2, Ticket } from "@/ui/icons";
import { kindFrom } from "../helpers";
import type { NodeKind } from "../schemas";

const CLASS = "text-ink-muted mt-0.5 size-4";

export function KindIcon({ kind }: { kind: NodeKind }) {
  switch (kindFrom(kind)) {
    case "Code":
      return <Code aria-hidden="true" className={CLASS} />;
    case "Planning":
      return <Layers aria-hidden="true" className={CLASS} />;
    case "Tickets":
      return <Ticket aria-hidden="true" className={CLASS} />;
    case "Database":
      return <Table2 aria-hidden="true" className={CLASS} />;
  }
}
