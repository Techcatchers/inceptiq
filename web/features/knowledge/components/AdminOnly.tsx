// What anyone but an admin sees at /knowledge/ (ADR 0017 §1): the muted card, and no data, since the
// API sent none (403). The menu entry is absent for them too.
import { EmptyState } from "@/ui/empty-state";
import { TextLink } from "@/ui/link";

export function AdminOnly({ projectName }: { projectName?: string | null }) {
  return (
    <EmptyState title="For admins only" action={<TextLink href="/">Back to Home</TextLink>}>
      <p className="text-body text-ink">
        The knowledge base shows everything INCEPTIQ has stored from
        {projectName ? ` ${projectName}'s` : " a project's"} systems. Ask an admin if you need
        something from it.
      </p>
    </EmptyState>
  );
}
