// A replaced system's column note on the conformance matrix (ADR 0015 §6):
// "Replaced by CR-1061 v1 · 40 minutes ago", the link to that contract's conformance.
import { When } from "@/features/requests/components/When";
import { TextLink } from "@/ui/link";
import { contractHref } from "../helpers";
import type { ReplacedBy } from "../schemas";

export function ReplacedNote({ by }: { by: ReplacedBy }) {
  return (
    <>
      Replaced by{" "}
      <TextLink href={contractHref(by.cr, "conformance")}>
        {by.cr} v{by.version}
      </TextLink>{" "}
      · <When at={by.at} />
    </>
  );
}
