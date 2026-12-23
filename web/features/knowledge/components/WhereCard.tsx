// Where an entry came from (DESIGN.md, Knowledge base's entry page), as stored: the connection (to its
// health page), the repo or model, the commit or revision with a copy button, the path, the lines,
// when it was read, and the entry's own kind and ID.
import { pluginName } from "@/features/integrations/helpers";
import { Card, CardBody, CardHeader, CardTitle } from "@/ui/card";
import { CopyButton } from "@/ui/copy-button";
import { TextLink } from "@/ui/link";
import { isCode, isTime, lines, shortVersion, sourceHref } from "../helpers";
import type { KbEntry } from "../schemas";
import { Ago } from "./Ago";
import { Facts, type Fact } from "./Facts";

const mono = (text: string) => (
  <code translate="no" className="text-mono font-mono">
    {text}
  </code>
);

export function WhereCard({ entry }: { entry: KbEntry }) {
  const { node, source } = entry;
  const code = isCode(node.kind);
  const version = source.version;
  const facts: (Fact | null)[] = [
    {
      term: "Connection",
      value: (
        <TextLink href={sourceHref(source.connection_id)}>{pluginName(source.plugin_id)}</TextLink>
      ),
    },
    { term: code ? "Repo" : "From", value: code ? mono(source.object) : source.object },
    {
      term: code ? "Commit" : "Revision",
      value: isTime(version) ? (
        <Ago at={version} />
      ) : (
        <span className="bg-surface-muted inline-flex h-6 items-center gap-0.5 rounded-sm pl-2">
          <span translate="no" className="text-mono font-mono" title={version}>
            {shortVersion(version)}
          </span>
          <CopyButton text={version} label="Copy the commit" />
        </span>
      ),
    },
    source.path ? { term: "Path", value: mono(source.path) } : null,
    source.lines.length > 0
      ? { term: "Lines", value: lines(source.lines[0] ?? null, source.lines[1] ?? null) }
      : null,
    { term: "Read", value: <Ago at={source.observed_at} /> },
    { term: "Entry", value: mono(`${node.kind} · ${String(node.id)}`) },
  ];
  return (
    <Card>
      <CardHeader>
        <CardTitle>Where it came from</CardTitle>
      </CardHeader>
      <CardBody>
        <Facts facts={facts.filter((f): f is Fact => f !== null)} />
      </CardBody>
    </Card>
  );
}
