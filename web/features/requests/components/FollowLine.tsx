// Under Home's composer while it's linked to a signed request (ADR 0015 §5):
// what Send does, in ink, as the box's description (`id`), before the
// mention hint. The link opens the version's Contract page; when it closed is relative, exact on hover.
import { contractHref } from "@/features/contract/helpers";
import { FileText } from "@/ui/icons";
import { TextLink } from "@/ui/link";
import type { ChangeLink } from "../useChangePrefill";
import { When } from "./When";

export function FollowLine({ id, link }: { id: string; link: ChangeLink }) {
  return (
    <p id={id} className="text-meta text-ink flex items-start gap-1.5">
      <FileText aria-hidden="true" className="mt-0.5 size-3.5 shrink-0" />
      <span className="max-w-[62ch]">
        This request changes{" "}
        <TextLink href={contractHref(link.cr, "overview", { v: String(link.version) })}>
          <span translate="no" className="whitespace-nowrap">
            {link.cr}
          </span>
          &apos;s contract v{link.version}
        </TextLink>
        , approved <When at={link.closed_at} />. Rewrite it into the change you want: LOGIQ reads it
        as a whole new request, and PROTOLAB runs what{" "}
        <span translate="no" className="whitespace-nowrap">
          {link.cr}
        </span>{" "}
        signed against it.
      </span>
    </p>
  );
}
