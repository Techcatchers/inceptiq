// One contract version on the Contracts tab: "CR-1042 · contract v2", then when it was signed (or
// built) and what it covers, in counts. The row opens the version's view.
import { TextLink } from "@/ui/link";
import { RowListItem } from "@/ui/row-list";
import { contractVersionHref, plural } from "../helpers";
import type { KbContract } from "../schemas";
import { Ago } from "./Ago";

export function ContractRow({ contract: c }: { contract: KbContract }) {
  const when = c.signed_at ?? c.created_at;
  const word =
    c.status === "signed" ? "Signed" : c.status === "superseded" ? "Superseded" : "Built";
  return (
    <RowListItem>
      <TextLink
        href={contractVersionHref(c.cr, c.version)}
        stretched
        className="text-ink hover:text-ink font-medium no-underline"
      >
        {c.cr} · contract v{c.version}
      </TextLink>
      <p className="text-meta text-ink-muted">
        <Ago at={when} prefix={word} /> · {plural(c.decisions, "decision")} ·{" "}
        {plural(c.scenarios, "scenario")} · {plural(c.systems.length, "system")}
      </p>
    </RowListItem>
  );
}
