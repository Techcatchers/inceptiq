// One of the project's connections (approved OAuth delta, screen 1): its namespace and who connected
// it, who it reads as, its health, what it uses, and Manage, Reconnect (admins) or View.
import { formatDay } from "@/lib/dates";
import { ButtonLink } from "@/ui/button";
import { StatusLabel } from "@/ui/status-label";
import { Td, Tr } from "@/ui/table";
import type { Person } from "@/features/profile/api";
import type { Connection } from "../api";
import {
  connectionHref,
  health,
  needsReconnect,
  personName,
  pluginName,
  readsAs,
  readsOf,
  uses,
} from "../helpers";
import { ConnectButton } from "./ConnectButton";
import { NamespacePath } from "./NamespacePath";

interface Props {
  projectName: string;
  projectId: string;
  connection: Connection;
  people: Person[];
  isAdmin: boolean;
}

export function ConnectionRow({ projectName, projectId, connection: c, people, isAdmin }: Props) {
  const state = health(c);
  const as = readsAs(c);
  const sr = (
    <>
      {" "}
      <span className="sr-only">{pluginName(c.plugin_id)}</span>
    </>
  );
  const reconnect = isAdmin && needsReconnect(c);
  return (
    <Tr>
      <Td wide>
        <span className="grid gap-0.5">
          <NamespacePath project={projectName} plugin={c.plugin_id} />
          <span className="text-meta text-ink-muted">
            by {personName(people, c.created_by)}
            {` · ${formatDay(c.created_at)}`}
          </span>
        </span>
      </Td>
      <Td label="Connected as">
        {as ? (
          <code translate="no">{as}</code>
        ) : (
          <span className="text-ink-muted">Shown to admins</span>
        )}
      </Td>
      <Td label="Health">
        <StatusLabel tone={state.tone}>{state.label}</StatusLabel>
      </Td>
      <Td label="Uses">{uses(c)}</Td>
      <Td wide className="text-right max-sm:text-left">
        <span className="inline-flex flex-wrap items-center justify-end gap-2">
          {reconnect && (
            <ConnectButton projectId={projectId} plugin={c.plugin_id} reconnect>
              {/* GitHub's opens its install page, so it names that; it already names GitHub. */}
              {readsOf(c.plugin_id)?.reconnect ?? <>Reconnect{sr}</>}
            </ConnectButton>
          )}
          <ButtonLink variant={reconnect ? "ghost" : "secondary"} href={connectionHref(c.id)}>
            {isAdmin ? "Manage" : "View"}
            {sr}
          </ButtonLink>
        </span>
      </Td>
    </Tr>
  );
}
