"use client";

// The project says it first (approved OAuth delta, screen 5): when a connection needs reconnecting, one
// banner under the top bar on every page of the project, listing them all. It can't be dismissed; it
// goes when they're back. Its button is secondary, because each page owns its primary. It's left off
// the connection's own page, whose banner says the same thing.
import { useSearchParams } from "next/navigation";
import { useCanEdit } from "@/lib/auth/can";
import { Banner } from "@/ui/banner";
import { useCurrentProject, usePeople } from "@/features/profile/hooks";
import { listed, needsReconnect, nounsOf, pluginName, requestLine } from "../helpers";
import { useConnections } from "../hooks";
import { AskAdmin } from "./AskAdmin";
import { ConnectButton } from "./ConnectButton";

export function ProjectBanner() {
  const isAdmin = useCanEdit("Integration");
  const { project } = useCurrentProject();
  const open = useSearchParams().get("connection");
  const people = usePeople().data ?? [];
  const rows = useConnections(project?.id).data?.rows ?? [];
  const ended = rows.filter((c) => needsReconnect(c) && c.id !== open);
  const first = ended[0];
  if (!project || !first) return null;
  const names = listed(ended.map((c) => pluginName(c.plugin_id)));
  const what = listed([...new Set(ended.map((c) => nounsOf(c.plugin_id).what))]);
  return (
    <div className="max-w-shell mx-auto px-4 pt-4 sm:px-6">
      <Banner
        tone="warning"
        row={{ label: `${project.name} alert` }}
        title={`${names} ${ended.length === 1 ? "needs" : "need"} reconnecting`}
        actions={ended.map((c) =>
          isAdmin ? (
            <ConnectButton key={c.id} projectId={project.id} plugin={c.plugin_id} reconnect>
              Reconnect {pluginName(c.plugin_id)}
            </ConnectButton>
          ) : (
            <AskAdmin key={c.id} connection={c} projectId={project.id} people={people} />
          ),
        )}
      >
        <p>
          Requests in {project.name} can&apos;t read {what} until{" "}
          {ended.length === 1 ? "it's" : "they're"} reconnected. What was already read stays, marked
          out of date.
        </p>
        {isAdmin &&
          ended.map((c) => {
            const asked = requestLine(c, { people, me: null, isAdmin });
            return (
              asked && (
                <p key={c.id} className="font-medium">
                  {asked}
                </p>
              )
            );
          })}
      </Banner>
    </div>
  );
}
