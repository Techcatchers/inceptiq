"use client";

// Disconnect (approved OAuth delta, screen 4): an inline confirmation, not a modal. The card turns into
// the question and focus moves to it; Cancel sits beside the action, and no button is blue. It says
// what everyone loses, what stays, and where to revoke at the vendor: INCEPTIQ revokes nothing
// (DisconnectConfirm).
import { useRouter } from "next/navigation";
import { useState } from "react";
import { Button } from "@/ui/button";
import { Card, CardBody, CardFooter, CardHeader, CardTitle } from "@/ui/card";
import { Unplug } from "@/ui/icons";
import type { Project } from "@/features/profile/api";
import type { Connection } from "../api";
import { pluginName } from "../helpers";
import { useDisconnect } from "../hooks";
import { DisconnectConfirm } from "./DisconnectConfirm";

export function DisconnectCard({
  connection: c,
  project,
}: {
  connection: Connection;
  project: Project;
}) {
  const router = useRouter();
  const [asking, setAsking] = useState(false);
  const disconnect = useDisconnect(project.id, c.id);
  const name = pluginName(c.plugin_id);
  const projectName = project.name;

  if (!asking) {
    return (
      <Card variant="muted">
        <CardHeader>
          <CardTitle>Disconnect</CardTitle>
        </CardHeader>
        <CardBody>
          <p>
            Removes {name} from {projectName} for everyone in it. Requests keep what was already
            read.
          </p>
        </CardBody>
        <CardFooter className="justify-end">
          <Button
            variant="secondary"
            onPress={() => {
              setAsking(true);
            }}
          >
            <Unplug aria-hidden="true" />
            Disconnect
          </Button>
        </CardFooter>
      </Card>
    );
  }
  return (
    <DisconnectConfirm
      connection={c}
      project={project}
      pending={disconnect.isPending}
      error={disconnect.error}
      onCancel={() => {
        setAsking(false);
      }}
      onConfirm={() => {
        disconnect.mutate(undefined, {
          onSuccess: () => {
            router.push("/integrations/");
          },
        });
      }}
    />
  );
}
