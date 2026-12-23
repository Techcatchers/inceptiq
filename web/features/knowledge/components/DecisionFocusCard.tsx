// The decision as the focus card (DESIGN.md, Knowledge base's decision page): the question it
// answered, the answer at 500, the engine rules in mono, the key and scope, who decided and how long
// it's valid.
import { Breakable } from "@/ui/breakable";
import type { ReactNode } from "react";
import { formatDate } from "@/lib/dates";
import { Card, CardBody, CardHeader, CardTitle } from "@/ui/card";
import { TextLink } from "@/ui/link";
import { byLine, rulesText, scalarText } from "../decisions";
import { crHref } from "../helpers";
import type { KbDecision } from "../schemas";
import { Ago } from "./Ago";
import { Facts, type Fact } from "./Facts";

const mono = (text: string) => (
  <code translate="no" className="text-mono font-mono">
    <Breakable text={text} />
  </code>
);

export function DecisionFocusCard({ data }: { data: KbDecision }) {
  const d = data.decision;
  const rules = rulesText(data.rules);
  const scope = Object.entries(d.scope).map(([k, v]) => `${k}: ${scalarText(v)}`);
  const facts: (Fact | null)[] = [
    data.decided_on && {
      term: "Question",
      value: (
        <>
          {data.decided_on.label} in{" "}
          <TextLink href={crHref(data.decided_on.cr)}>{data.decided_on.cr}</TextLink>
        </>
      ),
    },
    { term: "Answer", value: <span className="font-medium">{d.value}</span> },
    rules
      ? {
          term: "Engine rules",
          value: <pre className="text-mono font-mono whitespace-pre-wrap">{rules}</pre>,
        }
      : null,
    {
      term: "Key and scope",
      value: (
        <>
          {mono(d.key)}
          {scope.length > 0 && ` · ${scope.join(" · ")}`}
        </>
      ) as ReactNode,
    },
    {
      term: "Decided by",
      value: (
        <>
          {byLine(d) ?? "Unknown"} · <Ago at={d.at} />
        </>
      ),
    },
    {
      term: "Valid",
      // A validity is a calendar date, so it stays one.
      value: `From ${formatDate(d.at)}, ${d.valid_until ? `until ${formatDate(d.valid_until)}` : "with no end date"}`,
    },
  ];
  return (
    <Card variant="focus">
      <CardHeader>
        <CardTitle>The decision</CardTitle>
      </CardHeader>
      <CardBody>
        <Facts facts={facts.filter((f): f is Fact => f !== null)} />
      </CardBody>
    </Card>
  );
}
