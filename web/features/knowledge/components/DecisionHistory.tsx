// A decision's history (DESIGN.md, Knowledge base's decision page): when it was decided, then each
// retire or supersede with who, when and the reason in quotes, then the other decisions on its key.
import { Card, CardBody, CardHeader, CardTitle } from "@/ui/card";
import { Check, CircleDashed, CircleMinus } from "@/ui/icons";
import { TextLink } from "@/ui/link";
import { byLine, decisionStatusWord } from "../decisions";
import { decisionHref } from "../helpers";
import type { KbDecision } from "../schemas";
import { Ago } from "./Ago";

const ROW = "grid grid-cols-[1.25rem_minmax(0,1fr)] gap-x-3 py-2 first:pt-0 last:pb-0";
const ICON = "text-ink-muted mt-0.5 size-4";

export function DecisionHistory({ data }: { data: KbDecision }) {
  const d = data.decision;
  const others = data.on_key.filter((o) => o.id !== d.id);
  return (
    <Card>
      <CardHeader>
        <CardTitle>History</CardTitle>
      </CardHeader>
      <CardBody>
        <ul className="divide-hairline grid divide-y">
          <li className={ROW}>
            <Check aria-hidden="true" className={ICON} />
            <p className="font-medium">
              {d.id} decided{byLine(d) && ` by ${byLine(d) ?? ""}`}
              {d.cr && ` in ${d.cr}`} · <Ago at={d.at} />
            </p>
          </li>
          {data.events.map((e) => (
            <li key={`${e.type}-${e.at}`} className={ROW}>
              <CircleMinus aria-hidden="true" className={ICON} />
              <div>
                <p className="font-medium">
                  {e.superseded_by ? "Superseded" : "Retired"} by {e.by?.display_name ?? "an admin"}{" "}
                  · <Ago at={e.at} />
                </p>
                <p className="text-meta text-ink-muted">
                  {e.superseded_by && (
                    <>
                      Replaced by{" "}
                      <TextLink href={decisionHref(e.superseded_by)}>{e.superseded_by}</TextLink>
                      .{" "}
                    </>
                  )}
                  Reason: “{e.reason}”
                </p>
              </div>
            </li>
          ))}
          {others.map((o) => (
            <li key={o.id} className={ROW}>
              <CircleDashed aria-hidden="true" className={ICON} />
              <div>
                <p>
                  <TextLink href={decisionHref(o.id)}>{o.id}</TextLink> · {o.value}
                </p>
                <p className="text-meta text-ink-muted">
                  {byLine(o) ? `Decided by ${byLine(o) ?? ""}` : "Decided"}
                  {o.cr && ` in ${o.cr}`} · <Ago at={o.at} /> ·{" "}
                  {decisionStatusWord(o.status).toLowerCase()}
                  {o.superseded_by && ` by ${o.superseded_by}`}
                </p>
              </div>
            </li>
          ))}
        </ul>
      </CardBody>
    </Card>
  );
}
