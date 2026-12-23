// The requests that reused a decision, each with its stage; dropped when there are none.
import { Card, CardBody, CardHeader, CardTitle } from "@/ui/card";
import { TextLink } from "@/ui/link";
import { crHref } from "../helpers";
import type { KbDecision } from "../schemas";
import { Ago } from "./Ago";

export function ReusedInCard({ data }: { data: KbDecision }) {
  const n = data.reused_by.length;
  if (n === 0) return null;
  return (
    <Card>
      <CardHeader>
        <CardTitle>
          Reused in {n} {n === 1 ? "request" : "requests"}
        </CardTitle>
      </CardHeader>
      <CardBody>
        <ul className="divide-hairline grid divide-y">
          {data.reused_by.map((r) => (
            <li key={`${r.cr}-${r.question_id}`} className="py-2 first:pt-0 last:pb-0">
              <TextLink
                href={crHref(r.cr)}
                className="text-ink font-medium no-underline hover:underline"
              >
                {r.title}
              </TextLink>
              <p className="text-meta text-ink-muted">
                {r.cr} · as {r.label} · <Ago at={r.at} prefix="reused" /> ·{" "}
                {r.cr_status.replaceAll("_", " ")}
              </p>
            </li>
          ))}
        </ul>
      </CardBody>
    </Card>
  );
}
