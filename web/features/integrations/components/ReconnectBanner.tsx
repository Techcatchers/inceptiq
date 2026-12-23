// The connection can't read (approved OAuth delta, screen 4): the sign-in ended and couldn't refresh
// (ADR 0003 §3), or the vendor stopped answering for it. It says what still works, and the way back:
// Reconnect for admins. Everyone else can "Ask an admin to reconnect" only when the sign-in ended (the
// API takes the request only then); when the vendor stopped answering, they read who the admins are.
import { Banner } from "@/ui/banner";
import type { Person, Project } from "@/features/profile/api";
import type { Connection } from "../api";
import { adminNames } from "@/features/profile/helpers";
import { needsReconnect, nounsOf, pluginName, requestLine } from "../helpers";
import { AskAdmin } from "./AskAdmin";
import { ConnectButton } from "./ConnectButton";

interface Props {
  connection: Connection;
  project: Project;
  isAdmin: boolean;
  people: Person[];
}

export function ReconnectBanner({ connection: c, project, isAdmin, people }: Props) {
  const name = pluginName(c.plugin_id);
  const reads = nounsOf(c.plugin_id);
  const ended = needsReconnect(c);
  const asked = isAdmin ? requestLine(c, { people, me: null, isAdmin }) : null;
  const admins = adminNames(people);
  return (
    <Banner
      tone={ended ? "warning" : "danger"}
      title={ended ? `${name} needs reconnecting` : `INCEPTIQ can't read ${name}`}
      actions={
        isAdmin ? (
          <>
            <ConnectButton projectId={project.id} plugin={c.plugin_id} variant="primary" reconnect>
              Reconnect {name}
            </ConnectButton>
            <span className="text-meta text-ink-muted">
              You sign in again; the {reads.many} stay as they are.
            </span>
          </>
        ) : ended ? (
          <AskAdmin connection={c} projectId={project.id} people={people} />
        ) : null
      }
    >
      <p>
        {ended
          ? `${name} ended INCEPTIQ's access, and it couldn't refresh by itself.`
          : c.health_detail || `${name} stopped answering for this sign-in.`}{" "}
        Requests in {project.name} can&apos;t read {reads.what} until it&apos;s reconnected. Nothing
        is lost: what was already read stays, marked out of date.
      </p>
      {asked && <p className="font-medium">{asked}</p>}
      {!isAdmin && !ended && (
        <p className="font-medium">Only an admin can reconnect it{admins ? `: ${admins}` : ""}.</p>
      )}
    </Banner>
  );
}
