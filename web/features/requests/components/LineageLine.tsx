// A follow-up's lineage line (ADR 0015 §5): one
// meta line under the title, on every tab, "Changes CR-1042's contract v2, approved 2 days ago", the
// link to that version's Contract page. No banner: it's what the request is. The Contract page's
// header mounts it too. Nothing when the CR follows none.
import { contractHref } from "@/features/contract/helpers";
import { FileText } from "@/ui/icons";
import { TextLink } from "@/ui/link";
import type { Cr } from "../schemas";
import { When } from "./When";

export function LineageLine({ follows }: { follows: Cr["follows"] }) {
  if (!follows) return null;
  return (
    <p className="text-meta text-ink-muted flex items-start gap-1.5">
      <FileText aria-hidden="true" className="text-ink-subtle mt-0.5 size-3.5 shrink-0" />
      <span>
        Changes{" "}
        <TextLink href={contractHref(follows.cr, "overview", { v: String(follows.version) })}>
          <span translate="no">{follows.cr}</span>&apos;s contract v{follows.version}
        </TextLink>
        , approved <When at={follows.closed_at} />
      </span>
    </p>
  );
}
