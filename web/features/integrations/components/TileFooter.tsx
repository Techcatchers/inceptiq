// A store tile's footer (approved OAuth delta, screen 1). Every tile reads "Connect": GitHub and Anaplan
// connect now, per project; the rest show it disabled with the reason beside it. Once connected, the
// tile says how it is, and admins manage or reconnect it. Connect opens the flow's first step, "Sign
// in with …", for every plugin; a reconnect leaves for the vendor straight away. Disabled buttons
// aren't focusable, so the reason is visible text tied to them by aria-describedby.
import { Button, ButtonLink } from "@/ui/button";
import { StatusLabel } from "@/ui/status-label";
import type { Project } from "@/features/profile/api";
import type { Connection, Manifest } from "../api";
import type { CatalogEntry } from "../catalog";
import { connectHref, connectionHref, health, needsReconnect } from "../helpers";
import { ConnectButton } from "./ConnectButton";

interface Props {
  entry: CatalogEntry;
  manifest: Manifest | undefined;
  /** This project's connection to the plugin, if it has one. */
  connection: Connection | undefined;
  project: Project | null;
  isAdmin: boolean;
}

function unavailable(entry: CatalogEntry, why: string) {
  const id = `tile-${entry.id}-why`;
  return (
    <>
      <span id={id} className="text-meta text-ink-muted">
        {why}
      </span>
      <Button variant="secondary" isDisabled aria-describedby={id}>
        Connect <span className="sr-only">{entry.name}</span>
      </Button>
    </>
  );
}

function connected({ entry, project, isAdmin }: Props, connection: Connection) {
  const sr = (
    <>
      {" "}
      <span className="sr-only">{entry.name}</span>
    </>
  );
  if (needsReconnect(connection)) {
    return (
      <>
        <StatusLabel tone="warn">Needs reconnecting</StatusLabel>
        {isAdmin && project && (
          <span className="flex flex-wrap items-center gap-2">
            <ConnectButton projectId={project.id} plugin={entry.id} reconnect>
              Reconnect{sr}
            </ConnectButton>
          </span>
        )}
      </>
    );
  }
  const state = health(connection);
  return (
    <>
      <StatusLabel tone={state.tone}>{state.tone === "ok" ? "Connected" : state.label}</StatusLabel>
      {isAdmin && (
        <ButtonLink variant="secondary" href={connectionHref(connection.id)}>
          Manage{sr}
        </ButtonLink>
      )}
    </>
  );
}

export function TileFooter(props: Props) {
  const { entry, manifest, connection, project, isAdmin } = props;
  if (!entry.reads) {
    return unavailable(entry, "Arriving");
  }
  if (!manifest?.enabled) return unavailable(entry, "Not enabled in this deployment");
  if (connection) return connected(props, connection);
  if (!isAdmin) return unavailable(entry, "Admins connect");
  if (!project) {
    return (
      <>
        <span className="text-meta text-ink-muted">Ready to connect</span>
        <ButtonLink variant="secondary" href="/settings/profile/">
          Create a project first
        </ButtonLink>
      </>
    );
  }
  const sr = (
    <>
      {" "}
      <span className="sr-only">{entry.name}</span>
    </>
  );
  return (
    <>
      <span className="text-meta text-ink-muted">Ready to connect</span>
      <ButtonLink variant="secondary" href={connectHref(entry.id, "signin")}>
        Connect{sr}
      </ButtonLink>
    </>
  );
}
