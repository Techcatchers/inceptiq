// An entry's own text (ADR 0017 §2: no source body is sent): code's signature, docstring and a link
// to its lines at the commit; a line item's formula, with its embedded text behind a disclosure; any
// other kind's stored details (a table's columns, an issue's fields) as they were read.
import { pluginName } from "@/features/integrations/helpers";
import { formatCount } from "@/lib/numbers";
import { Card, CardBody, CardHeader, CardTitle } from "@/ui/card";
import { isCode } from "../helpers";
import type { KbEntry } from "../schemas";
import { Ago } from "./Ago";
import { CodeDefinition } from "./CodeDefinition";
import { Facts } from "./Facts";
import { FormulaDefinition } from "./FormulaDefinition";

const text = (v: unknown) => (typeof v === "string" ? v : null);

/** A stored value in words: text and numbers as they are, a list by its length. */
function said(v: unknown): string | null {
  if (typeof v === "string") return v || null;
  if (typeof v === "number") return formatCount(v);
  if (typeof v === "boolean") return v ? "Yes" : "No";
  if (Array.isArray(v)) return `${formatCount(v.length)} ${v.length === 1 ? "item" : "items"}`;
  return null;
}

export function DefinitionCard({ entry }: { entry: KbEntry }) {
  const formula = text(entry.attrs.formula);
  const code = isCode(entry.node.kind);
  const details = Object.entries(entry.attrs)
    .map(([term, v]) => ({ term, value: said(v) }))
    .filter((f): f is { term: string; value: string } => f.value !== null);
  if (!code && formula === null && details.length === 0) return null;
  const title = code ? "Signature" : formula !== null ? "Formula" : "Stored details";
  return (
    <Card>
      <CardHeader>
        <CardTitle>{title}</CardTitle>
      </CardHeader>
      <CardBody>
        {code && <CodeDefinition entry={entry} />}
        {!code && formula !== null && <FormulaDefinition entry={entry} formula={formula} />}
        {!code && formula === null && (
          <>
            <Facts facts={details} />
            <p className="text-meta text-ink-muted">
              As {pluginName(entry.source.plugin_id)} sent it <Ago at={entry.node.observed_at} />.
            </p>
          </>
        )}
      </CardBody>
    </Card>
  );
}
