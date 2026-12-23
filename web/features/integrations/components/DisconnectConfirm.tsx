// "Disconnect GitHub from comp-fy27?" (approved OAuth delta, screen 4): the card the Disconnect card
// turns into. Focus lands on its question; Cancel sits beside the action, and neither is blue.
import { messageOf } from "@/lib/api/client";
import { Banner } from "@/ui/banner";
import { Button } from "@/ui/button";
import { Card, CardBody, CardFooter, CardHeader } from "@/ui/card";
import { FileText, Info, Users } from "@/ui/icons";
import type { Project } from "@/features/profile/api";
import type { Connection } from "../api";
import { count, nounsOf, pluginName, readsOf, resourceRows } from "../helpers";
import { FocusTitle } from "./FocusTitle";

interface Props {
  connection: Connection;
  project: Project;
  pending: boolean;
  error: unknown;
  onCancel: () => void;
  onConfirm: () => void;
}

export function DisconnectConfirm({
  connection: c,
  project,
  pending,
  error,
  onCancel,
  onConfirm,
}: Props) {
  const name = pluginName(c.plugin_id);
  const reads = nounsOf(c.plugin_id);
  const projectName = project.name;
  const n = resourceRows(c).length;
  return (
    <Card variant="focus">
      <CardHeader>
        <FocusTitle>
          Disconnect {name} from {project.name}?
        </FocusTitle>
      </CardHeader>
      <CardBody>
        <ul className="grid gap-2">
          <li className="flex items-start gap-2">
            <Users aria-hidden="true" className="text-ink-muted mt-0.5 size-4 shrink-0" />
            <span>
              Everyone in {projectName} loses it: new requests can&apos;t read{" "}
              {n > 0 ? `these ${count(n, reads)}` : reads.what}.
            </span>
          </li>
          <li className="flex items-start gap-2">
            <FileText aria-hidden="true" className="text-ink-muted mt-0.5 size-4 shrink-0" />
            Requests already answered keep their evidence.
          </li>
          <li className="flex items-start gap-2">
            <Info aria-hidden="true" className="text-ink-muted mt-0.5 size-4 shrink-0" />
            <span>
              INCEPTIQ deletes its sign-in; nothing changes on {name}.{" "}
              {readsOf(c.plugin_id)?.revoke}
            </span>
          </li>
        </ul>
        {error != null && (
          <Banner tone="danger" title={`${name} wasn't disconnected`}>
            <p>{messageOf(error)} Nothing changed.</p>
          </Banner>
        )}
      </CardBody>
      <CardFooter className="justify-end">
        <Button variant="ghost" onPress={onCancel}>
          Cancel
        </Button>
        <Button variant="secondary" isPending={pending} onPress={onConfirm}>
          Disconnect {name}
        </Button>
      </CardFooter>
    </Card>
  );
}
