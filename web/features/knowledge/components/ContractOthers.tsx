// A contract's other versions, each linking to its own view; nothing when it has one version.
import { Card, CardBody, CardHeader, CardTitle } from "@/ui/card";
import { TextLink } from "@/ui/link";
import { contractVersionHref, roleWords } from "../helpers";
import type { KbContract } from "../schemas";

export function ContractOthers({ others }: { others: KbContract[] }) {
  if (others.length === 0) return null;
  return (
    <Card>
      <CardHeader>
        <CardTitle>Other versions</CardTitle>
      </CardHeader>
      <CardBody>
        <ul className="grid gap-1">
          {others.map((o) => (
            <li key={o.version}>
              <TextLink href={contractVersionHref(o.cr, o.version)}>v{o.version}</TextLink>
              <span className="text-ink-muted"> · {roleWords(o.status)}</span>
            </li>
          ))}
        </ul>
      </CardBody>
    </Card>
  );
}
