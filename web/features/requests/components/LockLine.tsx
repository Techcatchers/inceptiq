// The read-only reason (ADR 0008 §6), once approvals were requested: the request panel's meta caption,
// with a lock, for the owner and admins only (`showsLock`); everyone else just sees the stage.
import { formatDate } from "@/lib/dates";
import { Lock } from "@/ui/icons";
import { TextLink } from "@/ui/link";

export function LockLine({ at }: { at: string }) {
  return (
    <span className="text-meta text-ink-muted flex items-start gap-1.5">
      <Lock aria-hidden="true" className="mt-0.5 size-3.5 shrink-0" />
      <span>
        Read-only since approvals were requested on {formatDate(at)}.{" "}
        <TextLink href="/">Raise a new request</TextLink> to change it.
      </span>
    </span>
  );
}
