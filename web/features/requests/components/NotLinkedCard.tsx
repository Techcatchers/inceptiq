// Couldn't link this to the connected code (ADR 0016 §3, the approved impact-areas design):
// in the areas card's place, a default card, never a danger banner or a focus card (the stage bar's
// Edit request is the action). What INCEPTIQ searched, with whose words, and what LOGIQ looked at,
// each area with its state and its code one press away; then what it means. It never asks anyone a
// code question.
import { AgentMark } from "@/ui/agent-mark";
import { Card, CardBody, CardHeader, CardTitle } from "@/ui/card";
import { Info, ShieldAlert } from "@/ui/icons";
import type { Impact } from "../impact-schemas";
import type { Cr } from "../schemas";
import { NotLinkedTried } from "./NotLinkedTried";
import { When } from "./When";

/** Very High: the raise stops there (`core/risk/rubric`'s 1 to 5). */
const TOP_LEVEL = 5;

export function NotLinkedCard({
  impact,
  risk,
  crId,
  editor,
}: {
  impact: Impact;
  risk: Cr["risk"] | null;
  crId: string;
  /** Who can edit the request; null when the caller can. */
  editor: string | null;
}) {
  const at = impact.link?.at ?? impact.at;
  return (
    <Card className="@container">
      <CardHeader>
        <AgentMark agent="LOGIQ" size="sm" />
        <CardTitle className="flex-[1_1_12rem]">
          Couldn&apos;t link this to the connected code
        </CardTitle>
        <span className="text-meta text-ink-muted">
          LOGIQ
          {at && (
            <>
              {" · "}
              <When at={at} />
            </>
          )}
        </span>
      </CardHeader>
      <CardBody>
        <p className="max-w-[62ch] text-pretty">
          INCEPTIQ searched for your words and for the code&apos;s own, and LOGIQ read what came
          closest. None of it does what your request describes.
        </p>
      </CardBody>
      <NotLinkedTried impact={impact} crId={crId} />
      <ul className="border-hairline px-card-x pb-card-y text-ink-muted grid gap-2 border-t pt-3">
        {risk && (
          <li className="grid max-w-[66ch] grid-cols-[1rem_minmax(0,1fr)] gap-2 text-pretty">
            <ShieldAlert aria-hidden="true" className="mt-0.5 size-4" />
            <span>
              {risk.level >= TOP_LEVEL ? "Risk stays at" : "Risk is raised one step, to"}{" "}
              <span className="text-ink font-medium">
                {risk.level} · {risk.label}
              </span>
              , and stays provisional until the request links to code: an impact INCEPTIQ can&apos;t
              see isn&apos;t a small one.
            </span>
          </li>
        )}
        <li className="grid max-w-[66ch] grid-cols-[1rem_minmax(0,1fr)] gap-2 text-pretty">
          <Info aria-hidden="true" className="mt-0.5 size-4" />
          <span>
            PROTOLAB has nothing to simulate yet. To try again,{" "}
            {editor ? `${editor} can edit the request and say` : "edit the request and say"} what
            people should see change: what a customer gets, what a report shows.
          </span>
        </li>
      </ul>
    </Card>
  );
}
