"use client";

// "Connection details" on a database's page (approved database-connect design), admins only: engine,
// server, user, the stored password and encryption, or the file. "Change details" turns the card into
// the credentials form in place; saving tests it again, then the card reads as before, its heading
// focused, and says so.
import { useEffect, useRef, useState } from "react";
import { Button } from "@/ui/button";
import { Card, CardBody, CardHeader } from "@/ui/card";
import { Pencil } from "@/ui/icons";
import type { Project } from "@/features/profile/api";
import { usePeople } from "@/features/profile/hooks";
import type { Connection, Credentials } from "../api";
import { formFrom } from "../database-helpers";
import { CredentialsForm } from "./CredentialsForm";
import { DatabaseFacts } from "./DatabaseFacts";

interface Props {
  connection: Connection;
  credentials: Credentials;
  project: Project;
  editing: boolean;
  onEditing: (editing: boolean) => void;
}

export function ConnectionDetailsCard({
  connection: c,
  credentials,
  project,
  editing,
  onEditing,
}: Props) {
  const people = usePeople().data ?? [];
  const title = useRef<HTMLHeadingElement>(null);
  const [saved, setSaved] = useState(false);
  // Opened here or from the health banner's "Change connection details": focus lands on the card,
  // whose form is right under its heading.
  useEffect(() => {
    if (editing) title.current?.focus();
  }, [editing]);
  const back = () => {
    onEditing(false);
    // The read-only card is back on the next render: its heading takes focus.
    requestAnimationFrame(() => title.current?.focus());
  };
  return (
    <Card id="connection-details">
      <CardHeader>
        <h2 ref={title} tabIndex={-1} className="text-title font-semibold outline-none">
          Connection details
        </h2>
        {!editing && (
          <span className="ml-auto">
            <Button
              variant="secondary"
              onPress={() => {
                setSaved(false);
                onEditing(true);
              }}
            >
              <Pencil aria-hidden="true" />
              Change details
            </Button>
          </span>
        )}
      </CardHeader>
      {editing ? (
        <CredentialsForm
          projectId={project.id}
          pluginId={c.plugin_id}
          projectName={project.name}
          edit={{ initial: formFrom(credentials), credentials, onCancel: back }}
          onSaved={() => {
            setSaved(true);
            back();
          }}
        />
      ) : (
        <CardBody className="gap-3">
          <DatabaseFacts
            connection={c}
            credentials={credentials}
            people={people}
            variant="details"
          />
          <p role="status" className={saved ? "text-meta text-success" : "sr-only"}>
            {saved && "Saved. The connection was tested and still reads only."}
          </p>
        </CardBody>
      )}
    </Card>
  );
}
