// Index checks (ADR 0017 §3): what a dev looks at to trust the links. Code: calls matched by name only
// and calls across languages; planning: formula references and embeddings; both: the indexer and its
// version. Each is the stored count, never a model's.
import { formatCount } from "@/lib/numbers";
import { Card, CardBody, CardHeader, CardTitle } from "@/ui/card";
import { sourceChecks } from "../health";
import type { KbSource } from "../schemas";
import { Facts, type Fact } from "./Facts";

export function IndexChecks({ source }: { source: KbSource }) {
  const checks = sourceChecks(source.resources);
  const calls = source.resources.reduce((n, r) => n + (r.edges.calls ?? 0), 0);
  const e = checks.embeddings;
  const facts: (Fact | null)[] = [
    checks.nameOnly !== null
      ? {
          term: "Calls matched by name only",
          value: `${formatCount(checks.nameOnly)} of ${formatCount(calls)} calls. The indexer couldn't resolve them, so it matched a function of the same name.`,
        }
      : null,
    checks.crossLanguage !== null
      ? {
          term: "Calls across languages",
          value: `${formatCount(checks.crossLanguage)} calls go from one language to another, like Python to TypeScript. Most are wrong matches.`,
        }
      : null,
    checks.refs ? { term: "Formula references", value: checks.refs } : null,
    e
      ? {
          term: "Embeddings",
          value: `${formatCount(e.embedded)} of ${formatCount(e.embeddable)} line items${e.embedded < e.embeddable ? `. ${formatCount(e.embeddable - e.embedded)} couldn't be embedded; Sync now tries again.` : "."}`,
        }
      : null,
    checks.indexers.length > 0
      ? {
          term: "Indexer",
          value: (
            <code translate="no" className="text-mono font-mono">
              {checks.indexers.join(", ")}
            </code>
          ),
        }
      : null,
  ];
  const shown = facts.filter((f): f is Fact => f !== null);
  if (shown.length === 0) return null;
  return (
    <Card>
      <CardHeader className="justify-between">
        <CardTitle>Index checks</CardTitle>
        <p className="text-meta text-ink-muted">What a dev looks at to trust the links</p>
      </CardHeader>
      <CardBody>
        <Facts facts={shown} />
      </CardBody>
    </Card>
  );
}
