// What a decision relied on: the versions it was decided against, as stored (no then-and-now status).
import { Breakable } from "@/ui/breakable";
import { Card, CardBody, CardHeader, CardTitle } from "@/ui/card";
import { scalarText } from "../decisions";
import type { KbDecision } from "../schemas";

export function ReliedOnCard({ data }: { data: KbDecision }) {
  const items = Object.entries(data.given_against);
  if (items.length === 0) return null;
  return (
    <Card>
      <CardHeader className="justify-between">
        <CardTitle>What it relied on</CardTitle>
        <p className="text-meta text-ink-muted">The versions it was decided against</p>
      </CardHeader>
      <CardBody>
        <ul className="divide-hairline grid divide-y">
          {items.map(([ref, version]) => (
            <li key={ref} className="py-2 first:pt-0 last:pb-0">
              <code translate="no" className="text-mono font-mono">
                <Breakable text={ref} />
              </code>
              <p className="text-meta text-ink-muted">at {scalarText(version)} when decided</p>
            </li>
          ))}
        </ul>
      </CardBody>
    </Card>
  );
}
