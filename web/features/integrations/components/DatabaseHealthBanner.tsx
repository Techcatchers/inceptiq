"use client";

// A database's failed health check (approved database-connect design), in place of the reconnect
// banner: there's no sign-in that ended, so the way back is new details. Admins read why, from its
// code, and get "Change connection details" (and "Check again" once privileges are removed); everyone
// else reads who can change it.
import { Banner } from "@/ui/banner";
import { Button } from "@/ui/button";
import type { Project } from "@/features/profile/api";
import type { Connection } from "../api";
import { engineOf, formFrom } from "../database-helpers";
import { connectionHealth } from "../database-refusals";
import { ScriptBlock } from "./ScriptBlock";
import { Words } from "./Words";

interface Props {
  connection: Connection;
  project: Project;
  admins: string | null;
  /** Admins: opens the details card's form. */
  onChange: (() => void) | null;
  onCheckAgain: () => void;
  checking: boolean;
}

export function DatabaseHealthBanner({
  connection: c,
  project,
  admins,
  onChange,
  onCheckAgain,
  checking,
}: Props) {
  const credentials = c.credentials;
  const copy = connectionHealth(c, project.name);
  const write = copy.privileges && credentials;
  return (
    <Banner
      tone="danger"
      title={copy.title}
      actions={
        onChange && (
          <>
            <Button variant="primary" onPress={onChange}>
              Change connection details
            </Button>
            {write && (
              <Button variant="secondary" isPending={checking} onPress={onCheckAgain}>
                Check again
              </Button>
            )}
          </>
        )
      }
    >
      <p>
        <Words words={copy.body} />
      </p>
      {write && credentials.privileges.length > 0 && (
        <ul aria-label="Privileges found" className="flex flex-wrap gap-1.5">
          {credentials.privileges.map((p) => (
            <li
              key={p}
              translate="no"
              className="text-tag bg-card rounded-sm px-1.5 py-0.5 font-mono"
            >
              {p}
            </li>
          ))}
        </ul>
      )}
      {write && (
        <ScriptBlock engine={engineOf(credentials)} database={formFrom(credentials).database} />
      )}
      {!onChange && (
        <p className="font-medium">Only an admin can change it{admins ? `: ${admins}` : ""}.</p>
      )}
    </Banner>
  );
}
