// A warning inside a fact (approved database-connect design): the icon and the bold lead in the
// warning colour, then ink text. Never colour alone.
import type { ReactNode } from "react";
import { TriangleAlert } from "@/ui/icons";

export function WarningLine({ lead, children }: { lead: string; children: ReactNode }) {
  return (
    <span className="flex items-start gap-2">
      <TriangleAlert aria-hidden="true" className="text-warning mt-0.5 size-4 shrink-0" />
      <span>
        <strong className="text-warning font-semibold">{lead}</strong> {children}
      </span>
    </span>
  );
}
