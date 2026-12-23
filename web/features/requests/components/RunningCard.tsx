// While LOGIQ runs: whether it's reading the request or the code (run.stage, ADR 0007), reading it again
// after its owner replied (ADR 0008 §1) or after an edit, or stopping (§6); what it's doing, and that
// the page updates by itself (it polls). The request itself is in the header, so it isn't quoted here.
// It takes focus after Stop now (tabIndex -1), until the cancelled card replaces it. It isn't a live
// region: the header's status announces each change once.
import { Card, CardBody, CardHeader, CardTitle } from "@/ui/card";
import { StatusLabel } from "@/ui/status-label";
import { AgentMark } from "@/ui/agent-mark";
import { firstName, possessive } from "../helpers";
import type { Cr } from "../schemas";
import { RUN_CARD_ID } from "../useRunControl";

const UPDATES = "This page updates by itself; you can leave it and come back.";

function words(cr: Cr, rereading: boolean, stopping: boolean): [string, string] {
  if (stopping)
    return [
      "LOGIQ is stopping",
      "It starts nothing new and spends nothing more. The page shows Cancelled in a few seconds.",
    ];
  if (rereading)
    return [
      "LOGIQ is reading the request again",
      `It reads the request again with ${possessive(firstName(cr.owner.display_name))} replies, and asks only what's still open: nothing already asked is asked again. ${UPDATES}`,
    ];
  if (cr.run.stage === "explore")
    return [
      "LOGIQ is reading the code",
      `It syncs the connected repos, finds where the change lands, and reads those functions against the request and its decisions. ${UPDATES}`,
    ];
  if (cr.run.edited)
    return [
      "LOGIQ is reading the edited request",
      "It reads the edited request from the start, and asks only about what this text leaves unclear. This page updates by itself.",
    ];
  return [
    "LOGIQ is reading the request",
    `It looks for what's unclear in the request and who should answer. ${UPDATES}`,
  ];
}

export function RunningCard({
  cr,
  rereading = false,
  stopping = false,
}: {
  cr: Cr;
  rereading?: boolean;
  stopping?: boolean;
}) {
  const [title, what] = words(cr, rereading, stopping);
  return (
    <Card id={RUN_CARD_ID} tabIndex={-1} variant="focus">
      <CardHeader>
        <AgentMark agent="LOGIQ" />
        <CardTitle>{title}</CardTitle>
        <StatusLabel tone="running" className="text-meta ml-auto">
          {stopping ? "Stopping" : "Running"}
        </StatusLabel>
      </CardHeader>
      <CardBody>
        <p className="max-w-[62ch]">{what}</p>
      </CardBody>
    </Card>
  );
}
