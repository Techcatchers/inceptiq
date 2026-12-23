// The contract's crumbs: Requests / CR-1061 / Contract.
import { crHref } from "@/features/requests/helpers";
import { TextLink } from "@/ui/link";

export function ContractCrumbs({ id }: { id: string }) {
  return (
    <nav
      aria-label="Breadcrumb"
      className="text-meta text-ink-muted flex flex-wrap items-center gap-1"
    >
      <TextLink href="/requests/" muted>
        Requests
      </TextLink>
      <span aria-hidden="true">/</span>
      <TextLink href={crHref(id)} muted>
        <code translate="no" className="font-mono">
          {id}
        </code>
      </TextLink>
      <span aria-hidden="true">/</span>
      <span aria-current="page">Contract</span>
    </nav>
  );
}
